"""LLM-written explanation of an infeasible request, grounded on the CP-SAT diagnosis.

The solver decides WHAT conflicts (minimal unsatisfiable core) and WHICH single relaxations restore feasibility
(each one re-checked by the solver). The LLM only rephrases those facts for the user, in the user's language.
Its output is checked before use: it must not name a garment that is not in the diagnosis, and it must not
present a relaxation as already applied. Otherwise, or if the call fails, the template explanation is used.
No relaxation is ever applied here: the interface asks the user to confirm one first.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

SCHEMA = {'type': 'object', 'properties': {'explanation': {'type': 'string'}}, 'required': ['explanation'], 'additionalProperties': False}
SYSTEM = ('You explain to a user why their outfit plan is impossible. Use ONLY the facts given: the conflicting requirements and the '
          'possible changes. Do not add garments, days or reasons. Say that each change would make a plan possible and that nothing '
          'changes until the user chooses one. Two to four short sentences, in {language}.')
APPLIED = r"\b(I have|I've|I changed|I relaxed|I removed|has been (changed|relaxed|removed)|j'ai (modifi|retir|assoupli|chang)|a été (modifi|retir|assoupli))"


def template(diagnosis: dict) -> str:
    return diagnosis.get('explanation') or 'No plan satisfies all hard constraints.'


def grounded(text: str, diagnosis: dict, wardrobe: list[dict]) -> bool:
    facts = ' '.join(diagnosis.get('reasons', []) + diagnosis.get('relaxations', [])).lower()
    low = text.lower()
    for x in wardrobe:
        name = x['name'].lower()
        if name in low and name not in facts: return False
    if re.search(APPLIED, text, re.I): return False
    return bool(text.strip())


def explain_infeasibility(diagnosis: dict | None, wardrobe: list[dict], language: str = 'English',
                          client: Callable[[list, dict], str] | None = None) -> dict[str, Any]:
    """{text, source}: source is 'llm' when the LLM text passed the checks, else 'template'."""
    if not diagnosis: return dict(text='No plan satisfies all hard constraints.', source='template')
    if not diagnosis.get('reasons'): return dict(text=template(diagnosis), source='template')
    import llm
    client = client or llm.chat_json
    facts = dict(conflicting_requirements=diagnosis['reasons'], possible_changes=diagnosis.get('relaxations', []))
    try:
        raw = client([{'role': 'system', 'content': SYSTEM.format(language=language)},
                      {'role': 'user', 'content': json.dumps(facts, ensure_ascii=False)}], SCHEMA)
        text = json.loads(raw)['explanation'].strip()
    except Exception:
        return dict(text=template(diagnosis), source='template')
    if not grounded(text, diagnosis, wardrobe): return dict(text=template(diagnosis), source='template (LLM text rejected)')
    return dict(text=text, source='llm')
