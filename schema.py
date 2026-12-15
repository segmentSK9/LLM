"""Constraint vocabulary of REWEAR (shared by the compiler, the planners, the validator and the benchmark).

A compiled request (schema v2) is
    days                         1-7 consecutive weekdays: {day, formality, min_warmth, rain}
    avoid_same_bottom_consecutive_days   bool
    forbidden_item_ids           garments never to wear
    forbidden_colours            colours never to wear ("no red")
    required_items               [{item_id, day}]: wear this garment on that day (day null = on some day)
    once_only_item_ids           garments worn at most once in the plan ("don't repeat the blazer")
    include_least_worn           k: wear each of the k least-worn eligible garments at least once
The v1 keys (days without rain, the three original root keys) remain valid: check_request fills defaults.
"""
from __future__ import annotations

import copy
from typing import Any

WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
DAYS = WEEKDAYS[:3]  # default horizon used by the LLM assistant and the examples
MAX_DAYS = 7
CATEGORIES = ('top', 'bottom', 'shoes', 'jacket')
CORE = ('top', 'bottom', 'shoes')
FORMALITIES = ('casual', 'formal')
WARMTH_LEVELS = (1, 2, 3)
SEASONS = ('all', 'summer', 'winter', 'mid')
MAX_LEAST_WORN = 7
ITEM_KEYS = {'id', 'name', 'category', 'color', 'formality', 'warmth', 'available'}
OPTIONAL_ITEM_KEYS = {'remaining_wears', 'wear_count', 'style', 'season', 'waterproof'}
REQUIRED_KEYS = {'days', 'avoid_same_bottom_consecutive_days', 'forbidden_item_ids'}
OPTIONAL_KEYS = {'forbidden_colours': list, 'required_items': list, 'once_only_item_ids': list, 'include_least_worn': int}
DAY_KEYS = {'day', 'formality', 'min_warmth'}

Request = dict[str, Any]
Item = dict[str, Any]


def normalize_request(r: Request) -> Request:
    """Deep copy with every optional v2 field filled with its default."""
    out = copy.deepcopy(r)
    for d in out.get('days', []):
        if isinstance(d, dict):
            d.setdefault('rain', False)
    out.setdefault('forbidden_colours', [])
    out.setdefault('required_items', [])
    out.setdefault('once_only_item_ids', [])
    out.setdefault('include_least_worn', 0)
    return out


def check_request(r: Request, wardrobe: list[Item]) -> Request:
    """Validate a compiled request strictly and return a normalised copy (v2 defaults filled)."""
    if not isinstance(r, dict) or not REQUIRED_KEYS <= set(r) or set(r) - REQUIRED_KEYS - set(OPTIONAL_KEYS):
        raise ValueError('Invalid request fields')
    if type(r['avoid_same_bottom_consecutive_days']) is not bool: raise ValueError('Invalid repetition flag')
    ids = {x['id'] for x in wardrobe}
    def known(lst, what):
        if not isinstance(lst, list) or any(not isinstance(i, str) or i not in ids for i in lst): raise ValueError(f'Unknown {what}')
    known(r['forbidden_item_ids'], 'forbidden item')
    if not isinstance(r['days'], list) or not 1 <= len(r['days']) <= MAX_DAYS: raise ValueError(f'Between 1 and {MAX_DAYS} days required')
    for d in r['days']:
        if (not isinstance(d, dict) or not DAY_KEYS <= set(d) or set(d) - DAY_KEYS - {'rain'} or d['formality'] not in FORMALITIES
                or type(d['min_warmth']) is not int or d['min_warmth'] not in WARMTH_LEVELS or d['day'] not in WEEKDAYS
                or ('rain' in d and type(d['rain']) is not bool)):
            raise ValueError('Invalid day constraints')
    names = [d['day'] for d in r['days']]
    for a, b in zip(names, names[1:]):
        if WEEKDAYS.index(b) != (WEEKDAYS.index(a) + 1) % 7: raise ValueError('Days must be consecutive weekdays in order')
    if len(set(names)) != len(names): raise ValueError('Days must be distinct')
    for k, typ in OPTIONAL_KEYS.items():
        if k in r and type(r[k]) is not typ: raise ValueError(f'Invalid {k}')
    if 'forbidden_colours' in r and any(not isinstance(c, str) or not c.strip() for c in r['forbidden_colours']): raise ValueError('Invalid colour')
    if 'once_only_item_ids' in r: known(r['once_only_item_ids'], 'once-only item')
    for q in r.get('required_items', []):
        if not isinstance(q, dict) or set(q) != {'item_id', 'day'} or q['item_id'] not in ids or (q['day'] is not None and q['day'] not in names):
            raise ValueError('Invalid required item')
    k = r.get('include_least_worn', 0)
    if not 0 <= k <= MAX_LEAST_WORN: raise ValueError(f'include_least_worn must be 0-{MAX_LEAST_WORN}')
    return normalize_request(r)


def colour_banned(x: Item, request: Request) -> bool:
    return x['color'].strip().lower() in {c.strip().lower() for c in request.get('forbidden_colours', [])}


def least_worn_ids(wardrobe: list[Item], request: Request) -> list[str]:
    """The k least-worn garments the request asks to include (definition shared by planners, validator and gold).

    Eligible: a top, bottom or pair of shoes that is available, not excluded (by ID or colour), not out of
    wears, and whose dress code is used on at least one day of the plan. Ties broken by garment ID.
    """
    k = request.get('include_least_worn', 0)
    if not k: return []
    codes = {d['formality'] for d in request['days']}
    eligible = [x for x in wardrobe if x['category'] in CORE and x['available'] and x['id'] not in request['forbidden_item_ids']
                and not colour_banned(x, request) and x.get('remaining_wears') != 0 and x['formality'] in codes]
    eligible.sort(key=lambda x: (x.get('wear_count', 0), x['id']))
    return [x['id'] for x in eligible[:k]]


def check_item(x: Item) -> Item:
    """Validate one wardrobe garment."""
    if not isinstance(x, dict) or not ITEM_KEYS <= set(x) or set(x) - ITEM_KEYS - OPTIONAL_ITEM_KEYS: raise ValueError('Invalid garment fields')
    if not isinstance(x['id'], str) or not x['id'].strip(): raise ValueError('Invalid garment ID')
    if not isinstance(x['name'], str) or not x['name'].strip() or len(x['name']) > 60: raise ValueError('Garment name must be 1-60 characters')
    if x['category'] not in CATEGORIES: raise ValueError('Invalid category')
    if not isinstance(x['color'], str) or not x['color'].strip(): raise ValueError('Invalid color')
    if x['formality'] not in FORMALITIES: raise ValueError('Invalid formality')
    if type(x['warmth']) is not int or x['warmth'] not in WARMTH_LEVELS: raise ValueError('Invalid warmth')
    if type(x['available']) is not bool: raise ValueError('Invalid availability flag')
    rw = x.get('remaining_wears')
    if rw is not None and (type(rw) is not int or rw < 0): raise ValueError('Invalid remaining wears')
    if 'season' in x and x['season'] not in SEASONS: raise ValueError('Invalid season')
    if 'waterproof' in x and type(x['waterproof']) is not bool: raise ValueError('Invalid waterproof flag')
    return x
