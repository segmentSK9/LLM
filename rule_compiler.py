"""Hand-written request compiler (no LLM), used by system S3.

It turns a request into the same compiled-constraint JSON as the LLM compiler, with keyword and pattern rules
in English and French. It exists to measure what the LLM adds in language flexibility: it handles phrasings
its author anticipated and fails on others. Threat to validity: the rules were written by people who had seen
the benchmark's sentence templates, so S3's compile accuracy on WARDROBE-PLAN is an optimistic estimate; the
tests also run it on the v1 benchmark and on hand-written requests it was not tuned on.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from guard import precheck, COUNT, NUMBER_WORDS
from horizon import DAY_WORD, START, stated_days, _offset
from preferences import COLOURS
from schema import WEEKDAYS, MAX_DAYS
from weather import warmth_level

TIME_WORD = r"\b(today|tomorrow|aujourd'hui|demain|" + '|'.join(DAY_WORD) + r")\b"
RANGE = r"\b(?:from|de|du)\s+(" + '|'.join(DAY_WORD) + r")\s+(?:to|until|through|à|a|au|jusqu'à)\s+(" + '|'.join(DAY_WORD) + r")\b"
SINGLE = r"\b(an outfit|a single outfit|one outfit|une tenue|une seule tenue|un look)\b"
FORMAL_EVENT = (r"\b(formal\w*|interview\w*|meeting\w*|wedding\w*|ceremon\w*|funeral\w*|conference\w*|conf[ée]rence\w*|presentation\w*|gala|office|"
                r"formel\w*|entretien\w*|r[ée]union\w*|mariage\w*|c[ée]r[ée]monie\w*|enterrement\w*|pr[ée]sentation\w*|soutenance\w*|bureau)\b")
EVERY_DAY = r"\b(every day|each day|all week|tous les jours|chaque jour|toute la semaine)\b"
NEG = r"\b(no|not|don'?t|do not|without|never|n'|ne|pas|sans|jamais|rien)\b"
RAIN = r"\b(rain\w*|showers?|pleuvoir|pleut|pluie|pluvieu\w*|averses?)\b"
DEGREES = r"(-?\d+)\s*(?:°|º|deg\w*|degr[ée]s?|c\b)"
COLD = {3: r"\b(cold|freezing|froid|glacial|gel\w*)\b", 2: r"\b(cool|chilly|frais|fra[îi]che)\b", 1: r"\b(warm|hot|chaud|doux|douce)\b"}
REPEAT = r"\b(repeat|r[ée]p[èée]te\w*|more than once|only once|plus d'une fois|une seule fois)\b"
ALLOW_REPEAT = r"\b(don'?t mind|do not mind|fine|ok|okay|ça ne me dérange pas|cela ne me dérange pas|peu importe)\b.*\b(same|m[êe]me)\b"
SAME_BOTTOM = r"\b(same (trousers|pants|bottom)|m[êe]me pantalon)\b"
LEAST = r"\b(least[- ]worn|least often worn|moins port[ée]e?s?|le moins port[ée])\b"
ANYTIME = r"\b(at some point|at least once|sometime|au moins une fois|un des jours)\b"
WANT = r"\b(wear|want|put on|include|porter|mettre|veux)\b"
EXCLUDE_VERB = r"\b(don'?t|do not|without|n'utilise pas|ne mets pas|sans|pas mon|pas ma|pas mes|ne veux pas|except|sauf|avoid|leave out|exclude)\b"


def _clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.;!?\n]+", text) if c.strip()]


def _days_in(clause: str, today: dt.date) -> list[int]:
    return [_offset(m.group(0), today) for m in re.finditer(TIME_WORD, clause, re.I)]


def _number(word: str) -> int | None:
    w = word.lower()
    return int(w) if w.isdigit() else NUMBER_WORDS.get(w)


def horizon(text: str, today: dt.date) -> list[str]:
    """Consecutive weekday names of the plan."""
    wd = today.weekday()
    m = re.search(RANGE, text, re.I)
    if m:
        a, b = _offset(m.group(1), today), _offset(m.group(2), today)
        n = (b - a) % 7 + 1
        return [WEEKDAYS[(wd + a + i) % 7] for i in range(n)]
    n = stated_days(text)
    if n is None and re.search(SINGLE, text, re.I): n = 1
    s = re.search(START, text, re.I)
    head = _clauses(text)[0] if _clauses(text) else text
    first_words = _days_in(head, today)
    mentioned = _days_in(text, today)
    if n is not None:
        if s: start = _offset(s.group(2), today)
        elif n == 1 and first_words: start = first_words[0]
        elif all(o < n for o in mentioned): start = 0
        else: start = min(mentioned)
        return [WEEKDAYS[(wd + start + i) % 7] for i in range(min(n, MAX_DAYS))]
    if mentioned:
        a, b = min(mentioned), max(mentioned)
        return [WEEKDAYS[(wd + a + i) % 7] for i in range(b - a + 1)]
    return [WEEKDAYS[(wd + i) % 7] for i in range(3)]


def _garments(clause: str, wardrobe: list[dict]) -> list[dict]:
    """Garments named in a clause: full name match, longest names first so 'black jeans' beats 'jeans'."""
    low = clause.lower(); found = []
    for x in sorted(wardrobe, key=lambda x: -len(x['name'])):
        name = x['name'].lower()
        if name in low:
            found.append(x); low = low.replace(name, ' ')
    return found


COLOUR_WORDS = {**COLOURS, 'anthracite': 'charcoal', 'marine': 'navy'}


def _colour_ban(clause: str) -> list[str]:
    out = []; clause = re.sub(r"\bbleu marine\b", 'marine', clause, flags=re.I)
    for w, c in COLOUR_WORDS.items():
        if re.search(r"\b(nothing|no|rien en|rien de|pas de|aucun\w*)\s+(" + re.escape(w) + r")\b", clause, re.I):
            out.append(c)
    return sorted(set(out))


def compile_rules(text: str, wardrobe: list[dict], today: dt.date) -> dict[str, Any]:
    """Compiled request (min_warmth None when the text states no temperature). Raises ValueError for a clarification."""
    reason = precheck(text, MAX_DAYS)
    if reason: raise ValueError(reason)
    names = horizon(text, today)
    days = [dict(day=n, formality='casual', min_warmth=None, rain=False) for n in names]
    pos = {n: i for i, n in enumerate(names)}
    req: dict[str, Any] = dict(days=days, avoid_same_bottom_consecutive_days=True, forbidden_item_ids=[], forbidden_colours=[],
                               required_items=[], once_only_item_ids=[], include_least_worn=0)

    def target(clause):
        idx = [pos[WEEKDAYS[(today.weekday() + o) % 7]] for o in _days_in(clause, today) if WEEKDAYS[(today.weekday() + o) % 7] in pos]
        return idx or ([0] if len(days) == 1 else [])

    for clause in _clauses(text):
        negated = re.search(NEG, clause, re.I) is not None
        garments = _garments(clause, wardrobe)
        clause_with_names = clause
        for x in garments:  # garment names ("rain jacket", "white t-shirt") must not trigger weather or colour rules
            clause = re.sub(re.escape(x['name']), ' ', clause, flags=re.I)
        if re.search(FORMAL_EVENT, clause, re.I) and not garments:
            idx = range(len(days)) if re.search(EVERY_DAY, clause, re.I) or not target(clause) else target(clause)
            if not negated:
                for i in idx: days[i]['formality'] = 'formal'
        if re.search(RAIN, clause, re.I) and not re.search(r"\b(no rain|pas de pluie|won'?t rain|ne pleuvra pas)\b", clause, re.I):
            for i in target(clause): days[i]['rain'] = True
        level = None
        m = re.search(DEGREES, clause, re.I)
        if m: level = warmth_level(int(m.group(1)))
        else:
            for lv, pat in COLD.items():
                if re.search(pat, clause, re.I): level = lv; break
        if level is not None and not garments:
            for i in target(clause): days[i]['min_warmth'] = level
        if re.search(ALLOW_REPEAT, clause, re.I): req['avoid_same_bottom_consecutive_days'] = False
        if re.search(LEAST, clause, re.I):
            m = re.search(r"\b(\d+|" + '|'.join(NUMBER_WORDS) + r")\b", clause, re.I)
            req['include_least_worn'] = min(_number(m.group(1)) or 1, 7) if m else 1
            continue
        req['forbidden_colours'] += [c for c in _colour_ban(clause) if c not in req['forbidden_colours']]
        if not garments: continue
        clause = clause_with_names
        if re.search(REPEAT, clause, re.I):
            req['once_only_item_ids'] += [x['id'] for x in garments if x['id'] not in req['once_only_item_ids']]
        elif re.search(EXCLUDE_VERB, clause, re.I) or negated:
            req['forbidden_item_ids'] += [x['id'] for x in garments if x['id'] not in req['forbidden_item_ids']]
        elif re.search(WANT, clause, re.I):
            idx = [] if re.search(ANYTIME, clause, re.I) else target(clause)
            for x in garments:
                req['required_items'].append(dict(item_id=x['id'], day=names[idx[0]] if idx else None))
    return req
