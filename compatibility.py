"""Garment compatibility scores in [0, 1].

Two sources:
* rule_score(a, b): hand-written colour-harmony rules (used by system S3 and as a fallback). No LLM.
* CompatibilityMatrix: pairwise ratings from the local LLM (Ollama), cached on disk.

LLM protocol (batched to keep CPU time reasonable):
  one call = one anchor garment + up to `chunk` candidate garments of a partner category; the model
  rates every candidate 1-5 (JSON schema with one key per candidate, so the output is always parseable).
Position bias reduction:
  every pair (a, b) is rated twice, once with a as the anchor and b in the candidate list, once with
  b as the anchor and a in the list; candidate lists are shuffled with a fixed seed, so the pair also
  appears at different list positions. The final score is the mean of both ratings, normalised to
  [0, 1] as (rating - 1) / 4. `bias_report()` measures the remaining order effect.
Caching:
  ratings are keyed by model + prompt version + garment attributes (not IDs), so a matrix is reused
  across planning requests, across wardrobes that share garments, and across app restarts.
  Garments of different dress codes are never worn together (formality is a hard constraint), so
  those pairs are not rated.
"""
import json, random, statistics
from pathlib import Path
from cpsat_planner import PAIR_TYPES

PROMPT_VERSION='v1'
NEUTRALS={'white','black','grey','gray','navy','cream','beige','camel','brown','charcoal','denim','khaki','ivory','taupe'}
CLASHES=[{'red','green'},{'red','pink'},{'orange','purple'},{'red','orange'},{'yellow','purple'},{'green','pink'},{'orange','pink'},{'burgundy','orange'}]
SYSTEM=('You are a fashion stylist. Rate how well each candidate garment goes with the anchor garment when worn together '
        'in one outfit, considering colour harmony, formality and style. Use 1 = clashes, 2 = poor, 3 = acceptable, '
        '4 = good, 5 = excellent. Judge each candidate on its own; the order of the list is random and means nothing.')


def rule_score(a, b):
    """Colour-harmony rules: neutrals combine with anything, known clashes score low. Optional `style` attribute."""
    ca,cb=a['color'].lower(),b['color'].lower()
    if ca in NEUTRALS and cb in NEUTRALS:
        s=0.5 if {ca,cb} in ({'black','brown'},{'black','navy'}) else 0.8
    elif ca in NEUTRALS or cb in NEUTRALS: s=0.75
    elif {ca,cb} in CLASHES: s=0.2
    elif ca==cb: s=0.45
    else: s=0.5
    sa,sb=a.get('style'),b.get('style')
    if sa and sb: s+=0.1 if sa==sb else -0.1 if {sa,sb}=={'sporty','classic'} else 0
    return max(0.0,min(1.0,s))


def signature(x):
    return '|'.join(str(x.get(k) or '').lower() for k in ('category','name','color','formality','style'))


def describe(x):
    return f"{x['color']} {x['name']} ({x['category']}, {x['formality']}{', '+x['style'] if x.get('style') else ''})"


