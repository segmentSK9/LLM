"""Joint multi-day outfit optimisation with Google OR-Tools CP-SAT (CPU only).

Decision variables
    x[d, i] = 1 if garment i is worn on day d (one variable per day and garment).
Structural constraints (always on)
    exactly one top, one bottom and one pair of shoes per day; at most one jacket.
Hard constraints (each group guarded by an assumption literal, so that an infeasible request
can be explained with a minimal conflicting subset)
    formality[d]      every garment on day d has the requested dress code
    warmth[d]         max(top warmth, jacket warmth) >= min_warmth on day d
    exclude[i]        garment i is never used (forbidden_item_ids)
    unavailable[i]    garment i is never used (available == False)
    wear_limit[i]     garment i is used at most remaining_wears times (laundry)
    no_repeat[d]      the bottom of day d differs from the bottom of day d-1 (if requested)
    rain[d]           a waterproof jacket is worn on a rainy day
    colour[c]         no garment of a forbidden colour is worn
    once[i]           garment i is worn at most once ("don't repeat the blazer")
    require[i, d]     garment i is worn on day d (d empty: on at least one day)
    least_worn[i]     garment i, one of the k least-worn eligible garments, is worn at least once
Soft preferences (objective, maximised; they never change feasibility)
    compatibility     LLM (or rule-based) pair scores in [0,1], centred at 0.5
    repetition        penalty for every wear of a garment beyond its first in the plan
    outfit_repeat     penalty for every pair of days wearing the same top, bottom and shoes
    utilization       reward for every distinct top, bottom and pair of shoes used (jackets are optional)
    history           penalty proportional to the lifetime wear count (rotate rarely worn pieces)
    jacket            small penalty per jacket (no outerwear unless useful)
    preference        learned user preferences (items, colours, colour pairs)
The semantics of the hard constraints are identical to outfit_planner.plan_outfits (the
backtracking baseline, kept for comparison) and are re-checked by validator.validate_plan.
"""
import copy
from ortools.sat.python import cp_model
import config
from schema import check_request, normalize_request, colour_banned, least_worn_ids, CATEGORIES

PAIR_TYPES=(('top','bottom'),('top','shoes'),('bottom','shoes'),('jacket','top'),('jacket','bottom'))
DEFAULT_WEIGHTS=dict(compatibility=1.0,repetition=0.6,outfit_repeat=2.0,utilization=0.3,history=0.2,jacket=0.3,preference=1.0)
DEFAULT_WEIGHTS.update(config.weights())
SCALE=1000  # CP-SAT needs integer coefficients
REQUIRED=('top','bottom','shoes')
WARMTH_NAMES={1:'light',2:'moderate',3:'warm'}


