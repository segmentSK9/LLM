"""Metrics for WARDROBE-PLAN. Every metric is computed from the system output and the gold annotation;
nothing is simulated. Plans are always checked against the GOLD request (not the system's own compilation).
"""
import math, random, statistics
from itertools import combinations
from collections import Counter
from cpsat_planner import PAIR_TYPES
from compatibility import rule_score

CORE=('top','bottom','shoes')


# ---------------------------------------------------------------- statistics

def wilson(k, n, z=1.96):
    """95% Wilson interval for a proportion k/n."""
    if n==0: return (None,None)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return (max(0.0,c-h),min(1.0,c+h))


def bootstrap_ci(values, stat=statistics.fmean, n=2000, seed=0, alpha=0.05):
    """Percentile bootstrap interval (fixed seed, reproducible)."""
    values=[v for v in values if v is not None]
    if len(values)<2: return (None,None)
    rng=random.Random(seed); stats=sorted(stat([rng.choice(values) for _ in values]) for _ in range(n))
    return (stats[int(alpha/2*n)],stats[int((1-alpha/2)*n)-1])


def gini(counts):
    """Gini coefficient of a wear distribution (0 = perfectly even, -> 1 = concentrated)."""
    xs=sorted(counts); n=len(xs); s=sum(xs)
    if n==0 or s==0: return 0.0
    return sum((2*i-n+1)*x for i,x in enumerate(xs))/(n*s)


def spearman(x, y):
    def ranks(v):
        order=sorted(range(len(v)),key=lambda i:v[i]); r=[0.0]*len(v); i=0
        while i<len(v):
            j=i
            while j+1<len(v) and v[order[j+1]]==v[order[i]]: j+=1
            for k in range(i,j+1): r[order[k]]=(i+j)/2
            i=j+1
        return r
    if len(x)<3: return None
    rx,ry=ranks(x),ranks(y)
    return statistics.correlation(rx,ry) if len(set(rx))>1 and len(set(ry))>1 else None


# ---------------------------------------------------------------- compilation

def atoms(request, stated=None):
    """Atomic constraints of a compiled request, for precision/recall.

    stated[i] is True when day i's warmth comes from the user's words (not from the forecast); only
    stated warmth values are constraints the compiler extracted, forecast-filled ones are not counted.
    """
    if not request: return set()
    out={('day',d['day']) for d in request['days']}|{('formality',d['day'],d['formality']) for d in request['days']}
    for i,d in enumerate(request['days']):
        if stated is None or stated[i]: out.add(('warmth',d['day'],d['min_warmth']))
    out|={('exclude',i) for i in request['forbidden_item_ids']}
    if not request['avoid_same_bottom_consecutive_days']: out.add(('allow_repeat',))
    return out


def prf(pred, gold):
    tp=len(pred&gold); p=tp/len(pred) if pred else (1.0 if not gold else 0.0); r=tp/len(gold) if gold else 1.0
    return p,r,(2*p*r/(p+r) if p+r else 0.0)


def gold_atoms(item):
    return atoms(item['gold_request'],[d['min_warmth'] is not None for d in item['gold_compiled']['days']])


# ---------------------------------------------------------------- plans

