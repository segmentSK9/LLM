"""Aggregate WARDROBE-PLAN runs into tables. Reads benchmark/results/raw/*.jsonl and writes
benchmark/results/per_request.csv, summary.csv, summary.json and comparison.md.

Two views are reported:
  * all:    every request each system was run on (systems may have been run on different subsets);
  * common: only the requests run by ALL listed systems (the fair head-to-head comparison).
95% intervals: Wilson for proportions, percentile bootstrap (2000 resamples, seed 0) for means.
Run: python -m benchmark.evaluate
"""
import csv, json, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark.metrics import evaluate_result, wilson, bootstrap_ci, gini, spearman
from benchmark.run import load, RAW, COMPAT_CACHE

OUT=Path(__file__).parent/'results'
CHECKS=('days','complete','formality','warmth','exclusions','availability','no_repeat','wear_limit')


def read_raw():
    out={}
    for path in sorted(RAW.glob('*.jsonl')):
        rows=[json.loads(l) for l in path.read_text(encoding='utf8').splitlines() if l.strip()]
        out[path.stem]={r['request_id']:r for r in rows}  # the last run of a request wins
    return out


def _mean(rows, key):
    vals=[r[key] for r in rows if r.get(key) is not None]
    if not vals: return dict(mean=None,lo=None,hi=None,n=0)
    lo,hi=bootstrap_ci(vals)
    return dict(mean=statistics.fmean(vals),lo=lo,hi=hi,n=len(vals))


def _prop(k, n):
    lo,hi=wilson(k,n)
    return dict(rate=k/n if n else None,lo=lo,hi=hi,k=k,n=n)


def summarize(rows, wardrobes):
    s=dict(n=len(rows),status=dict(Counter(r['status'] for r in rows)))
    s['correct']=_prop(sum(r['correct'] for r in rows),len(rows))
    feas=[r for r in rows if r['expected']=='success']
    s['hard_satisfaction']=_prop(sum(bool(r.get('hard_valid')) for r in feas),len(feas))
    infeas=[r for r in rows if r['expected']=='infeasible']
    s['infeasibility_detected']=_prop(sum(r['status']=='infeasible' for r in infeas),len(infeas))
    plans=[r for r in rows if r['status']=='success']
    s['per_constraint']={k:_prop(sum(r.get(f'sat_{k}',0) for r in plans),sum(r.get(f'tot_{k}',0) for r in plans)) for k in CHECKS}
    s['plans_with_invented_items']=_prop(sum(r['invented_items']>0 for r in plans),len(plans))
    s['invented_items_per_plan']=_mean(plans,'invented_items')
    for k in ('compile_p','compile_r','compile_f1'): s[k]=_mean(rows,k)
    if any('compile_exact' in r for r in rows): s['compile_exact']=_prop(sum(bool(r.get('compile_exact')) for r in rows),len(rows))
    for k in ('distinct_ratio','wardrobe_coverage','repeated_outfits','aesthetic_rules','aesthetic_llm','llm_calls','prompt_tokens','completion_tokens','seconds'):
        s[k]=_mean(plans if k in ('distinct_ratio','wardrobe_coverage','repeated_outfits','aesthetic_rules','aesthetic_llm') else rows,k)
    by_w=defaultdict(Counter)
    for r in plans: by_w[r['wardrobe_id']].update(r.get('usage',{}))
    ginis=[gini([by_w[w][x['id']] for x in wardrobes[w] if x['available']]) for w in by_w]
    s['gini_wear']=dict(mean=statistics.fmean(ginis) if ginis else None,per_wardrobe={w:round(g,4) for w,g in zip(by_w,ginis)})
    return s


def fmt_rate(d):
    return '—' if not d or d.get('rate') is None else f"{d['rate']:.1%} [{d['lo']:.0%}, {d['hi']:.0%}] (n={d['n']})"


def fmt_mean(d, pct=False, digits=2):
    if not d or d.get('mean') is None: return '—'
    f=(lambda v:f'{v:.1%}') if pct else (lambda v:f'{v:.{digits}f}')
    return f"{f(d['mean'])}"+(f" [{f(d['lo'])}, {f(d['hi'])}]" if d.get('lo') is not None else '')