class CompatibilityMatrix:
    def __init__(self, cache_path, model=None, client=None, chunk=8, seed=0, fallback=0.5):
        import llm
        self.path=Path(cache_path); self.model=model or llm.settings()['model']
        self.client=client or (lambda messages,schema: llm.chat_json(messages,schema,model=self.model))
        self.chunk=chunk; self.seed=seed; self.fallback=fallback; self.misses=0
        self.ratings=json.loads(self.path.read_text(encoding='utf8')) if self.path.exists() else {}

    # ---------- lookup ----------
    def _key(self, anchor, cand):
        return f'{PROMPT_VERSION}|{self.model}|{signature(anchor)}||{signature(cand)}'

    def ratings_for(self, a, b):
        return [self.ratings[k]['r'] for k in (self._key(a,b),self._key(b,a)) if k in self.ratings]

    def score(self, a, b):
        """Mean normalised rating of both orderings, or None if the pair was never rated."""
        r=self.ratings_for(a,b)
        return (sum(r)/len(r)-1)/4 if r else None

    def __call__(self, a, b):
        s=self.score(a,b)
        if s is None:
            self.misses+=1
            return self.fallback(a,b) if callable(self.fallback) else self.fallback
        return s

    # ---------- building ----------
    @staticmethod
    def pairs(wardrobe):
        """Unordered garment pairs that can appear in one outfit (partner categories, same dress code)."""
        out=[]
        for ca,cb in PAIR_TYPES:
            for a in wardrobe:
                if a['category']!=ca: continue
                out+=[(a,b) for b in wardrobe if b['category']==cb and b['formality']==a['formality']]
        return out

    def missing(self, wardrobe):
        """Ordered (anchor, candidate) evaluations still needed: both orderings of every pair."""
        todo={}
        for a,b in self.pairs(wardrobe):
            for anchor,cand in ((a,b),(b,a)):
                k=self._key(anchor,cand)
                if k not in self.ratings: todo[k]=(anchor,cand)
        return list(todo.values())

    def calls_needed(self, wardrobe):
        groups={}
        for anchor,cand in self.missing(wardrobe): groups.setdefault((signature(anchor),cand['category']),[]).append(cand)
        return sum(-(-len(v)//self.chunk) for v in groups.values())

    def build(self, wardrobe, progress=None, max_calls=None):
        """Rate every missing ordering with the LLM, saving after each call (safe to interrupt and resume)."""
        groups={}
        for anchor,cand in self.missing(wardrobe):
            groups.setdefault((signature(anchor),cand['category']),(anchor,{}))[1][signature(cand)]=cand
        jobs=[]
        rng=random.Random(self.seed)
        for _,(anchor,cands) in sorted(groups.items(),key=lambda kv:kv[0]):
            cands=sorted(cands.values(),key=signature); rng.shuffle(cands)
            jobs+=[(anchor,cands[i:i+self.chunk]) for i in range(0,len(cands),self.chunk)]
        if max_calls is not None: jobs=jobs[:max_calls]
        for n,(anchor,cands) in enumerate(jobs):
            self._rate(anchor,cands)
            if progress: progress(n+1,len(jobs))
        return len(jobs)

    def _rate(self, anchor, cands):
        labels=[f'c{i+1}' for i in range(len(cands))]
        schema={'type':'object','properties':{l:{'type':'integer','enum':[1,2,3,4,5]} for l in labels},'required':labels,'additionalProperties':False}
        user='Anchor: '+describe(anchor)+'\nCandidates:\n'+'\n'.join(f'{l}: {describe(c)}' for l,c in zip(labels,cands))+'\nReturn one rating per candidate label.'
        raw=self.client([{'role':'system','content':SYSTEM},{'role':'user','content':user}],schema)
        data=json.loads(raw)
        for pos,(l,c) in enumerate(zip(labels,cands)):
            r=data.get(l)
            if type(r) is int and 1<=r<=5: self.ratings[self._key(anchor,c)]=dict(r=r,pos=pos,k=len(cands))
        self.save()

    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.ratings,indent=0,sort_keys=True),encoding='utf8'); tmp.replace(self.path)

    # ---------- analysis ----------
    def coverage(self, wardrobe):
        pairs=self.pairs(wardrobe)
        return sum(self.score(a,b) is not None for a,b in pairs)/len(pairs) if pairs else 1.0

    def bias_report(self, wardrobe):
        """Order effects that remain: anchor-vs-candidate disagreement and rating vs list position."""
        diffs=[]; pos=[]; val=[]
        for a,b in self.pairs(wardrobe):
            k1,k2=self._key(a,b),self._key(b,a)
            if k1 in self.ratings and k2 in self.ratings: diffs.append(self.ratings[k1]['r']-self.ratings[k2]['r'])
            for k in (k1,k2):
                if k in self.ratings and self.ratings[k]['k']>1:
                    pos.append(self.ratings[k]['pos']/(self.ratings[k]['k']-1)); val.append(self.ratings[k]['r'])
        corr=statistics.correlation(pos,val) if len(pos)>2 and len(set(pos))>1 and len(set(val))>1 else None
        return dict(pairs_with_both_orders=len(diffs),
                    mean_order_difference=statistics.fmean(diffs) if diffs else None,
                    order_disagreement_rate=sum(d!=0 for d in diffs)/len(diffs) if diffs else None,
                    mean_abs_order_difference=statistics.fmean(abs(d) for d in diffs) if diffs else None,
                    position_rating_correlation=corr)
