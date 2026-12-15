"""Aggregate WARDROBE-PLAN runs into tables. Reads benchmark/results/raw/*.jsonl and writes, in benchmark/results/:
  per_request.csv   one row per (run, request)
  summary.json      every metric, per run, overall / per horizon / per number of stated constraints / per language
  summary.csv       long format: view, run, metric, value, ci_low, ci_high, n
  comparison.md     Markdown tables (head-to-head on the requests run by every run, and on all requests)

95% intervals: Wilson for proportions, percentile bootstrap (fixed seed) for means.
Run: python -m benchmark.evaluate
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark.metrics import evaluate_result, wilson, bootstrap_ci, gini
from benchmark.run import load, RAW, COMPAT_CACHE

OUT = Path(__file__).parent / 'results'
IMPLICIT = ('days', 'complete', 'availability', 'wear_limit', 'formality', 'warmth', 'no_repeat_default')
PLAN_MEANS = ('distinct_ratio', 'wardrobe_coverage', 'repeated_outfits', 'aesthetic_rules', 'aesthetic_llm', 'stated_rate')
COST_MEANS = ('llm_calls', 'prompt_tokens', 'completion_tokens', 'seconds')


def read_raw(raw_dir: Path = RAW) -> dict[str, dict[str, dict]]:
    out = {}
    for path in sorted(raw_dir.glob('*.jsonl')):
        rows = [json.loads(l) for l in path.read_text(encoding='utf8').splitlines() if l.strip()]
        out[path.stem] = {r['request_id']: r for r in rows}  # the last run of a request wins
    return out


def _mean(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    if not vals: return dict(mean=None, lo=None, hi=None, n=0)
    lo, hi = bootstrap_ci(vals)
    return dict(mean=statistics.fmean(vals), lo=lo, hi=hi, n=len(vals))


def _prop(k, n):
    lo, hi = wilson(k, n)
    return dict(rate=k / n if n else None, lo=lo, hi=hi, k=k, n=n)


def summarize(rows: list[dict], wardrobes: dict) -> dict:
    s = dict(n=len(rows), status=dict(Counter(r['status'] for r in rows)))
    s['correct'] = _prop(sum(r['correct'] for r in rows), len(rows))
    feas = [r for r in rows if r['expected'] == 'success']
    s['hard_satisfaction'] = _prop(sum(bool(r.get('hard_valid')) for r in feas), len(feas))
    infeas = [r for r in rows if r['expected'] == 'infeasible']
    s['infeasibility_detected'] = _prop(sum(r['status'] == 'infeasible' for r in infeas), len(infeas))
    s['false_infeasible'] = _prop(sum(r['status'] == 'infeasible' for r in feas), len(feas))
    s['clarification_or_error'] = _prop(sum(r['status'] in ('clarification', 'error') for r in rows), len(rows))
    plans = [r for r in rows if r['status'] == 'success']
    names = sorted({k[4:] for r in plans for k in r if k.startswith('tot_')}, key=lambda k: (k.startswith('stated:'), k))
    s['per_constraint'] = {k: _prop(sum(r.get(f'sat_{k}', 0) for r in plans), sum(r.get(f'tot_{k}', 0) for r in plans)) for k in names}
    s['stated_constraints'] = _prop(sum(r.get('stated_satisfied', 0) for r in feas if r['status'] == 'success'),
                                    sum(r.get('stated_total', 0) for r in feas if r['status'] == 'success'))
    s['plans_with_invented_items'] = _prop(sum(r['invented_items'] > 0 for r in plans), len(plans))
    s['invented_items_per_plan'] = _mean(plans, 'invented_items')
    for k in ('compile_p', 'compile_r', 'compile_f1'): s[k] = _mean(rows, k)
    if any('compile_exact' in r for r in rows): s['compile_exact'] = _prop(sum(bool(r.get('compile_exact')) for r in rows if 'compile_exact' in r), sum('compile_exact' in r for r in rows))
    for k in PLAN_MEANS: s[k] = _mean(plans, k)
    for k in COST_MEANS: s[k] = _mean(rows, k)
    seven = [r for r in plans if r['horizon'] == 7]
    s['coverage_7d'] = _mean(seven, 'wardrobe_coverage')
    s['gini_7d'] = _mean(seven, 'gini_plan')
    by_w = defaultdict(Counter)
    for r in plans: by_w[r['wardrobe_id']].update(r.get('usage', {}))
    ginis = {w: gini([by_w[w][x['id']] for x in wardrobes[w] if x['available']]) for w in by_w}
    s['gini_wear'] = dict(mean=statistics.fmean(ginis.values()) if ginis else None, per_wardrobe={w: round(g, 4) for w, g in ginis.items()})
    return s


def fmt_rate(d):
    return '—' if not d or d.get('rate') is None else f"{d['rate']:.1%} [{d['lo']:.0%}, {d['hi']:.0%}] (n={d['n']})"


def fmt_mean(d, pct=False, digits=2):
    if not d or d.get('mean') is None: return '—'
    f = (lambda v: f'{v:.1%}') if pct else (lambda v: f'{v:.{digits}f}')
    return f"{f(d['mean'])}" + (f" [{f(d['lo'])}, {f(d['hi'])}]" if d.get('lo') is not None else '')


def table(summaries: dict, title: str) -> str:
    runs = list(summaries)
    lines = [f'### {title}', '', '| Metric | ' + ' | '.join(runs) + ' |', '|---|' + '---|' * len(runs)]
    def row(name, f): lines.append(f'| {name} | ' + ' | '.join(f(summaries[s]) for s in runs) + ' |')
    row('Requests', lambda s: str(s['n']))
    row('**Correct outcome** (valid plan, or infeasibility reported)', lambda s: fmt_rate(s['correct']))
    row('Strict hard-constraint satisfaction (feasible requests)', lambda s: fmt_rate(s['hard_satisfaction']))
    row('Stated constraints satisfied (feasible requests with a plan)', lambda s: fmt_rate(s['stated_constraints']))
    row('Infeasibility detected (infeasible requests)', lambda s: fmt_rate(s['infeasibility_detected']))
    row('Feasible requests declared infeasible', lambda s: fmt_rate(s['false_infeasible']))
    row('Clarification or error', lambda s: fmt_rate(s['clarification_or_error']))
    names = sorted({k for s in summaries.values() for k in s['per_constraint']}, key=lambda k: (k.startswith('stated:'), k))
    for k in names: row(f'Per-constraint: {k}', lambda s, k=k: fmt_rate(s['per_constraint'].get(k)))
    row('Plans with invented items', lambda s: fmt_rate(s['plans_with_invented_items']))
    row('Compilation precision', lambda s: fmt_mean(s['compile_p']))
    row('Compilation recall', lambda s: fmt_mean(s['compile_r']))
    row('Compilation F1', lambda s: fmt_mean(s['compile_f1']))
    row('Compilation exact match', lambda s: fmt_rate(s.get('compile_exact')))
    row('Wardrobe coverage per plan', lambda s: fmt_mean(s['wardrobe_coverage'], pct=True))
    row('Wardrobe coverage, 7-day plans', lambda s: fmt_mean(s['coverage_7d'], pct=True))
    row('Gini of wear within 7-day plans', lambda s: fmt_mean(s['gini_7d'], digits=3))
    row('Gini of wear across plans (per wardrobe, mean)', lambda s: '—' if s['gini_wear']['mean'] is None else f"{s['gini_wear']['mean']:.3f}")
    row('Distinct garments / slots', lambda s: fmt_mean(s['distinct_ratio'], pct=True))
    row('Repeated outfits per plan', lambda s: fmt_mean(s['repeated_outfits']))
    row('Aesthetic: colour rules (proxy)', lambda s: fmt_mean(s['aesthetic_rules']))
    row('Aesthetic: LLM compatibility (proxy)', lambda s: fmt_mean(s['aesthetic_llm']))
    row('LLM calls per request', lambda s: fmt_mean(s['llm_calls'], digits=1))
    row('Prompt tokens per request', lambda s: fmt_mean(s['prompt_tokens'], digits=0))
    row('Completion tokens per request', lambda s: fmt_mean(s['completion_tokens'], digits=0))
    row('Seconds per request', lambda s: fmt_mean(s['seconds'], digits=1))
    return '\n'.join(lines)


def breakdown_table(result: dict, key: str, metric: str, title: str) -> str:
    runs = list(result[key]); groups = sorted({g for r in runs for g in result[key][r]}, key=lambda g: (len(str(g)), str(g)))
    lines = [f'### {title}', '', '| Run | ' + ' | '.join(str(g) for g in groups) + ' |', '|---|' + '---|' * len(groups)]
    for r in runs:
        lines.append(f'| {r} | ' + ' | '.join(fmt_rate(result[key][r][g][metric]) if g in result[key][r] else '—' for g in groups) + ' |')
    return '\n'.join(lines)


def evaluate(raw_dir: Path = RAW, out_dir: Path = OUT, quiet: bool = False) -> dict:
    wardrobes, requests = load(); items = {r['id']: r for r in requests}
    raw = read_raw(raw_dir)
    if not raw: print('No results in', raw_dir); return {}
    compat = None
    if COMPAT_CACHE.exists():
        from compatibility import CompatibilityMatrix
        compat = CompatibilityMatrix(COMPAT_CACHE)
    rows = {k: [evaluate_result(items[i], wardrobes[items[i]['wardrobe_id']], r, compat) for i, r in res.items() if i in items] for k, res in raw.items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    flat = [dict(r, run=k) for k, rs in rows.items() for r in rs]
    keys = sorted({k for r in flat for k in r if k != 'usage'}, key=lambda k: (k not in ('run', 'system', 'model', 'request_id'), k))
    with (out_dir / 'per_request.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore'); w.writeheader(); w.writerows(flat)
    common = set.intersection(*(set(r['request_id'] for r in rs) for rs in rows.values()))
    def by(field, values):
        return {k: {v: summarize([r for r in rs if r[field] == v], wardrobes) for v in values if any(r[field] == v for r in rs)} for k, rs in rows.items()}
    result = dict(all={k: summarize(rs, wardrobes) for k, rs in rows.items()},
                  common={k: summarize([r for r in rs if r['request_id'] in common], wardrobes) for k, rs in rows.items()},
                  common_requests=sorted(common),
                  by_horizon=by('horizon', (1, 3, 7)),
                  by_n_constraints=by('n_constraints', sorted({r.get('n_constraints') for r in requests if r.get('n_constraints') is not None})),
                  by_language=by('language', ('en', 'fr')))
    if compat:
        used = {items[i]['wardrobe_id'] for res in raw.values() for i in res if i in items}
        result['compatibility'] = {w: dict(coverage=compat.coverage(wardrobes[w]), **compat.bias_report(wardrobes[w])) for w in sorted(used)}
    try:
        from benchmark.human import analysis
        result['human'] = analysis.summary()
    except Exception as e:  # no ratings yet, or ratings file malformed
        result['human'] = dict(available=False, reason=str(e)[:200])
    (out_dir / 'summary.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf8')
    with (out_dir / 'summary.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f); w.writerow(['view', 'run', 'metric', 'value', 'ci_low', 'ci_high', 'n'])
        for view in ('all', 'common'):
            for k, summ in result[view].items():
                for m, v in summ.items():
                    if isinstance(v, dict) and ('rate' in v or 'mean' in v) and 'per_wardrobe' not in v:
                        w.writerow([view, k, m, v.get('rate', v.get('mean')), v.get('lo'), v.get('hi'), v.get('n')])
                    elif m == 'per_constraint':
                        for c, d in v.items(): w.writerow([view, k, 'sat_' + c, d['rate'], d['lo'], d['hi'], d['n']])
                    elif m == 'gini_wear': w.writerow([view, k, m, v['mean'], '', '', len(v['per_wardrobe'])])
        for view in ('by_horizon', 'by_n_constraints', 'by_language'):
            for k, groups in result[view].items():
                for g, summ in groups.items():
                    for m in ('correct', 'hard_satisfaction', 'stated_constraints'):
                        v = summ[m]; w.writerow([f'{view}={g}', k, m, v['rate'], v['lo'], v['hi'], v['n']])
    md = ['# WARDROBE-PLAN v2 results', '', 'Generated by `python -m benchmark.evaluate` from the raw runs in `benchmark/results/raw/`. '
          '95% intervals in brackets (Wilson for rates, bootstrap for means). Plans are checked against the GOLD constraints (benchmark/checks.py). '
          'Aesthetic scores are automatic proxies, not human judgements. `~para` = held-out paraphrased requests.', '',
          table(result['common'], f'Head-to-head on the {len(common)} requests run by every run'), '',
          table(result['all'], 'Every request each run was run on'), '',
          breakdown_table(result, 'by_horizon', 'correct', 'Correct outcome by horizon (days)'), '',
          breakdown_table(result, 'by_n_constraints', 'correct', 'Correct outcome by number of stated constraints'), '',
          breakdown_table(result, 'by_language', 'correct', 'Correct outcome by language'), '']
    if compat and result.get('compatibility'):
        md += ['### LLM compatibility matrix', ''] + [
            f"- {w}: coverage {d['coverage']:.0%}, pairs rated in both orders {d['pairs_with_both_orders']}, order disagreement "
            f"{'—' if d['order_disagreement_rate'] is None else format(d['order_disagreement_rate'], '.0%')}, position-rating correlation "
            f"{'—' if d['position_rating_correlation'] is None else format(d['position_rating_correlation'], '.3f')}" for w, d in result['compatibility'].items()]
    (out_dir / 'comparison.md').write_text('\n'.join(md) + '\n', encoding='utf8')
    if not quiet: print('\n'.join(md))
    return result


def main():
    evaluate()


if __name__ == '__main__':
    main()
