"""Sample outfits from the benchmark runs for blind human rating.

    python -m benchmark.human.export --runs S1@qwen2.5-7b,S3,S4@qwen2.5-7b --n 100

Writes benchmark/human/outfits.csv (what raters see: outfit ID and garment descriptions, in random order, no system
name) and benchmark/human/key.csv (outfit ID -> run, request, day, automatic scores), kept apart so that raters stay blind.
Outfits are drawn evenly from the given runs, only from strictly valid plans, with a fixed seed.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmark.run import load, RAW, COMPAT_CACHE
from benchmark.checks import check, strictly_valid
from compatibility import CompatibilityMatrix, rule_score, describe
from cpsat_planner import PAIR_TYPES

HERE = Path(__file__).parent
PIECES = ('top', 'bottom', 'shoes', 'jacket')


def outfit_scores(o, index, compat):
    """Mean pair score of an outfit: LLM matrix C (None if a pair was never rated) and colour rules."""
    llm, rules = [], []
    for a, b in PAIR_TYPES:
        x, y = index.get(o.get(a)), index.get(o.get(b))
        if not x or not y: continue
        rules.append(rule_score(x, y))
        s = compat.score(x, y) if compat else None
        if s is not None: llm.append(s)
    return (statistics.fmean(llm) if llm else None), (statistics.fmean(rules) if rules else None)


def export(runs: list[str], n: int = 100, seed: int = 0, out: Path = HERE):
    wardrobes, requests = load(); items = {r['id']: r for r in requests}
    compat = CompatibilityMatrix(COMPAT_CACHE) if COMPAT_CACHE.exists() else None
    rng = random.Random(seed); pools = {}
    for run in runs:
        rows = [json.loads(l) for l in (RAW / f'{run}.jsonl').read_text(encoding='utf8').splitlines() if l.strip()]
        pool = []
        for r in rows:
            if r['status'] != 'success' or r['request_id'] not in items: continue
            it = items[r['request_id']]; w = wardrobes[it['wardrobe_id']]
            res, inv, _ = check(it, w, r['outfits'])
            if strictly_valid(res, inv): pool += [(run, it, o) for o in r['outfits']]
        rng.shuffle(pool); pools[run] = pool
    per = n // len(runs); sample = []
    for run in runs:
        if len(pools[run]) < per: raise SystemExit(f'{run}: only {len(pools[run])} valid outfits, {per} needed')
        sample += pools[run][:per]
    rng.shuffle(sample)
    if (out / 'outfits.csv').exists(): raise SystemExit(f"{out / 'outfits.csv'} exists; move it away first so no ratings are lost.")
    with (out / 'outfits.csv').open('w', newline='', encoding='utf8') as f1, (out / 'key.csv').open('w', newline='', encoding='utf8') as f2:
        a = csv.writer(f1); b = csv.writer(f2)
        a.writerow(['outfit_id'] + list(PIECES)); b.writerow(['outfit_id', 'run', 'request_id', 'wardrobe_id', 'day', 'compat_llm', 'compat_rules'])
        for k, (run, it, o) in enumerate(sample):
            index = {x['id']: x for x in wardrobes[it['wardrobe_id']]}; oid = f'O{k + 1:03}'
            a.writerow([oid] + [describe(index[o[c]]) if o.get(c) else '' for c in PIECES])
            llm_s, rule_s = outfit_scores(o, index, compat)
            b.writerow([oid, run, it['id'], it['wardrobe_id'], o['day'], '' if llm_s is None else round(llm_s, 4), round(rule_s, 4)])
    print(f'{len(sample)} outfits written to {out}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--runs', required=True); ap.add_argument('--n', type=int, default=100); ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args(); export(a.runs.split(','), a.n, a.seed)
