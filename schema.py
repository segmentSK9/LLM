DAYS=['Monday','Tuesday','Wednesday']
def check_request(r, wardrobe):
    if not isinstance(r,dict) or set(r)!={'days','avoid_same_bottom_consecutive_days','forbidden_item_ids'}: raise ValueError('Invalid request fields')
    if type(r['avoid_same_bottom_consecutive_days']) is not bool: raise ValueError('Invalid repetition flag')
    ids=r['forbidden_item_ids']
    if not isinstance(ids,list) or any(not isinstance(i,str) or i not in {x['id'] for x in wardrobe} for i in ids): raise ValueError('Unknown forbidden item')
    if not isinstance(r['days'],list) or len(r['days'])!=3: raise ValueError('Exactly three days required')
    for d in r['days']:
        if not isinstance(d,dict) or set(d)!={'day','formality','min_warmth'} or d['formality'] not in ('casual','formal') or type(d['min_warmth']) is not int or d['min_warmth'] not in (1,2,3): raise ValueError('Invalid day constraints')
    if [d['day'] for d in r['days']]!=DAYS: raise ValueError('Use Monday through Wednesday in order')
    return r
