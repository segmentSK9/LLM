from schema import check_request

def validate_plan(wardrobe,request,plan):
    check_request(request,wardrobe)
    errors=[]; index={x['id']:x for x in wardrobe}; outfits=plan.get('outfits',[])
    if plan.get('status')!='success': return dict(valid=False,violations=['No successful plan to validate'])
    if not isinstance(outfits,list) or len(outfits)!=3: return dict(valid=False,violations=['Expected three outfits'])
    previous=None
    for d,o in zip(request['days'],outfits):
        day=d['day']; warmth=0
        if o.get('day')!=day: errors.append(f'{day}: wrong day')
        for cat in ('top','bottom','shoes','jacket'):
            item=o.get(cat)
            if cat=='jacket' and item is None: continue
            x=index.get(item)
            if not x or x['category']!=cat: errors.append(f'{day}: invalid {cat} ID'); continue
            if not x['available'] or item in request['forbidden_item_ids']: errors.append(f'{day}: unavailable or forbidden {item}')
            if x['formality']!=d['formality']: errors.append(f'{day}: wrong formality {item}')
            if cat in ('top','jacket'): warmth=max(warmth,x['warmth'])
        if warmth<d['min_warmth']: errors.append(f'{day}: insufficient warmth')
        if previous is not None and request['avoid_same_bottom_consecutive_days'] and previous==o.get('bottom'): errors.append(f'{day}: repeated bottom')
        previous=o.get('bottom')
    return dict(valid=not errors,violations=errors)