class _Problem:
    """CP-SAT model of one request. objective=False builds the pure feasibility model used for diagnosis."""

    def __init__(self, wardrobe, request, objective=True, compat=None, prefs=None, weights=None):
        request=normalize_request(request)
        self.wardrobe=wardrobe; self.request=request; self.days=request['days']
        self.model=m=cp_model.CpModel()
        n=len(self.days)
        self.x={(d,x['id']):m.NewBoolVar(f"x_{d}_{x['id']}") for d in range(n) for x in wardrobe}
        self.groups={}  # label -> assumption literal
        by_cat={c:[x for x in wardrobe if x['category']==c] for c in CATEGORIES}
        for d in range(n):
            for c in REQUIRED: m.AddExactlyOne(self.x[d,x['id']] for x in by_cat[c])
            m.AddAtMostOne(self.x[d,x['id']] for x in by_cat['jacket'])
        for d,day in enumerate(self.days):
            lit=self._lit(('formality',d))
            for x in wardrobe:
                if x['formality']!=day['formality']: m.AddImplication(lit,self.x[d,x['id']].Not())
            if day['min_warmth']>1:
                warm=[self.x[d,x['id']] for x in by_cat['top']+by_cat['jacket'] if x['warmth']>=day['min_warmth']]
                m.AddBoolOr(warm+[self._lit(('warmth',d)).Not()])
            if d and request['avoid_same_bottom_consecutive_days']:
                lit=self._lit(('no_repeat',d))
                for x in by_cat['bottom']: m.AddBoolOr([self.x[d-1,x['id']].Not(),self.x[d,x['id']].Not(),lit.Not()])
            if day.get('rain'):
                m.AddBoolOr([self.x[d,x['id']] for x in by_cat['jacket'] if x.get('waterproof')]+[self._lit(('rain',d)).Not()])
        pos={day['day']:d for d,day in enumerate(self.days)}
        for c in request['forbidden_colours']:
            lit=self._lit(('colour',c.lower()))
            for x in wardrobe:
                if x['color'].strip().lower()==c.strip().lower():
                    for d in range(n): m.AddImplication(lit,self.x[d,x['id']].Not())
        known={x['id'] for x in wardrobe}
        for i in request['once_only_item_ids']:
            if i in known: m.Add(sum(self.x[d,i] for d in range(n))<=1).OnlyEnforceIf(self._lit(('once',i)))
        for q in request['required_items']:
            i=q['item_id']; lit=self._lit(('require',(i,q['day'] or '')))
            if q['day']: m.AddImplication(lit,self.x[pos[q['day']],i])
            else: m.AddBoolOr([self.x[d,i] for d in range(n)]+[lit.Not()])
        for i in least_worn_ids(wardrobe,request):
            m.AddBoolOr([self.x[d,i] for d in range(n)]+[self._lit(('least_worn',i)).Not()])
        for x in wardrobe:
            for kind,applies in (('exclude',x['id'] in request['forbidden_item_ids']),('unavailable',not x['available'])):
                if applies:
                    lit=self._lit((kind,x['id']))
                    for d in range(n): m.AddImplication(lit,self.x[d,x['id']].Not())
            rw=x.get('remaining_wears')
            if rw is not None and rw<n:
                m.Add(sum(self.x[d,x['id']] for d in range(n))<=rw).OnlyEnforceIf(self._lit(('wear_limit',x['id'])))
        if objective: self._objective(compat,prefs,{**DEFAULT_WEIGHTS,**(weights or {})})

    def _lit(self, label):
        lit=self.model.NewBoolVar(str(label)); self.groups[label]=lit
        return lit

    def _usable(self, x, day):
        return x['available'] and x['id'] not in self.request['forbidden_item_ids'] and not colour_banned(x,self.request) and x['formality']==day['formality'] and x.get('remaining_wears')!=0

    def _objective(self, compat, prefs, w):
        m=self.model; n=len(self.days); terms=[]
        peak=max([x.get('wear_count',0) for x in self.wardrobe]+[1])
        for x in self.wardrobe:
            uses=[self.x[d,x['id']] for d in range(n)]
            count=sum(uses)
            used=m.NewBoolVar('used_'+x['id']); m.Add(count>=used)
            extra=m.NewIntVar(0,n,'extra_'+x['id']); m.Add(extra>=count-1)
            # Jackets are optional: rewarding their use would add outerwear on mild days just to raise utilization.
            terms+=[(0 if x['category']=='jacket' else w['utilization'],used),(-w['repetition'],extra)]
            item_score=-w['history']*x.get('wear_count',0)/peak+w['preference']*(prefs.item_score(x) if prefs else 0)
            if x['category']=='jacket': item_score-=w['jacket']
            terms+=[(item_score,v) for v in uses]
        # Same top + bottom + shoes on two days: per-garment penalties alone are outweighed by strong pair scores,
        # which made the optimiser wear its favourite outfit again on long horizons.
        if w['outfit_repeat']:
            core={c:[x for x in self.wardrobe if x['category']==c] for c in ('top','bottom','shoes')}
            for d in range(n):
                for e in range(d+1,n):
                    both={c:[x['id'] for x in v if self._usable(x,self.days[d]) and self._usable(x,self.days[e])] for c,v in core.items()}
                    if not all(both.values()): continue
                    rep=m.NewBoolVar(f'repeat_{d}_{e}')
                    for t_ in both['top']:
                        for b in both['bottom']:
                            for s_ in both['shoes']:
                                m.Add(rep>=sum(self.x[k,i] for k in (d,e) for i in (t_,b,s_))-5)
                    terms.append((-w['outfit_repeat'],rep))
        for d,day in enumerate(self.days):
            usable={c:[x for x in self.wardrobe if x['category']==c and self._usable(x,day)] for c in CATEGORIES}
            for ca,cb in PAIR_TYPES:
                for a in usable[ca]:
                    # Jacket pairs are centred on the jacket's mean score with its partners: choosing a jacket that
                    # suits the outfit is rewarded, but wearing a jacket is not rewarded in itself (the jacket is optional).
                    raw={b['id']:compat(a,b) for b in usable[cb]} if compat is not None else {}
                    centre=sum(raw.values())/len(raw) if raw and ca=='jacket' else 0.5
                    for b in usable[cb]:
                        s=0.0
                        if compat is not None: s+=w['compatibility']*2*(raw[b['id']]-centre)
                        if prefs is not None: s+=w['preference']*prefs.pair_score(a,b)
                        if abs(s)<1e-3: continue
                        xa,xb=self.x[d,a['id']],self.x[d,b['id']]
                        p=m.NewBoolVar(f"p_{d}_{a['id']}_{b['id']}")
                        if s>0: m.AddImplication(p,xa); m.AddImplication(p,xb)      # p <= xa AND xb
                        else: m.AddBoolOr([xa.Not(),xb.Not(),p])                    # p >= xa AND xb
                        terms.append((s,p))
        m.Maximize(sum(int(round(SCALE*c))*v for c,v in terms if int(round(SCALE*c))))

    def solve(self, assumptions, time_limit=10.0, workers=8, seed=0):
        m=self.model; m.ClearAssumptions(); m.AddAssumptions([self.groups[g] for g in assumptions])
        solver=cp_model.CpSolver()
        solver.parameters.num_workers=workers
        solver.parameters.random_seed=seed
        if config.solver().get('deterministic',False):
            # Bit-for-bit reproducible across runs: interleaved parallel search under a deterministic time budget (slower).
            solver.parameters.interleave_search=True; solver.parameters.max_deterministic_time=time_limit
        else:
            # Wall-clock limit: when the limit is hit before optimality is proved, the returned plan may differ between
            # runs (the solve status, OPTIMAL or FEASIBLE, is recorded with every plan).
            solver.parameters.max_time_in_seconds=time_limit
        return solver,solver.Solve(m)


