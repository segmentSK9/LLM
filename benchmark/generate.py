"""WARDROBE-PLAN benchmark generator, version 2 (fully reproducible: fixed seed, no LLM).

Produces in benchmark/data/:
  wardrobes.json   5 synthetic wardrobes of 30, 35, 40, 45 and 50 garments
                   (category, colour, formality, season, warmth, waterproof, style, wear history, laundry state)
  requests.json    150 natural-language requests with gold-standard constraints
  requests.csv     the same requests, flat (for spreadsheets)
Design (as in the proposal, levels modelled on TravelPlanner)
  level L1: 1 day,  1-2 stated hard constraints   (50 requests)
  level L2: 3 days, 3-4 stated hard constraints   (50 requests)
  level L3: 7 days, 5-7 stated hard constraints   (50 requests)
  constraint types: dress code (formal event / office every day), stated temperature, rain, excluded garment,
  forbidden colour, required garment (on a day or anywhere), garment not to repeat, k least-worn garments,
  no same trousers on consecutive days. ~20% French requests. 12 requests are infeasible by construction
  (three mechanisms: every shoe of a dress code excluded, rain with every waterproof jacket excluded,
  a garment required on a day of the other dress code).
Gold annotations
  gold_constraints  the stated constraints as typed records (type + arguments + sentence): each type has a
                    checker program in benchmark/checks.py, so every plan is verified automatically
  gold_compiled     what a perfect compiler outputs (min_warmth null when the text states no temperature)
  gold_request      gold_compiled after filling null warmth from the request's SYNTHETIC forecast
  expected_status   success / infeasible, from the CP-SAT feasibility check on gold_request
Run: python -m benchmark.generate
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from schema import WEEKDAYS, check_item, check_request, least_worn_ids
from weather import warmth_level, apply_forecast
from cpsat_planner import is_feasible

SEED = config.benchmark().get('seed', 20261204)
OUT = Path(__file__).parent / 'data'
BASE_DATE = dt.date(2026, 11, 30)  # a Monday
SIZES = [30, 35, 40, 45, 50]
SHARE = {'top': 0.34, 'bottom': 0.24, 'shoes': 0.2, 'jacket': 0.22}
LEVELS = {1: ('L1', (1, 2)), 3: ('L2', (3, 4)), 7: ('L3', (5, 7))}
N_PER_HORIZON = 50
INFEASIBLE_SLOTS = {1: {7, 31}, 3: {5, 17, 29, 41, 47}, 7: {5, 17, 29, 41, 47}}  # 12 infeasible requests

TEMPLATES = {  # (name, warmth, style, season, waterproof)
    ('top', 'casual'): [('t-shirt', 1, 'sporty', 'summer', False), ('striped tee', 1, 'classic', 'summer', False), ('polo shirt', 1, 'classic', 'summer', False),
                        ('linen shirt', 1, 'minimal', 'summer', False), ('hoodie', 2, 'sporty', 'mid', False), ('flannel shirt', 2, 'classic', 'mid', False),
                        ('sweatshirt', 2, 'sporty', 'mid', False), ('knit sweater', 3, 'classic', 'winter', False), ('cable knit', 3, 'classic', 'winter', False)],
    ('top', 'formal'): [('dress shirt', 1, 'classic', 'all', False), ('oxford shirt', 1, 'classic', 'all', False), ('silk blouse', 1, 'minimal', 'summer', False),
                        ('fine-knit sweater', 2, 'classic', 'mid', False), ('merino sweater', 2, 'minimal', 'mid', False), ('turtleneck', 3, 'minimal', 'winter', False),
                        ('cashmere sweater', 3, 'classic', 'winter', False)],
    ('bottom', 'casual'): [('jeans', 1, 'classic', 'all', False), ('chinos', 1, 'classic', 'all', False), ('cargo trousers', 1, 'sporty', 'all', False),
                           ('joggers', 1, 'sporty', 'all', False), ('corduroy trousers', 1, 'classic', 'winter', False), ('denim skirt', 1, 'minimal', 'summer', False)],
    ('bottom', 'formal'): [('suit trousers', 1, 'classic', 'all', False), ('wool trousers', 1, 'classic', 'winter', False), ('pleated trousers', 1, 'minimal', 'all', False),
                           ('pencil skirt', 1, 'minimal', 'all', False), ('flannel trousers', 1, 'classic', 'winter', False)],
    ('shoes', 'casual'): [('sneakers', 1, 'sporty', 'all', False), ('canvas trainers', 1, 'minimal', 'summer', False), ('running shoes', 1, 'sporty', 'all', False),
                          ('desert boots', 1, 'classic', 'mid', False)],
    ('shoes', 'formal'): [('oxford shoes', 1, 'classic', 'all', False), ('loafers', 1, 'classic', 'all', False), ('derby shoes', 1, 'classic', 'all', False),
                          ('chelsea boots', 1, 'minimal', 'winter', False)],
    ('jacket', 'casual'): [('denim jacket', 2, 'classic', 'mid', False), ('bomber jacket', 2, 'sporty', 'mid', False), ('fleece', 2, 'sporty', 'mid', False),
                           ('rain jacket', 2, 'sporty', 'mid', True), ('puffer jacket', 3, 'sporty', 'winter', True), ('parka', 3, 'classic', 'winter', True)],
    ('jacket', 'formal'): [('blazer', 2, 'classic', 'all', False), ('trench coat', 2, 'classic', 'mid', True), ('suit jacket', 2, 'minimal', 'all', False),
                           ('wool coat', 3, 'classic', 'winter', False), ('overcoat', 3, 'minimal', 'winter', False), ('mackintosh', 2, 'classic', 'mid', True)],
}
PALETTE = {'top': ['white', 'black', 'grey', 'navy', 'cream', 'blue', 'red', 'green', 'pink', 'yellow', 'burgundy', 'olive'],
           'bottom': ['black', 'navy', 'grey', 'beige', 'blue', 'khaki', 'olive', 'brown', 'charcoal'],
           'shoes': ['white', 'black', 'brown', 'grey', 'navy', 'burgundy'],
           'jacket': ['black', 'navy', 'camel', 'grey', 'olive', 'khaki', 'beige', 'burgundy', 'green']}
FR_COLOUR = {'white': 'blanc', 'black': 'noir', 'grey': 'gris', 'navy': 'bleu marine', 'cream': 'crème', 'blue': 'bleu', 'red': 'rouge', 'green': 'vert',
             'pink': 'rose', 'yellow': 'jaune', 'burgundy': 'bordeaux', 'olive': 'olive', 'beige': 'beige', 'khaki': 'kaki', 'brown': 'marron',
             'charcoal': 'anthracite', 'camel': 'camel'}
FR_DAY = dict(zip(WEEKDAYS, ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']))
NUM_EN = {1: 'one', 2: 'two', 3: 'three', 7: 'seven'}
NUM_FR = {1: 'une', 2: 'deux', 3: 'trois', 7: 'sept'}
EVENTS_EN = ['a job interview', 'a client meeting', 'a wedding', 'an important presentation', 'a formal ceremony', 'a conference']
EVENTS_FR = ["un entretien d'embauche", 'une réunion client', 'un mariage', 'une présentation importante', 'une cérémonie', 'une conférence']
MECHANISM_SIZE = {'shoes': 1, 'rain': 2, 'dress_code': 1}  # stated constraints each infeasibility mechanism adds
TYPES = ('formal_event', 'all_formal', 'temperature', 'rain', 'exclude_item', 'forbid_colour', 'require_item', 'once_only', 'least_worn', 'no_same_bottom')


# ------------------------------------------------------------------ wardrobes

def build_wardrobe(rng: random.Random, wid: str, size: int) -> list[dict]:
    counts = {c: max(4, round(size * s)) for c, s in SHARE.items()}
    counts['top'] += size - sum(counts.values())
    items = []
    for cat, n in counts.items():
        chosen = set()
        for f in ('casual', 'formal'):  # at least 2 garments of each dress code per category
            while sum(1 for k in chosen if k[0] == f) < 2:
                chosen.add((f, rng.choice(TEMPLATES[cat, f])[0], rng.choice(PALETTE[cat])))
        while len(chosen) < n:
            f = rng.choice(('casual', 'formal')); chosen.add((f, rng.choice(TEMPLATES[cat, f])[0], rng.choice(PALETTE[cat])))
        for k, (f, name, colour) in enumerate(sorted(chosen)):
            warmth, style, season, waterproof = next(t[1:] for t in TEMPLATES[cat, f] if t[0] == name)
            x = dict(id=f'{wid}_{cat}_{k + 1:02}', name=f'{colour.capitalize()} {name}', category=cat, color=colour, formality=f, warmth=warmth,
                     available=rng.random() > 0.05, style=style, season=season, waterproof=waterproof, wear_count=rng.randint(0, 12))
            if rng.random() < 0.2: x['remaining_wears'] = rng.randint(1, 3)
            items.append(check_item(x))
    for f in ('casual', 'formal'):
        # cold days and rainy days must be possible in each dress code
        if not any(x['formality'] == f and x['category'] in ('top', 'jacket') and x['warmth'] == 3 and x['available'] for x in items):
            x = next(x for x in items if x['formality'] == f and x['category'] == 'jacket'); x.update(warmth=3, available=True)
        if not any(x['formality'] == f and x['category'] == 'jacket' and x['waterproof'] and x['available'] for x in items):
            x = next(x for x in items if x['formality'] == f and x['category'] == 'jacket' and x['warmth'] < 3) if any(
                x['formality'] == f and x['category'] == 'jacket' and x['warmth'] < 3 for x in items) else next(x for x in items if x['formality'] == f and x['category'] == 'jacket')
            x.update(waterproof=True, available=True, season='mid' if x['warmth'] < 3 else 'winter')
    return items


def synthetic_forecast(rng: random.Random, today: dt.date) -> list[dict]:
    mode = rng.choice([(-2, 9), (8, 17), (15, 26)])
    t = rng.uniform(*mode); out = []
    for i in range(7):
        t = max(-5, min(30, t + rng.uniform(-3, 3)))
        out.append(dict(date=(today + dt.timedelta(days=i)).isoformat(), feels_like=round(t, 1), min_warmth=warmth_level(t), synthetic=True))
    return out


# ------------------------------------------------------------------ phrases

def horizon_phrase(rng, today, h, fr):
    """(first weekday, text)."""
    kind = rng.choice(['relative', 'named'] if h < 7 else ['relative', 'named', 'week'])
    if kind == 'relative':
        start = rng.choice([0, 1]); first = WEEKDAYS[(today.weekday() + start) % 7]
        when_fr = "aujourd'hui" if start == 0 else 'demain'
        if fr: return first, (f"Prévois mes tenues pour les {NUM_FR[h]} prochains jours." if start == 0 and h > 1 else f"Prévois une tenue pour {when_fr}." if h == 1 else f"Prévois {NUM_FR[h]} tenues à partir de demain.")
        return first, (f"Plan my outfits for the next {NUM_EN[h]} days." if start == 0 and h > 1 else f"Plan an outfit for {'today' if start == 0 else 'tomorrow'}." if h == 1 else f"Plan {NUM_EN[h]} outfits starting tomorrow.")
    if kind == 'week':
        first = WEEKDAYS[today.weekday()]
        return first, ("Prévois mes tenues pour toute la semaine, à partir d'aujourd'hui." if fr else "Plan my outfits for the whole week, starting today.")
    first = WEEKDAYS[(today.weekday() + rng.randint(0, 6)) % 7]; last = WEEKDAYS[(WEEKDAYS.index(first) + h - 1) % 7]
    if h == 1: return first, (f"Prévois une tenue pour {FR_DAY[first]}." if fr else f"Plan an outfit for {first}.")
    return first, (f"Prévois mes tenues de {FR_DAY[first]} à {FR_DAY[last]}." if fr else f"Plan my outfits from {first} to {last}.")


def temperature_phrase(rng, day, level, fr):
    d = FR_DAY[day] if fr else day
    if rng.random() < 0.5:
        word = {3: ('cold', 'froid'), 2: ('cool', 'frais'), 1: ('warm', 'chaud')}[level][fr]
        return f"Il fera {word} {d}." if fr else f"It will be {word} on {d}."
    t = {3: rng.randint(0, 8), 2: rng.randint(11, 16), 1: rng.randint(20, 27)}[level]
    return f"Il fera environ {t} degré{'s' if t > 1 else ''} {d}." if fr else f"It will be about {t} degree{'s' if t != 1 else ''} on {d}."


def _name(x):
    return x['name'].lower()


# ------------------------------------------------------------------ requests

class Draft:
    """A request under construction: gold request fields + stated constraints + sentences."""

    def __init__(self, names):
        self.days = [dict(day=n, formality='casual', min_warmth=None, rain=False) for n in names]
        self.forbidden: list[str] = []; self.colours: list[str] = []; self.required: list[dict] = []
        self.once: list[str] = []; self.least = 0; self.constraints: list[dict] = []; self.sentences: list[str] = []

    def gold(self):
        return dict(days=self.days, avoid_same_bottom_consecutive_days=True, forbidden_item_ids=list(self.forbidden), forbidden_colours=list(self.colours),
                    required_items=list(self.required), once_only_item_ids=list(self.once), include_least_worn=self.least)

    def add(self, sentence, **constraint):
        self.sentences.append(sentence); constraint['text'] = sentence; self.constraints.append(constraint)


def _pick_types(rng, h, n):
    pool = ['formal_event', 'temperature', 'rain', 'exclude_item', 'forbid_colour', 'require_item', 'least_worn']
    if h > 1: pool += ['once_only', 'no_same_bottom']
    if h > 1: pool += ['formal_event', 'temperature']  # day-level constraints can occur several times on long horizons
    out = []
    while len(out) < n:
        t = rng.choice(pool + (['all_formal'] if 'all_formal' not in out and 'formal_event' not in out and h > 1 else []))
        if t in ('forbid_colour', 'least_worn', 'no_same_bottom', 'all_formal', 'rain') and t in out: continue
        if t == 'all_formal' and 'formal_event' in out: continue
        if t == 'formal_event' and 'all_formal' in out: continue
        out.append(t)
    order = {t: i for i, t in enumerate(TYPES)}
    return sorted(out, key=lambda t: order[t])  # day-level constraints first, garment-level ones after


def _usable(x, d: Draft):
    return x['available'] and x['id'] not in d.forbidden and x['color'] not in d.colours and x.get('remaining_wears') != 0


def _apply(rng, t, d: Draft, wardrobe, fr, h):
    names = [x['day'] for x in d.days]
    free_days = lambda key, value: [i for i, x in enumerate(d.days) if x[key] == value]
    if t == 'all_formal':
        for x in d.days: x['formality'] = 'formal'
        d.add("Je suis au bureau tous les jours, donc des tenues formelles." if fr else "I am at the office every day, so formal outfits please.", type='dress_code_all', value='formal')
    elif t == 'formal_event':
        cand = free_days('formality', 'casual')
        if not cand: return False
        i = rng.choice(cand); d.days[i]['formality'] = 'formal'; ev = rng.choice(EVENTS_FR if fr else EVENTS_EN)
        d.add(f"J'ai {ev} {FR_DAY[names[i]]}." if fr else f"I have {ev} on {names[i]}.", type='dress_code', day=names[i], value='formal')
    elif t == 'temperature':
        cand = [i for i, x in enumerate(d.days) if x['min_warmth'] is None]
        if not cand: return False
        i = rng.choice(cand); level = rng.choice([1, 2, 3]); d.days[i]['min_warmth'] = level
        d.add(temperature_phrase(rng, names[i], level, fr), type='warmth', day=names[i], value=level)
    elif t == 'rain':
        i = rng.choice(free_days('rain', False)); d.days[i]['rain'] = True
        d.add(f"Il va pleuvoir {FR_DAY[names[i]]}." if fr else f"It will rain on {names[i]}.", type='rain', day=names[i])
    elif t == 'exclude_item':
        pool = [x for x in wardrobe if _usable(x, d)]
        x = rng.choice(pool); d.forbidden.append(x['id'])
        d.add(f"N'utilise pas mon {_name(x)}." if fr else f"Don't use my {_name(x)}.", type='exclude_item', item=x['id'])
    elif t == 'forbid_colour':
        present = sorted({x['color'] for x in wardrobe if _usable(x, d)} - {'white', 'black', 'navy', 'grey'})  # keep basics: avoid trivial infeasibility
        c = rng.choice(present); d.colours.append(c)
        d.add(f"Rien en {FR_COLOUR[c]}, s'il te plaît." if fr else f"Nothing {c}, please.", type='forbid_colour', colour=c)
    elif t == 'require_item':
        day_i = rng.choice([None] + list(range(h))) if h > 1 else 0
        codes = {x['formality'] for x in d.days} if day_i is None else {d.days[day_i]['formality']}
        taken = {q['item_id'] for q in d.required}
        pool = [x for x in wardrobe if _usable(x, d) and x['formality'] in codes and x['id'] not in taken]
        if not pool: return False
        x = rng.choice(pool); day = names[day_i] if day_i is not None else None
        d.required.append(dict(item_id=x['id'], day=day))
        if day: s = f"Je veux porter mon {_name(x)} {FR_DAY[day]}." if fr else f"I want to wear my {_name(x)} on {day}."
        else: s = f"Je veux porter mon {_name(x)} au moins une fois." if fr else f"Make sure I wear my {_name(x)} at some point."
        d.add(s, type='require_item', item=x['id'], day=day)
    elif t == 'once_only':
        pool = [x for x in wardrobe if _usable(x, d) and x['formality'] in {y['formality'] for y in d.days} and x['id'] not in d.once]
        x = rng.choice(pool); d.once.append(x['id'])
        d.add(f"Ne répète pas mon {_name(x)}." if fr else f"Don't repeat my {_name(x)}.", type='once_only', item=x['id'])
    elif t == 'least_worn':
        k = rng.choice([2, 3]) if h > 1 else rng.choice([1, 2])
        d.least = k
        d.add(f"Inclus mes {NUM_FR.get(k, k) if k > 1 else 'un'} hauts, bas ou chaussures les moins portés." if fr and k > 1 else
              "Inclus mon haut, bas ou paire de chaussures le moins porté." if fr else
              f"Include my {NUM_EN[k]} least-worn tops, bottoms or shoes." if k > 1 else "Include my least-worn top, bottom or pair of shoes.",
              type='least_worn', k=k)
    elif t == 'no_same_bottom':
        d.add("Pas le même pantalon deux jours de suite." if fr else "No same trousers on consecutive days.", type='no_same_bottom')
    return True


def _make_infeasible(rng, mechanism, d: Draft, wardrobe, fr):
    names = [x['day'] for x in d.days]
    if mechanism == 'shoes':
        f = d.days[0]['formality']
        shoes = [x for x in wardrobe if x['category'] == 'shoes' and x['formality'] == f and x['id'] not in d.forbidden]
        d.forbidden += [x['id'] for x in shoes]
        listed = (' et ' if fr else ' or ').join(_name(x) for x in shoes)
        d.add(f"N'utilise pas non plus {listed}." if fr else f"Also don't use my {listed}.", type='exclude_items', items=[x['id'] for x in shoes])
    elif mechanism == 'rain':
        i = len(d.days) - 1; d.days[i]['rain'] = True
        d.add(f"Il va pleuvoir {FR_DAY[names[i]]}." if fr else f"It will rain on {names[i]}.", type='rain', day=names[i])
        f = d.days[i]['formality']
        coats = [x for x in wardrobe if x['category'] == 'jacket' and x['waterproof'] and x['formality'] == f and x['id'] not in d.forbidden]
        d.forbidden += [x['id'] for x in coats]
        listed = (' et ' if fr else ' or ').join(_name(x) for x in coats)
        d.add(f"Mais je ne veux pas mettre {listed}." if fr else f"But I don't want to wear my {listed}.", type='exclude_items', items=[x['id'] for x in coats])
    elif mechanism == 'dress_code':
        i = 0; other = 'formal' if d.days[i]['formality'] == 'casual' else 'casual'
        pool = [x for x in wardrobe if _usable(x, d) and x['formality'] == other and x['category'] in ('top', 'bottom', 'shoes')]
        x = rng.choice(pool); d.required.append(dict(item_id=x['id'], day=names[i]))
        d.add(f"Je veux porter mon {_name(x)} {FR_DAY[names[i]]}." if fr else f"I want to wear my {_name(x)} on {names[i]}.", type='require_item', item=x['id'], day=names[i])


def make_request(rng, rid, wardrobe, wid, h, infeasible_mechanism, fr):
    level, (lo, hi) = LEVELS[h]
    for _attempt in range(200):
        today = BASE_DATE + dt.timedelta(days=rng.randint(0, 6))
        fc = synthetic_forecast(rng, today)
        first, head = horizon_phrase(rng, today, h, fr)
        names = [WEEKDAYS[(WEEKDAYS.index(first) + i) % 7] for i in range(h)]
        d = Draft(names)
        n = rng.randint(lo, hi) - MECHANISM_SIZE.get(infeasible_mechanism, 0)
        ok = all(_apply(rng, t, d, wardrobe, fr, h) for t in _pick_types(rng, h, max(n, 0)))
        if not ok: continue
        if infeasible_mechanism: _make_infeasible(rng, infeasible_mechanism, d, wardrobe, fr)
        gold = d.gold()
        resolved, _ = apply_forecast(gold, fc, today)
        resolved = check_request(resolved, wardrobe)
        feasible = is_feasible(wardrobe, resolved)
        if feasible == (infeasible_mechanism is None):
            break
    else:
        raise RuntimeError(f'{rid}: could not draw a request with the intended status')
    body = d.sentences[:]
    rng.shuffle(body)
    lw = least_worn_ids(wardrobe, resolved)
    return dict(id=rid, wardrobe_id=wid, language='fr' if fr else 'en', horizon=h, complexity=level, n_constraints=len(d.constraints),
                today=today.isoformat(), forecast=fc, text=' '.join([head] + body), text_paraphrase=paraphrase(rid, today, first, h, fr, d.constraints, wardrobe),
                features=sorted({c['type'] for c in d.constraints}), gold_constraints=d.constraints, least_worn_resolved=lw,
                infeasibility=infeasible_mechanism, gold_compiled=gold, gold_request=resolved,
                expected_status='success' if feasible else 'infeasible')


# ------------------------------------------------------------------ held-out paraphrases
# Written AFTER the rule-based compiler (rule_compiler.py, system S3) was frozen, and never used to tune it or the
# LLM prompts: `text_paraphrase` states exactly the same gold constraints as `text`, in different words.

def _n(x):
    return x['name'].lower()


def para_head(rng, today, first, h, fr):
    start = (WEEKDAYS.index(first) - today.weekday()) % 7
    last = WEEKDAYS[(WEEKDAYS.index(first) + h - 1) % 7]
    if h == 1:
        when = {0: ('today', "aujourd'hui"), 1: ('tomorrow', 'demain')}.get(start, (f'on {first}', FR_DAY[first]))
        opts = ([f"Qu'est-ce que je mets {when[1]} ?", f"Il me faut un look pour {when[1]}."] if fr else
                [f"What should I wear {when[0]}?", f"I need a look for {when[0].replace('on ', '')}."])
    elif start in (0, 1):
        opts = ([f"J'ai besoin de {NUM_FR[h]} looks, en commençant {'aujourd’hui' if start == 0 else 'demain'}.", f"Habille-moi pour les {NUM_FR[h]} jours qui viennent{', dès demain' if start == 1 else ''}."] if fr else
                [f"I need {NUM_EN[h]} looks, beginning {'today' if start == 0 else 'tomorrow'}.", f"Sort out what I wear over the coming {NUM_EN[h]} days{', from tomorrow on' if start == 1 else ', today included'}."])
    else:
        opts = ([f"Il me faut des tenues du {FR_DAY[first]} au {FR_DAY[last]}.", f"Entre {FR_DAY[first]} et {FR_DAY[last]}, que dois-je porter ?"] if fr else
                [f"I need outfits for {first} through {last}.", f"Between {first} and {last}, what should I wear?"])
    return rng.choice(opts)


def para_sentence(rng, c, fr):
    t = c['type']; D = (lambda d: FR_DAY[d]) if fr else (lambda d: d)
    if t == 'dress_code':
        ev = rng.choice(EVENTS_FR if fr else EVENTS_EN)
        opts = ([f"{D(c['day']).capitalize()}, j'ai {ev} : il faut être habillé.", f"Attention, {ev} {D(c['day'])}."] if fr else
                [f"{c['day']} is {ev}, so I need to look sharp.", f"Heads up: {ev} on {c['day']}."])
    elif t == 'dress_code_all':
        opts = ["Semaine de travail au bureau : tenue habillée du début à la fin."] if fr else ["It's a full work week at the office, so keep everything formal."]
    elif t == 'warmth':
        v = c['value']; tmp = {3: rng.randint(-2, 7), 2: rng.randint(11, 16), 1: rng.randint(20, 28)}[v]
        word = {3: ('freezing', 'glacial'), 2: ('a bit chilly', 'frisquet'), 1: ('hot', 'très chaud')}[v]
        opts = ([f"{D(c['day']).capitalize()}, il va faire {word[1]}.", f"On annonce {tmp}°C pour {D(c['day'])}."] if fr else
                [f"{c['day']} is supposed to be {word[0]}.", f"The forecast says {tmp}°C for {c['day']}."])
    elif t == 'rain':
        opts = ([f"Des averses sont prévues {D(c['day'])}.", f"{D(c['day']).capitalize()}, temps pluvieux."] if fr else
                [f"Showers are expected on {c['day']}.", f"{c['day']} looks rainy."])
    elif t == 'exclude_item':
        opts = ([f"Laisse mon {c['_name']} de côté.", f"Pas question de mettre mon {c['_name']}."] if fr else
                [f"Leave my {c['_name']} out of it.", f"My {c['_name']} is off limits."])
    elif t == 'exclude_items':
        listed = (' ni ' if fr else ', ').join(c['_names'])
        opts = [f"Et je ne mettrai ni {listed}."] if fr else [f"And none of these either: {listed}."]
    elif t == 'forbid_colour':
        col = FR_COLOUR[c['colour']] if fr else c['colour']
        opts = ([f"J'évite le {col} en ce moment.", f"Aucun vêtement {col}."] if fr else
                [f"I'm avoiding {col} at the moment.", f"Keep {col} out of every outfit."])
    elif t == 'require_item' and c['day']:
        opts = ([f"{D(c['day']).capitalize()}, je mets mon {c['_name']}.", f"Intègre mon {c['_name']} à la tenue de {D(c['day'])}."] if fr else
                [f"{c['day']} is the day for my {c['_name']}.", f"Please work my {c['_name']} into the {c['day']} look."])
    elif t == 'require_item':
        opts = ([f"Mon {c['_name']} doit apparaître au moins une fois.", f"Case mon {c['_name']} quelque part dans le planning."] if fr else
                [f"My {c['_name']} should show up somewhere in the plan.", f"Find a slot for my {c['_name']}."])
    elif t == 'once_only':
        opts = ([f"Mon {c['_name']}, une seule fois maximum.", f"Pas deux fois mon {c['_name']}."] if fr else
                [f"Only one outing for my {c['_name']}.", f"My {c['_name']} shouldn't appear twice."])
    elif t == 'least_worn':
        k = c['k']
        opts = ([f"Ressors les {NUM_FR[k]} hauts, bas ou chaussures que je porte le moins." if k > 1 else "Ressors le haut, bas ou la paire de chaussures que je porte le moins."] if fr else
                [f"Give my {NUM_EN[k]} most neglected tops, bottoms or shoes some love." if k > 1 else "Bring back the top, bottom or pair of shoes I wear least."])
    elif t == 'no_same_bottom':
        opts = ["Change de pantalon chaque jour."] if fr else ["Switch trousers every day."]
    else:
        raise ValueError(t)
    return rng.choice(opts)


def paraphrase(rid, today, first, h, fr, constraints, wardrobe):
    rng = random.Random(f'{SEED}-{rid}-para')
    names = {x['id']: _n(x) for x in wardrobe}
    out = []
    for c in constraints:
        c = dict(c, _name=names.get(c.get('item'), ''), _names=[names[i] for i in c.get('items', [])])
        out.append(para_sentence(rng, c, fr))
    rng.shuffle(out)
    return ' '.join([para_head(rng, today, first, h, fr)] + out)


def generate(seed: int = SEED):
    rng = random.Random(seed)
    wardrobes = {f'W{k + 1}': build_wardrobe(rng, f'w{k + 1}', n) for k, n in enumerate(SIZES)}
    wids = list(wardrobes); requests = []; k = 0
    mechanisms = ['shoes', 'rain', 'dress_code']
    m = 0
    for h in (1, 3, 7):
        for j in range(N_PER_HORIZON):
            wid = wids[k % len(wids)]
            mech = None
            if j in INFEASIBLE_SLOTS[h]:
                mech = mechanisms[m % 3]; m += 1
            requests.append(make_request(rng, f'R{k + 1:03}', wardrobes[wid], wid, h, mech, rng.random() < 0.2)); k += 1
    return wardrobes, requests


def main():
    wardrobes, requests = generate()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'wardrobes.json').write_text(json.dumps(wardrobes, indent=1, ensure_ascii=False), encoding='utf8')
    (OUT / 'requests.json').write_text(json.dumps(requests, indent=1, ensure_ascii=False), encoding='utf8')
    with (OUT / 'requests.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(['id', 'wardrobe_id', 'language', 'horizon', 'complexity', 'n_constraints', 'today', 'expected_status', 'infeasibility', 'features', 'text', 'text_paraphrase', 'gold_request'])
        for r in requests:
            w.writerow([r['id'], r['wardrobe_id'], r['language'], r['horizon'], r['complexity'], r['n_constraints'], r['today'], r['expected_status'],
                        r['infeasibility'] or '', '+'.join(r['features']), r['text'], r['text_paraphrase'], json.dumps(r['gold_request'])])
    print({k: len(v) for k, v in wardrobes.items()}, 'garments')
    print(len(requests), 'requests', dict(Counter((r['horizon'], r['n_constraints']) for r in requests)))
    print(dict(Counter(r['expected_status'] for r in requests)), dict(Counter(r['language'] for r in requests)))
    print(dict(Counter(t for r in requests for t in r['features'])))


if __name__ == '__main__':
    main()