def check_plan(item, wardrobe, outfits):
    """Per-constraint checks of a plan against the gold request: dict name -> (satisfied, total), plus invented IDs."""
    gold=item['gold_request']; index={x['id']:x for x in wardrobe}
    checks={k:[0,0] for k in ('days','complete','formality','warmth','exclusions','availability','no_repeat','wear_limit')}
    def tick(k, ok): checks[k][0]+=bool(ok); checks[k][1]+=1
    invented=set(); usage=Counter()
    tick('days',[o.get('day') for o in outfits]==[d['day'] for d in gold['days']])
    for i,d in enumerate(gold['days']):
        o=outfits[i] if i<len(outfits) else {}
        pieces=[]
        for c in ('top','bottom','shoes','jacket'):
            gid=o.get(c)
            if gid is None: continue
            x=index.get(gid)
            if x is None or x['category']!=c: invented.add(str(gid)); continue
            pieces.append(x); usage[gid]+=1
        tick('complete',all(o.get(c) in index and index[o.get(c)]['category']==c for c in CORE))
        for x in pieces:
            tick('formality',x['formality']==d['formality'])
            tick('exclusions',x['id'] not in gold['forbidden_item_ids'])
            tick('availability',x['available'])
        tick('warmth',max([x['warmth'] for x in pieces if x['category'] in ('top','jacket')]+[0])>=d['min_warmth'])
        if i and gold['avoid_same_bottom_consecutive_days']:
            prev=outfits[i-1].get('bottom') if i-1<len(outfits) else None
            tick('no_repeat',not (o.get('bottom') and o.get('bottom')==prev))
    for gid,n in usage.items():
        rw=index[gid].get('remaining_wears')
        if rw is not None: tick('wear_limit',n<=rw)
    return {k:tuple(v) for k,v in checks.items()},sorted(invented),usage


def aesthetic(outfits, wardrobe, compat=None):
    """Mean pair score over garment pairs worn together: rule-based colour harmony and (if given) LLM matrix."""
    index={x['id']:x for x in wardrobe}; rules=[]; llm_scores=[]
    for o in outfits:
        for ca,cb in PAIR_TYPES:
            a,b=index.get(o.get(ca)),index.get(o.get(cb))
            if not a or not b: continue
            rules.append(rule_score(a,b))
            if compat is not None:
                s=compat.score(a,b)
                if s is not None: llm_scores.append(s)
    return (statistics.fmean(rules) if rules else None,statistics.fmean(llm_scores) if llm_scores else None)


def repeated_outfits(outfits):
    seen=set(); n=0
    for o in outfits:
        key=tuple(o.get(c) for c in ('top','bottom','shoes','jacket'))
        n+=key in seen; seen.add(key)
    return n


def evaluate_result(item, wardrobe, result, compat=None):
    """One row of per-request metrics."""
    expected=item['expected_status']; status=result.get('status'); outfits=result.get('outfits') or []
    row=dict(system=result['system'],request_id=item['id'],wardrobe_id=item['wardrobe_id'],horizon=item['horizon'],complexity=item['complexity'],
             language=item['language'],expected=expected,status=status,seconds=result.get('seconds'),
             llm_calls=result['usage']['calls'],prompt_tokens=result['usage']['prompt_tokens'],completion_tokens=result['usage']['completion_tokens'],
             error=result.get('error',''))
    if status=='success':
        checks,invented,usage=check_plan(item,wardrobe,outfits)
        row['hard_valid']=all(ok==tot for ok,tot in checks.values()) and not invented
        for k,(ok,tot) in checks.items(): row[f'sat_{k}']=ok; row[f'tot_{k}']=tot
        row['invented_items']=len(invented)
        used=len(usage); slots=sum(1 for o in outfits for c in ('top','bottom','shoes','jacket') if o.get(c))
        row['distinct_ratio']=used/slots if slots else None
        row['wardrobe_coverage']=used/sum(1 for x in wardrobe if x['available'])
        row['repeated_outfits']=repeated_outfits(outfits)
        row['aesthetic_rules'],row['aesthetic_llm']=aesthetic(outfits,wardrobe,compat)
        row['usage']=dict(usage)
    else:
        row['hard_valid']=False; row['invented_items']=0
    row['correct']=(status=='success' and row['hard_valid']) if expected=='success' else status=='infeasible'
    compiled=result.get('compiled')
    if compiled is not None and result['system'] in ('S2','S4'):
        stated=[s=='user' for s in result.get('warmth_sources') or []] or None
        row['compile_p'],row['compile_r'],row['compile_f1']=prf(atoms(compiled,stated),gold_atoms(item))
        row['compile_exact']=atoms(compiled,stated)==gold_atoms(item)
    elif result['system'] in ('S2','S4'):
        row['compile_p']=row['compile_r']=row['compile_f1']=0.0; row['compile_exact']=False
    return row
