"""Backtracking baseline planner (system S0; the original REWEAR planner, kept for comparison with CP-SAT)."""
from __future__ import annotations

from collections import Counter
from itertools import product

from schema import check_request, CATEGORIES, colour_banned, least_worn_ids

PIECES = ('top', 'bottom', 'shoes', 'jacket')


def _pieces(outfit):
    return [outfit[c] for c in PIECES if outfit.get(c)]


def plan_outfits(wardrobe: list[dict], request: dict) -> dict:
    """Backtracking search over 1-7 days.

    Hard constraints: availability, forbidden items and colours, exact formality, warmth (max of top/jacket),
    rain (waterproof jacket), no consecutive bottom (optional), per-item `remaining_wears` (laundry capacity
    over the whole plan, None = unlimited), once-only garments, required garments (on a day or anywhere) and
    the k least-worn garments. Soft preference (ordering only, never changes feasibility): rotate the
    wardrobe by trying least-worn items and pieces not yet used in the plan first.
    """
    request = check_request(request, wardrobe)
    index = {x['id']: x for x in wardrobe}
    capacity = {x['id']: x.get('remaining_wears') for x in wardrobe}
    for i in request['once_only_item_ids']:
        capacity[i] = 1 if capacity[i] is None else min(capacity[i], 1)
    usable = lambda x: x['available'] and x['id'] not in request['forbidden_item_ids'] and not colour_banned(x, request) and capacity[x['id']] != 0
    on_day = {}
    for q in request['required_items']:
        if q['day']: on_day.setdefault(q['day'], set()).add(q['item_id'])
    anywhere = {q['item_id'] for q in request['required_items'] if q['day'] is None} | set(least_worn_ids(wardrobe, request))
    candidates = []
    for day in request['days']:
        groups = {c: [x for x in wardrobe if x['category'] == c and usable(x) and x['formality'] == day['formality']] for c in CATEGORIES}
        jackets = [j for j in groups['jacket'] if j.get('waterproof')] if day.get('rain') else [None] + groups['jacket']
        must = on_day.get(day['day'], set())
        options = []
        for t, b, s, j in product(groups['top'], groups['bottom'], groups['shoes'], jackets):
            if max(t['warmth'], j['warmth'] if j else 0) < day['min_warmth']: continue
            o = dict(day=day['day'], top=t['id'], bottom=b['id'], shoes=s['id'], jacket=j['id'] if j else None)
            if must - set(_pieces(o)): continue
            options.append(o)
        if not options:
            missing = ', '.join(c for c in ('top', 'bottom', 'shoes') if not groups[c]) or 'none'
            return dict(status='infeasible', outfits=[], message=f"{day['day']}: no available combination meets formality, warmth, rain and required garments; missing categories: {missing}.")
        options.sort(key=lambda o: (o['jacket'] is not None, sum(index[i].get('wear_count', 0) for i in _pieces(o))))
        candidates.append(options)
    n = len(candidates)
    limited = sorted(i for i, c in capacity.items() if c is not None)
    formalities = [d['formality'] for d in request['days']]

    def enough_capacity(i, used):
        """Necessary condition: each (category, dress code) still has enough wears for the remaining days."""
        for f in set(formalities[i:]):
            need = formalities[i:].count(f)
            for c in ('top', 'bottom', 'shoes'):
                total = 0
                for x in wardrobe:
                    if x['category'] == c and x['formality'] == f and usable(x):
                        if capacity[x['id']] is None: total = need; break
                        total += capacity[x['id']] - used[x['id']]
                if total < need: return False
        return True

    failed = set(); budget = [200_000]

    def search(i, path, used):
        missing = anywhere - {x for x in used if used[x] > 0}
        if i == n: return path if not missing else None
        if len(missing) > 4 * (n - i): return None  # at most 4 garments per remaining day
        state = (i, path[-1]['bottom'] if path else None, tuple(used[x] for x in limited), frozenset(missing))
        if state in failed or not enough_capacity(i, used): return None
        for o in sorted(candidates[i], key=lambda o: (-len(missing & set(_pieces(o))), sum(used[x] for x in _pieces(o)))):
            budget[0] -= 1
            if budget[0] < 0: return None
            if path and request['avoid_same_bottom_consecutive_days'] and o['bottom'] == path[-1]['bottom']: continue
            if any(capacity[x] is not None and used[x] >= capacity[x] for x in _pieces(o)): continue
            used.update(_pieces(o))
            result = search(i + 1, path + [o], used)
            used.subtract(_pieces(o))
            if result is not None: return result
        failed.add(state)
        return None

    result = search(0, [], Counter())
    if result: return dict(status='success', outfits=result, message='')
    if budget[0] < 0: return dict(status='infeasible', outfits=[], message='Search limit reached before a plan was found; try fewer days or fewer restrictions.')
    return dict(status='infeasible', outfits=[], message='No plan satisfies the repetition, laundry and required-garment limits.')
