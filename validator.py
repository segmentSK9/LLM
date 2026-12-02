from collections import Counter
from schema import check_request


def validate_plan(wardrobe,request,plan):
    """Independent check of a plan against the compiled request (does not reuse planner code)."""
    check_request(request,wardrobe)
    errors=[]; index={x['id']:x for x in wardrobe}; outfits=plan.get('outfits',[])
    if plan.get('status')!='success': return dict(valid=False,violations=['No successful plan to validate'])
    if not isinstance(outfits,list) or len(outfits)!=len(request['days']): return dict(valid=False,violations=[f"Expected {len(request['days'])} outfits"])
    previous=None; usage=Counter()
    for d,o in zip(request['days'],outfits):
        day=d['day']; warmth=0
        if o.get('day')!=day: errors.append(f'{day}: wrong day')
        for cat in ('top','bottom','shoes','jacket'):
            item=o.get(cat)
            if cat=='jacket' and item is None: continue
            x=index.get(item)
            if not x or x['category']!=cat: errors.append(f'{day}: invalid {cat} ID'); continue
            usage[item]+=1
            if not x['available'] or item in request['forbidden_item_ids']: errors.append(f'{day}: unavailable or forbidden {item}')
            if x['formality']!=d['formality']: errors.append(f'{day}: wrong formality {item}')
            if cat in ('top','jacket'): warmth=max(warmth,x['warmth'])
        if warmth<d['min_warmth']: errors.append(f'{day}: insufficient warmth')
        if previous is not None and request['avoid_same_bottom_consecutive_days'] and previous==o.get('bottom'): errors.append(f'{day}: repeated bottom')
        previous=o.get('bottom')
    for item,count in usage.items():
        limit=index[item].get('remaining_wears')
        if limit is not None and count>limit: errors.append(f'{item}: worn {count} times but only {limit} wears left before washing')
    return dict(valid=not errors,violations=errors)