def _missing_categories(wardrobe):
    return [c for c in REQUIRED if not any(x['category']==c for x in wardrobe)]


def plan_cpsat(wardrobe, request, compat=None, prefs=None, weights=None, time_limit=None, diagnose=True, seed=None):
    """Plan all days jointly. Returns the same dict as plan_outfits plus `solver` and, when infeasible, `diagnosis`.

    compat: optional function (item_a, item_b) -> score in [0, 1].
    prefs:  optional object with item_score(item) and pair_score(item_a, item_b) (see preferences.py).
    """
    request=check_request(request,wardrobe)
    cfg=config.solver()
    time_limit=cfg.get('time_limit',10.0) if time_limit is None else time_limit
    seed=cfg.get('seed',0) if seed is None else seed
    missing=_missing_categories(wardrobe)
    if missing:
        msg='Your wardrobe has no '+' or '.join(missing)+': every outfit needs a top, a bottom and shoes.'
        return dict(status='infeasible',outfits=[],message=msg,diagnosis=dict(conflict=[],explanation=msg,relaxations=[]),solver=dict(status='MODEL_INVALID'))
    p=_Problem(wardrobe,request,True,compat,prefs,weights)
    solver,status=p.solve(list(p.groups),time_limit,workers=cfg.get('workers',8),seed=seed)
    info=dict(status=solver.StatusName(status),wall_time=round(solver.WallTime(),4))
    if status in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        outfits=[]
        for d,day in enumerate(p.days):
            o=dict(day=day['day'],top=None,bottom=None,shoes=None,jacket=None)
            for x in wardrobe:
                if solver.Value(p.x[d,x['id']]): o[x['category']]=x['id']
            outfits.append(o)
        info.update(objective=solver.ObjectiveValue()/SCALE,optimal=status==cp_model.OPTIMAL)
        return dict(status='success',outfits=outfits,message='',solver=info)
    if status!=cp_model.INFEASIBLE:
        return dict(status='infeasible',outfits=[],message='The solver reached its time limit without finding a plan; try fewer days.',solver=info,diagnosis=None)
    diag=diagnose_infeasibility(wardrobe,request) if diagnose else None
    return dict(status='infeasible',outfits=[],message=diag['explanation'] if diag else 'No plan satisfies all hard constraints.',solver=info,diagnosis=diag)


