from collections import Counter
from itertools import product
from schema import check_request, CATEGORIES

PIECES=('top','bottom','shoes','jacket')


def _pieces(outfit):
    return [outfit[c] for c in PIECES if outfit.get(c)]


def plan_outfits(wardrobe, request):
    """Backtracking search over 1-7 days.

    Hard constraints: availability, forbidden items, exact formality, warmth
    (max of top/jacket), no consecutive bottom (optional) and per-item
    `remaining_wears` (laundry capacity over the whole plan, None = unlimited).
    Soft preference (ordering only, never changes feasibility): rotate the
    wardrobe by trying least-worn items and pieces not yet used in the plan first.
    """
    check_request(request,wardrobe)
    index={x['id']:x for x in wardrobe}
    capacity={x['id']:x.get('remaining_wears') for x in wardrobe}
    usable=lambda x: x['available'] and x['id'] not in request['forbidden_item_ids'] and capacity[x['id']]!=0
    candidates=[]
    for day in request['days']:
        groups={c:[x for x in wardrobe if x['category']==c and usable(x) and x['formality']==day['formality']] for c in CATEGORIES}
        options=[]
        for t,b,s,j in product(groups['top'],groups['bottom'],groups['shoes'],[None]+groups['jacket']):
            if max(t['warmth'],j['warmth'] if j else 0)<day['min_warmth']: continue
            options.append(dict(day=day['day'],top=t['id'],bottom=b['id'],shoes=s['id'],jacket=j['id'] if j else None))
        if not options:
            missing=', '.join(c for c in ('top','bottom','shoes') if not groups[c]) or 'none'
            return dict(status='infeasible',outfits=[],message=f"{day['day']}: no available combination meets formality and warmth; missing categories: {missing}.")
        options.sort(key=lambda o:(o['jacket'] is not None,sum(index[i].get('wear_count',0) for i in _pieces(o))))
        candidates.append(options)
    n=len(candidates)
    limited=sorted(i for i,c in capacity.items() if c is not None)
    formalities=[d['formality'] for d in request['days']]

    def enough_capacity(i, used):
        """Necessary condition: each (category, dress code) still has enough wears for the remaining days."""
        for f in set(formalities[i:]):
            need=formalities[i:].count(f)
            for c in ('top','bottom','shoes'):
                total=0
                for x in wardrobe:
                    if x['category']==c and x['formality']==f and usable(x):
                        if capacity[x['id']] is None: total=need; break
                        total+=capacity[x['id']]-used[x['id']]
                if total<need: return False
        return True

    failed=set(); budget=[200_000]

    def search(i, path, used):
        if i==n: return path
        state=(i,path[-1]['bottom'] if path else None,tuple(used[x] for x in limited))
        if state in failed or not enough_capacity(i,used): return None
        for o in sorted(candidates[i],key=lambda o:sum(used[x] for x in _pieces(o))):
            budget[0]-=1
            if budget[0]<0: return None
            if path and request['avoid_same_bottom_consecutive_days'] and o['bottom']==path[-1]['bottom']: continue
            if any(capacity[x] is not None and used[x]>=capacity[x] for x in _pieces(o)): continue
            used.update(_pieces(o))
            result=search(i+1,path+[o],used)
            used.subtract(_pieces(o))
            if result is not None: return result
        failed.add(state)
        return None

    result=search(0,[],Counter())
    if result: return dict(status='success',outfits=result,message='')
    if budget[0]<0: return dict(status='infeasible',outfits=[],message='Search limit reached before a plan was found; try fewer days or fewer restrictions.')
    return dict(status='infeasible',outfits=[],message='No plan satisfies the repetition and laundry limits.')