def table(summaries, title):
    systems=list(summaries)
    lines=[f'### {title}','','| Metric | '+' | '.join(systems)+' |','|---|'+'---|'*len(systems)]
    def row(name, f): lines.append(f'| {name} | '+' | '.join(f(summaries[s]) for s in systems)+' |')
    row('Requests',lambda s:str(s['n']))
    row('Correct outcome',lambda s:fmt_rate(s['correct']))
    row('Hard-constraint satisfaction (feasible requests)',lambda s:fmt_rate(s['hard_satisfaction']))
    row('Infeasibility detected (infeasible requests)',lambda s:fmt_rate(s['infeasibility_detected']))
    for k in CHECKS: row(f'Per-constraint: {k}',lambda s,k=k:fmt_rate(s['per_constraint'][k]))
    row('Plans with invented items',lambda s:fmt_rate(s['plans_with_invented_items']))
    row('Compilation precision',lambda s:fmt_mean(s['compile_p']))
    row('Compilation recall',lambda s:fmt_mean(s['compile_r']))
    row('Compilation F1',lambda s:fmt_mean(s['compile_f1']))
    row('Distinct garments / slots',lambda s:fmt_mean(s['distinct_ratio'],pct=True))
    row('Wardrobe coverage per plan',lambda s:fmt_mean(s['wardrobe_coverage'],pct=True))
    row('Gini of wear (per wardrobe, mean)',lambda s:'—' if s['gini_wear']['mean'] is None else f"{s['gini_wear']['mean']:.3f}")
    row('Repeated outfits per plan',lambda s:fmt_mean(s['repeated_outfits']))
    row('Aesthetic: colour rules (proxy)',lambda s:fmt_mean(s['aesthetic_rules']))
    row('Aesthetic: LLM compatibility (proxy)',lambda s:fmt_mean(s['aesthetic_llm']))
    row('LLM calls per request',lambda s:fmt_mean(s['llm_calls'],digits=1))
    row('Prompt tokens per request',lambda s:fmt_mean(s['prompt_tokens'],digits=0))
    row('Completion tokens per request',lambda s:fmt_mean(s['completion_tokens'],digits=0))
    row('Seconds per request',lambda s:fmt_mean(s['seconds'],digits=1))
    return '\n'.join(lines)


def human_correlation():
    """Spearman correlation between compatibility scores and human ratings, if ratings were collected."""
    path=OUT/'human_ratings.csv'
    if not path.exists(): return None
    rows=[r for r in csv.DictReader(path.open(encoding='utf8')) if r.get('human_rating','').strip()]
    out={}
    for key in ('llm_score','rule_score'):
        pairs=[(float(r[key]),float(r['human_rating'])) for r in rows if r.get(key) not in (None,'')]
        if len(pairs)<3: out[key]=None; continue
        rho=spearman([a for a,_ in pairs],[b for _,b in pairs])
        import random
        rng=random.Random(0); boots=[]
        for _ in range(2000):
            s=[rng.choice(pairs) for _ in pairs]; v=spearman([a for a,_ in s],[b for _,b in s])
            if v is not None: boots.append(v)
        boots.sort()
        out[key]=dict(rho=rho,lo=boots[int(.025*len(boots))] if boots else None,hi=boots[int(.975*len(boots))-1] if boots else None,n=len(pairs))
    return out


