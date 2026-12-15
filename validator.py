"""Independent check of a plan against a compiled request (does not reuse planner code)."""
from __future__ import annotations

from collections import Counter
from typing import Any

from schema import check_request, colour_banned, least_worn_ids


def validate_plan(wardrobe: list[dict], request: dict, plan: dict) -> dict[str, Any]:
    request = check_request(request, wardrobe)
    errors: list[str] = []; index = {x['id']: x for x in wardrobe}; outfits = plan.get('outfits', [])
    if plan.get('status') != 'success': return dict(valid=False, violations=['No successful plan to validate'])
    if not isinstance(outfits, list) or len(outfits) != len(request['days']): return dict(valid=False, violations=[f"Expected {len(request['days'])} outfits"])
    previous = None; usage: Counter = Counter(); worn_on: dict[str, set] = {}
    for d, o in zip(request['days'], outfits):
        day = d['day']; warmth = 0; waterproof = False
        if o.get('day') != day: errors.append(f'{day}: wrong day')
        for cat in ('top', 'bottom', 'shoes', 'jacket'):
            item = o.get(cat)
            if cat == 'jacket' and item is None: continue
            x = index.get(item)
            if not x or x['category'] != cat: errors.append(f'{day}: invalid {cat} ID'); continue
            usage[item] += 1; worn_on.setdefault(item, set()).add(day)
            if not x['available'] or item in request['forbidden_item_ids']: errors.append(f'{day}: unavailable or forbidden {item}')
            if colour_banned(x, request): errors.append(f"{day}: forbidden colour {x['color']} ({item})")
            if x['formality'] != d['formality']: errors.append(f'{day}: wrong formality {item}')
            if cat in ('top', 'jacket'): warmth = max(warmth, x['warmth'])
            if cat == 'jacket' and x.get('waterproof'): waterproof = True
        if warmth < d['min_warmth']: errors.append(f'{day}: insufficient warmth')
        if d.get('rain') and not waterproof: errors.append(f'{day}: rain but no waterproof jacket')
        if previous is not None and request['avoid_same_bottom_consecutive_days'] and previous == o.get('bottom'): errors.append(f'{day}: repeated bottom')
        previous = o.get('bottom')
    for item, count in usage.items():
        limit = index[item].get('remaining_wears')
        if limit is not None and count > limit: errors.append(f'{item}: worn {count} times but only {limit} wears left before washing')
        if item in request['once_only_item_ids'] and count > 1: errors.append(f'{item}: worn {count} times but must not be repeated')
    for q in request['required_items']:
        days = worn_on.get(q['item_id'], set())
        if (q['day'] is None and not days) or (q['day'] is not None and q['day'] not in days):
            errors.append(f"{q['item_id']}: required" + (f" on {q['day']}" if q['day'] else '') + ' but not worn')
    for i in least_worn_ids(wardrobe, request):
        if i not in usage: errors.append(f'{i}: one of the least-worn garments to include, but not worn')
    return dict(valid=not errors, violations=errors)
