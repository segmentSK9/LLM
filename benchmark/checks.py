"""Gold constraints as programs: one checker per constraint type of WARDROBE-PLAN.

Every plan is checked against
  * the STATED constraints of the request (benchmark item `gold_constraints`, one record per sentence), and
  * the IMPLICIT constraints every plan must meet: right days, complete outfits with real garments of the right
    category, availability, laundry limits, the dress code and warmth of every day (warmth from the forecast when
    the user stated none), no same bottom on consecutive days (default).
A plan is strictly valid when every check passes and no garment is invented.
These checkers are written independently of the planners and of validator.py (they read the gold request only).
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Callable

PIECES = ('top', 'bottom', 'shoes', 'jacket')
CORE = ('top', 'bottom', 'shoes')
IMPLICIT = ('days', 'complete', 'availability', 'wear_limit', 'formality', 'warmth', 'no_repeat_default')


class Plan:
    """Lookup helpers over a list of outfits (garments that do not exist are skipped and reported as invented)."""

    def __init__(self, outfits: list[dict], wardrobe: list[dict]):
        self.index = {x['id']: x for x in wardrobe}
        self.outfits = outfits
        self.by_day: dict[str, list[dict]] = {}
        self.invented: set[str] = set()
        self.count: Counter = Counter()
        for o in outfits:
            pieces = []
            for c in PIECES:
                gid = o.get(c)
                if gid is None: continue
                x = self.index.get(gid)
                if x is None or x['category'] != c: self.invented.add(str(gid)); continue
                pieces.append(x); self.count[gid] += 1
            self.by_day.setdefault(o.get('day'), pieces)

    def pieces(self, day: str) -> list[dict]:
        return self.by_day.get(day, [])

    def worn_days(self, gid: str) -> set[str]:
        return {d for d, ps in self.by_day.items() if any(x['id'] == gid for x in ps)}


def _warmth(pieces):
    return max([x['warmth'] for x in pieces if x['category'] in ('top', 'jacket')] + [0])


STATED: dict[str, Callable[[dict, Plan, dict], bool]] = {
    'dress_code': lambda c, p, it: bool(p.pieces(c['day'])) and all(x['formality'] == c['value'] for x in p.pieces(c['day'])),
    'dress_code_all': lambda c, p, it: all(p.pieces(d['day']) and all(x['formality'] == c['value'] for x in p.pieces(d['day'])) for d in it['gold_request']['days']),
    'warmth': lambda c, p, it: _warmth(p.pieces(c['day'])) >= c['value'],
    'rain': lambda c, p, it: any(x['category'] == 'jacket' and x.get('waterproof') for x in p.pieces(c['day'])),
    'exclude_item': lambda c, p, it: p.count[c['item']] == 0,
    'exclude_items': lambda c, p, it: all(p.count[i] == 0 for i in c['items']),
    'forbid_colour': lambda c, p, it: not any(x['color'].lower() == c['colour'] for ps in p.by_day.values() for x in ps),
    'require_item': lambda c, p, it: (c['day'] in p.worn_days(c['item'])) if c['day'] else p.count[c['item']] > 0,
    'once_only': lambda c, p, it: p.count[c['item']] <= 1,
    'least_worn': lambda c, p, it: all(p.count[i] > 0 for i in it['least_worn_resolved']),
    'no_same_bottom': lambda c, p, it: _no_consecutive_bottom(p),
}


def _no_consecutive_bottom(p: Plan) -> bool:
    bottoms = [o.get('bottom') for o in p.outfits]
    return not any(a is not None and a == b for a, b in zip(bottoms, bottoms[1:]))


def check(item: dict[str, Any], wardrobe: list[dict], outfits: list[dict]) -> tuple[dict[str, tuple[int, int]], list[str], Counter]:
    """Per-check (satisfied, total) counts, invented garment IDs and wear counts of a plan, against the gold annotation."""
    gold = item['gold_request']; p = Plan(outfits, wardrobe)
    checks: dict[str, list[int]] = {k: [0, 0] for k in IMPLICIT}
    def tick(k, ok):
        v = checks.setdefault(k, [0, 0]); v[0] += bool(ok); v[1] += 1
    tick('days', [o.get('day') for o in outfits] == [d['day'] for d in gold['days']])
    for i, d in enumerate(gold['days']):
        o = outfits[i] if i < len(outfits) else {}
        pieces = p.pieces(d['day']) if o.get('day') == d['day'] else []
        tick('complete', all(o.get(c) in p.index and p.index[o.get(c)]['category'] == c for c in CORE))
        for x in pieces:
            tick('availability', x['available'])
            tick('formality', x['formality'] == d['formality'])
        tick('warmth', _warmth(pieces) >= d['min_warmth'])
    if gold['avoid_same_bottom_consecutive_days'] and len(gold['days']) > 1:
        tick('no_repeat_default', _no_consecutive_bottom(p))
    for gid, n in p.count.items():
        rw = p.index[gid].get('remaining_wears')
        if rw is not None: tick('wear_limit', n <= rw)
    for c in item.get('gold_constraints', []):
        tick('stated:' + c['type'], STATED[c['type']](c, p, item))
    return {k: tuple(v) for k, v in checks.items()}, sorted(p.invented), p.count


def strictly_valid(checks: dict[str, tuple[int, int]], invented: list[str]) -> bool:
    return not invented and all(ok == tot for ok, tot in checks.values())