def main():
    wardrobes,requests=load(); items={r['id']:r for r in requests}
    raw=read_raw()
    if not raw: print('No results in',RAW); return
    compat=None
    if COMPAT_CACHE.exists():
        from compatibility import CompatibilityMatrix
        compat=CompatibilityMatrix(COMPAT_CACHE)
    rows={s:[evaluate_result(items[i],wardrobes[items[i]['wardrobe_id']],r,compat) for i,r in res.items() if i in items] for s,res in raw.items()}
    OUT.mkdir(parents=True,exist_ok=True)
    flat=[r for rs in rows.values() for r in rs]
    keys=sorted({k for r in flat for k in r if k!='usage'},key=lambda k:(k not in ('system','request_id'),k))
    with (OUT/'per_request.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore'); w.writeheader(); w.writerows(flat)
    common=set.intersection(*(set(r['request_id'] for r in rs) for rs in rows.values()))
    result=dict(all={s:summarize(rs,wardrobes) for s,rs in rows.items()},
                common={s:summarize([r for r in rs if r['request_id'] in common],wardrobes) for s,rs in rows.items()},
                common_requests=sorted(common),
                by_horizon={s:{h:summarize([r for r in rs if r['horizon']==h],wardrobes) for h in (1,3,7) if any(r['horizon']==h for r in rs)} for s,rs in rows.items()},
                by_complexity={s:{c:summarize([r for r in rs if r['complexity']==c],wardrobes) for c in ('L1','L2','L3') if any(r['complexity']==c for r in rs)} for s,rs in rows.items()},
                human_correlation=human_correlation())
    # The fixes made after the first LLM runs were designed while looking at the W1 sample: report the requests of the
    # other wardrobes separately (held-out), next to the gold-constraint systems on exactly the same requests.
    split={}
    for s,rs in rows.items():
        dev=[r for r in rs if r['wardrobe_id']=='W1']; held=[r for r in rs if r['wardrobe_id']!='W1']
        if s not in ('S0','S3') and dev and held:
            ids=set(r['request_id'] for r in held)
            split[f'{s} W1 (dev)']=summarize(dev,wardrobes); split[f'{s} W2-W5 (held-out)']=summarize(held,wardrobes)
            for g in ('S0','S3'):
                if g in rows: split[f'{g} same held-out']=summarize([r for r in rows[g] if r['request_id'] in ids],wardrobes)
    result['dev_vs_heldout']=split
    if compat:
        used={items[i]['wardrobe_id'] for res in raw.values() for i in res if i in items}
        result['compatibility']={w:dict(coverage=compat.coverage(wardrobes[w]),**compat.bias_report(wardrobes[w])) for w in sorted(used)}
    (OUT/'summary.json').write_text(json.dumps(result,indent=1,default=str),encoding='utf8')
    with (OUT/'summary.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f); w.writerow(['view','system','metric','value','ci_low','ci_high','n'])
        for view in ('all','common'):
            for s,summ in result[view].items():
                for k,v in summ.items():
                    if isinstance(v,dict) and ('rate' in v or 'mean' in v) and 'per_wardrobe' not in v:
                        w.writerow([view,s,k,v.get('rate',v.get('mean')),v.get('lo'),v.get('hi'),v.get('n')])
                    elif k=='per_constraint':
                        for c,d in v.items(): w.writerow([view,s,'sat_'+c,d['rate'],d['lo'],d['hi'],d['n']])
                    elif k=='gini_wear': w.writerow([view,s,k,v['mean'],'','',len(v['per_wardrobe'])])
    md=['# WARDROBE-PLAN results','','Generated by `python -m benchmark.evaluate` from the raw runs in `benchmark/results/raw/`. '
        '95% intervals in brackets (Wilson for rates, bootstrap for means). Aesthetic scores are automatic proxies, not human judgements.','',
        table(result['common'],f'Head-to-head on the {len(common)} requests run by every system'),'',table(result['all'],'Every request each system was run on'),'']
    if split: md+=[table(split,'Development requests (W1, seen while fixing) vs held-out requests (W2-W5)'),'']
    hc=result['human_correlation']
    md.append('### Compatibility vs human ratings')
    md.append('No human ratings collected yet (see `python -m benchmark.human_ratings export`).' if not hc else
              '\n'.join(f"- {k}: Spearman rho = {v['rho']:.3f} [{v['lo']:.3f}, {v['hi']:.3f}], n = {v['n']}" if v and v['rho'] is not None else f'- {k}: not enough ratings' for k,v in hc.items()))
    if compat: md+=['','### LLM compatibility matrix','']+[f"- {w}: coverage {d['coverage']:.0%}, pairs rated in both orders {d['pairs_with_both_orders']}, "
                                                          f"order disagreement {d['order_disagreement_rate'] if d['order_disagreement_rate'] is None else format(d['order_disagreement_rate'],'.0%')}, "
                                                          f"mean |difference| {d['mean_abs_order_difference'] if d['mean_abs_order_difference'] is None else format(d['mean_abs_order_difference'],'.2f')} points, "
                                                          f"position-rating correlation {d['position_rating_correlation'] if d['position_rating_correlation'] is None else format(d['position_rating_correlation'],'.3f')}"
                                                          for w,d in result['compatibility'].items()]
    (OUT/'comparison.md').write_text('\n'.join(md)+'\n',encoding='utf8')
    print('\n'.join(md))


if __name__=='__main__': main()