# ---------------------------------------------------------------- infeasibility diagnosis

def is_feasible(wardrobe, request, time_limit=5.0):
    if _missing_categories(wardrobe): return False
    p=_Problem(wardrobe,request,objective=False)
    _,status=p.solve(list(p.groups),time_limit,workers=1)
    return status in (cp_model.OPTIMAL,cp_model.FEASIBLE)


def minimal_conflict(wardrobe, request, time_limit=5.0):
    """A minimal set of hard-constraint groups that cannot hold together (labels), or None if feasible.

    CP-SAT returns a sufficient set of assumptions for infeasibility (an unsat core); it is then
    shrunk by deletion: a group is dropped whenever the rest is still infeasible.
    """
    p=_Problem(wardrobe,request,objective=False)
    solver,status=p.solve(list(p.groups),time_limit,workers=1)
    if status!=cp_model.INFEASIBLE: return None
    by_index={lit.Index():g for g,lit in p.groups.items()}
    core=[by_index[i] for i in solver.SufficientAssumptionsForInfeasibility() if i in by_index] or list(p.groups)
    for g in list(core):
        trial=[c for c in core if c!=g]
        _,s=p.solve(trial,time_limit,workers=1)
        if s==cp_model.INFEASIBLE: core=trial
    return core


def describe(label, wardrobe, request):
    kind,key=label; request=normalize_request(request); days=request['days']
    name={x['id']:x['name'] for x in wardrobe}
    if kind=='formality': return f"{days[key]['day']} must be {days[key]['formality']}"
    if kind=='warmth': return f"{days[key]['day']} needs {WARMTH_NAMES[days[key]['min_warmth']]} warmth (a top or outerwear rated {days[key]['min_warmth']} or more)"
    if kind=='exclude': return f"you left out {name[key]}"
    if kind=='unavailable': return f"{name[key]} is marked unavailable"
    if kind=='wear_limit':
        rw=next(x['remaining_wears'] for x in wardrobe if x['id']==key)
        return f"{name[key]} has {rw} wear{'s' if rw!=1 else ''} left before washing"
    if kind=='no_repeat': return f"the same trousers cannot be worn on {days[key-1]['day']} and {days[key]['day']}"
    if kind=='rain': return f"{days[key]['day']} is rainy, so a waterproof jacket is needed"
    if kind=='colour': return f"you left out {key} garments"
    if kind=='once': return f"{name[key]} may be worn only once"
    if kind=='require':
        item,day=key; return f"{name[item]} must be worn"+(f" on {day}" if day else '')
    if kind=='least_worn': return f"{name[key]} is one of the {request.get('include_least_worn')} least-worn garments you asked to wear"
    return str(label)


