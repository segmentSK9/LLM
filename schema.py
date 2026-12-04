WEEKDAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
DAYS=WEEKDAYS[:3]  # default horizon used by the LLM assistant and the examples
MAX_DAYS=7
CATEGORIES=('top','bottom','shoes','jacket')
FORMALITIES=('casual','formal')
WARMTH_LEVELS=(1,2,3)
ITEM_KEYS={'id','name','category','color','formality','warmth','available'}
OPTIONAL_ITEM_KEYS={'remaining_wears','wear_count','style'}


def check_request(r, wardrobe):
    """Validate a compiled request: 1-7 consecutive weekdays, exact constraint vocabulary."""
    if not isinstance(r,dict) or set(r)!={'days','avoid_same_bottom_consecutive_days','forbidden_item_ids'}: raise ValueError('Invalid request fields')
    if type(r['avoid_same_bottom_consecutive_days']) is not bool: raise ValueError('Invalid repetition flag')
    ids=r['forbidden_item_ids']
    if not isinstance(ids,list) or any(not isinstance(i,str) or i not in {x['id'] for x in wardrobe} for i in ids): raise ValueError('Unknown forbidden item')
    if not isinstance(r['days'],list) or not 1<=len(r['days'])<=MAX_DAYS: raise ValueError(f'Between 1 and {MAX_DAYS} days required')
    for d in r['days']:
        if not isinstance(d,dict) or set(d)!={'day','formality','min_warmth'} or d['formality'] not in FORMALITIES or type(d['min_warmth']) is not int or d['min_warmth'] not in WARMTH_LEVELS or d['day'] not in WEEKDAYS: raise ValueError('Invalid day constraints')
    names=[d['day'] for d in r['days']]
    for a,b in zip(names,names[1:]):
        if WEEKDAYS.index(b)!=(WEEKDAYS.index(a)+1)%7: raise ValueError('Days must be consecutive weekdays in order')
    return r


def check_item(x):
    """Validate one wardrobe garment."""
    if not isinstance(x,dict) or not ITEM_KEYS<=set(x) or set(x)-ITEM_KEYS-OPTIONAL_ITEM_KEYS: raise ValueError('Invalid garment fields')
    if not isinstance(x['id'],str) or not x['id'].strip(): raise ValueError('Invalid garment ID')
    if not isinstance(x['name'],str) or not x['name'].strip() or len(x['name'])>60: raise ValueError('Garment name must be 1-60 characters')
    if x['category'] not in CATEGORIES: raise ValueError('Invalid category')
    if not isinstance(x['color'],str) or not x['color'].strip(): raise ValueError('Invalid color')
    if x['formality'] not in FORMALITIES: raise ValueError('Invalid formality')
    if type(x['warmth']) is not int or x['warmth'] not in WARMTH_LEVELS: raise ValueError('Invalid warmth')
    if type(x['available']) is not bool: raise ValueError('Invalid availability flag')
    rw=x.get('remaining_wears')
    if rw is not None and (type(rw) is not int or rw<0): raise ValueError('Invalid remaining wears')
    return x
