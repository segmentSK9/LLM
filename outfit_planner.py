from itertools import product
from schema import check_request

def plan_outfits(wardrobe, request):
    check_request(request,wardrobe)
    candidates=[]
    for day in request['days']:
        groups={c:[x for x in wardrobe if x['category']==c and x['available'] and x['id'] not in request['forbidden_item_ids'] and x['formality']==day['formality']] for c in ('top','bottom','shoes','jacket')}
        options=[]
        for t,b,s,j in product(groups['top'],groups['bottom'],groups['shoes'],[None]+groups['jacket']):
            if max(t['warmth'],j['warmth'] if j else 0)<day['min_warmth']: continue
            options.append(dict(day=day['day'],top=t['id'],bottom=b['id'],shoes=s['id'],jacket=j['id'] if j else None))
        if not options: return dict(status='infeasible',outfits=[],message=f"{day['day']}: no available combination meets formality and warmth; missing categories: {', '.join(c for c in ('top','bottom','shoes') if not groups[c]) or 'none'}.")
        candidates.append(options)
    def search(i, path):
        if i==3: return path
        for o in candidates[i]:
            if path and request['avoid_same_bottom_consecutive_days'] and o['bottom']==path[-1]['bottom']: continue
            result=search(i+1,path+[o])
            if result is not None: return result
    result=search(0,[])
    return dict(status='success' if result else 'infeasible',outfits=result or [],message='' if result else 'No plan satisfies consecutive-bottom restriction.')
