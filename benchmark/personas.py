"""Preference adaptation with scripted personas (proposal, threats to validity: "preference feedback is simulated by
scripted personas, so the adaptation claim is limited to controlled settings").

Each persona has a hidden taste and reviews every planned outfit: it rejects an outfit its taste forbids, with a
natural-language reason ("Too bright for me."), and accepts the others. The feedback goes through the same code
as the app (preferences.Preferences.add_feedback: keyword rules, optional LLM extractor), and the learned soft
penalties enter the next CP-SAT plans.

Protocol: for every persona and wardrobe, `rounds` successive 3-day requests (the feasible 3-day requests of that
wardrobe, in order, cycled). Two conditions on exactly the same requests:
    learning   feedback updates the preferences used by the next plan
    control    feedback is recorded but preferences stay empty (no adaptation)
Metrics per round: share of outfits rejected; hard-constraint validity of every plan (preferences are soft and
must never break a hard constraint).

    python -m benchmark.personas [--rounds 8] [--llm-extractor]
writes benchmark/results/personas/rounds.csv and personas.md
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark.run import load
from benchmark.metrics import wilson
from compatibility import NEUTRALS, rule_score
from cpsat_planner import plan_cpsat
from preferences import Preferences, extract_llm
from validator import validate_plan

OUT = Path(__file__).parent / 'results' / 'personas'
PIECES = ('top', 'bottom', 'shoes', 'jacket')


@dataclass
class Persona:
    name: str
    describe: str
    judge: Callable[[list[dict], list[dict]], str | None]   # (outfit garments, wardrobe) -> refusal reason or None


def _colourful(items): return [x for x in items if x['color'].lower() not in NEUTRALS]


def no_bright(items, wardrobe):
    return 'Too bright for me, I prefer neutral colours.' if len(_colourful(items)) >= 2 else None


def make_item_hater(wardrobe):
    # the two most "attractive" garments for the solver: rarely worn, neutral, available core pieces
    pool = sorted([x for x in wardrobe if x['available'] and x['category'] in ('top', 'bottom')], key=lambda x: (x.get('wear_count', 0), x['id']))[:2]
    hated = {x['id'] for x in pool}
    def judge(items, w):
        bad = [x for x in items if x['id'] in hated]
        return f"I don't like the {bad[0]['name'].lower()}." if bad else None
    return judge


def make_colour_hater(wardrobe):
    counts = {}
    for x in wardrobe:
        if x['available'] and x['color'] not in ('white', 'black'): counts[x['color']] = counts.get(x['color'], 0) + 1
    colour = max(sorted(counts), key=lambda c: counts[c])
    def judge(items, w):
        return f"I don't like {colour} clothes." if any(x['color'] == colour for x in items) else None
    return judge, colour


def make_pair_hater(wardrobe):
    def judge(items, w):
        cols = {x['color'] for x in items}
        return 'Navy and black together do not match.' if {'navy', 'black'} <= cols else None
    return judge


def personas_for(wardrobe) -> list[Persona]:
    ch, colour = make_colour_hater(wardrobe)
    return [Persona('no_bright', 'rejects outfits with two or more colourful garments', no_bright),
            Persona('item_hater', 'rejects two specific garments', make_item_hater(wardrobe)),
            Persona('colour_hater', f'rejects any {colour} garment', ch),
            Persona('pair_hater', 'rejects navy worn with black', make_pair_hater(wardrobe))]


def simulate(persona: Persona, wardrobe, requests, rounds: int, learning: bool, llm_extractor=None, time_limit=3.0):
    prefs = Preferences(); rows = []
    for k in range(rounds):
        item = requests[k % len(requests)]
        plan = plan_cpsat(wardrobe, item['gold_request'], compat=rule_score, prefs=prefs if (learning and prefs) else None, time_limit=time_limit)
        valid = plan['status'] == 'success' and validate_plan(wardrobe, item['gold_request'], plan)['valid']
        index = {x['id']: x for x in wardrobe}; rejected = 0
        for o in plan['outfits']:
            items = [index[o[c]] for c in PIECES if o.get(c)]
            reason = persona.judge(items, wardrobe)
            rejected += reason is not None
            target = prefs if learning else Preferences()
            target.add_feedback(o, 'reject' if reason else 'accept', reason or '', wardrobe, llm_extractor=llm_extractor)
        rows.append(dict(persona=persona.name, condition='learning' if learning else 'control', round=k + 1, request_id=item['id'],
                         outfits=len(plan['outfits']), rejected=rejected, valid=valid))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--rounds', type=int, default=8)
    ap.add_argument('--llm-extractor', action='store_true', help='let the LLM read feedback the keyword rules do not understand')
    a = ap.parse_args(argv)
    wardrobes, requests = load()
    rows = []
    for wid, w in wardrobes.items():
        reqs = [r for r in requests if r['wardrobe_id'] == wid and r['horizon'] == 3 and r['expected_status'] == 'success']
        for p in personas_for(w):
            for learning in (False, True):
                rs = simulate(p, w, reqs, a.rounds, learning, extract_llm if a.llm_extractor else None)
                for r in rs: r['wardrobe_id'] = wid
                rows += rs
                print(wid, p.name, 'learning' if learning else 'control', [r['rejected'] for r in rs], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'rounds.csv').open('w', newline='', encoding='utf8') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
    md = ['# Preference adaptation with scripted personas', '',
          f'{len(wardrobes)} wardrobes x 4 personas x {a.rounds} rounds of 3-day plans, same requests in both conditions. '
          'Rate = rejected outfits / planned outfits (Wilson 95% CI). Feedback extraction: ' + ('rules + LLM' if a.llm_extractor else 'keyword rules only') + '.', '',
          '| Persona | Condition | Rounds 1-2 | Last 2 rounds | All rounds | Plans valid |', '|---|---|---|---|---|---|']
    def rate(sel):
        k = sum(r['rejected'] for r in sel); n = sum(r['outfits'] for r in sel); lo, hi = wilson(k, n)
        return f'{k / n:.1%} [{lo:.0%}, {hi:.0%}]' if n else '—'
    for p in ('no_bright', 'item_hater', 'colour_hater', 'pair_hater', 'ALL'):
        for c in ('control', 'learning'):
            sel = [r for r in rows if (p == 'ALL' or r['persona'] == p) and r['condition'] == c]
            md.append(f"| {p} | {c} | {rate([r for r in sel if r['round'] <= 2])} | {rate([r for r in sel if r['round'] > a.rounds - 2])} | {rate(sel)} | "
                      f"{sum(r['valid'] for r in sel)}/{len(sel)} |")
    (OUT / 'personas.md').write_text('\n'.join(md) + '\n', encoding='utf8')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