def _relaxed(wardrobe, request, label):
    """(description, wardrobe, request) after relaxing one constraint group, or None if not relaxable."""
    kind,key=label; w=copy.deepcopy(wardrobe); r=normalize_request(request); days=r['days']
    name={x['id']:x['name'] for x in w}
    if kind=='formality':
        other='casual' if days[key]['formality']=='formal' else 'formal'
        days[key]['formality']=other; return f"make {days[key]['day']} {other}",w,r
    if kind=='warmth':
        days[key]['min_warmth']-=1; return f"accept {WARMTH_NAMES[days[key]['min_warmth']]} warmth on {days[key]['day']}",w,r
    if kind=='exclude':
        r['forbidden_item_ids'].remove(key); return f"allow {name[key]} again",w,r
    if kind=='unavailable':
        next(x for x in w if x['id']==key)['available']=True; return f"make {name[key]} available",w,r
    if kind=='wear_limit':
        next(x for x in w if x['id']==key)['remaining_wears']=None; return f"wash {name[key]} during the period",w,r
    if kind=='no_repeat':
        r['avoid_same_bottom_consecutive_days']=False; return 'allow the same trousers on consecutive days',w,r
    if kind=='rain':
        days[key]['rain']=False; return f"go without a waterproof jacket on {days[key]['day']}",w,r
    if kind=='colour':
        r['forbidden_colours']=[c for c in r['forbidden_colours'] if c.strip().lower()!=key]; return f"allow {key} garments again",w,r
    if kind=='once':
        r['once_only_item_ids'].remove(key); return f"allow {name[key]} to be worn twice",w,r
    if kind=='require':
        item,day=key; r['required_items']=[q for q in r['required_items'] if (q['item_id'],q['day'] or '')!=(item,day)]
        return f"do not require {name[item]}"+(f" on {day}" if day else ''),w,r
    if kind=='least_worn':
        others=[i for i in least_worn_ids(wardrobe,request) if i!=key]
        r['include_least_worn']=0; r['required_items']+=[dict(item_id=i,day=None) for i in others if not any(q['item_id']==i for q in r['required_items'])]
        return f"do not require {name[key]} among the least-worn garments",w,r
    return None


def diagnose_infeasibility(wardrobe, request, time_limit=5.0):
    """Explain why no plan exists and which single relaxations would make one possible.

    Nothing is relaxed automatically: the relaxations are suggestions for the user to accept.
    """
    if _missing_categories(wardrobe):
        msg='Your wardrobe has no '+' or '.join(_missing_categories(wardrobe))+'.'
        return dict(conflict=[],explanation=msg,relaxations=[])
    core=minimal_conflict(wardrobe,request,time_limit)
    if core is None: return None
    reasons=[describe(g,wardrobe,request) for g in core]
    relaxations=[]; options=[]
    for g in core:
        relaxed=_relaxed(wardrobe,request,g)
        if relaxed and is_feasible(relaxed[1],relaxed[2],time_limit):
            relaxations.append(relaxed[0])
            before={x['id']:x for x in wardrobe}
            changes={x['id']:{k:v for k,v in x.items() if before[x['id']].get(k)!=v} for x in relaxed[1] if x!=before[x['id']]}
            options.append(dict(text=relaxed[0],constraint=_jsonable(g),request=relaxed[2],item_changes=changes))
    explanation=('No plan can satisfy all your requirements. These conflict: '+'; '.join(reasons)+'.') if reasons else 'No plan satisfies all hard constraints.'
    if relaxations: explanation+=' Any one of these would make a plan possible: '+'; '.join(relaxations)+'.'
    return dict(conflict=[_jsonable(g) for g in core],reasons=reasons,explanation=explanation,relaxations=relaxations,options=options)


def _jsonable(label):
    kind,key=label
    return [kind,list(key) if isinstance(key,tuple) else key]


def apply_relaxation(wardrobe, option):
    """(wardrobe, request) after a relaxation the user has CONFIRMED; the stored wardrobe itself is not modified."""
    w=copy.deepcopy(wardrobe)
    for x in w: x.update(option.get('item_changes',{}).get(x['id'],{}))
    return w,copy.deepcopy(option['request'])
