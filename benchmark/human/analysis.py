"""Analysis of the human outfit ratings (benchmark/human/ratings/*.csv joined with key.csv).

Reports
  * agreement: Krippendorff's alpha (interval metric) and mean pairwise Spearman between raters
  * quality per run (mean human rating, bootstrap 95% CI) -> H2 "at equal quality"
  * Spearman rho between the mean human rating of an outfit and its compatibility score, for the LLM matrix C and for
    the colour rules, with a paired bootstrap CI of the difference rho(C) - rho(rules) -> H3
Nothing is simulated: with no rating files, summary() reports available=False.
    python -m benchmark.human.analysis
"""
from __future__ import annotations

import csv
import random
import statistics
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmark.metrics import spearman, bootstrap_ci

HERE = Path(__file__).parent


def krippendorff_interval(units: dict[str, list[float]]) -> float | None:
    """Krippendorff's alpha, interval metric, missing ratings allowed (units with fewer than 2 ratings are ignored)."""
    pairable = {u: v for u, v in units.items() if len(v) >= 2}
    values = [x for v in pairable.values() for x in v]; n = len(values)
    if n < 2: return None
    d_o = sum(sum((a - b) ** 2 for i, a in enumerate(v) for j, b in enumerate(v) if i != j) / (len(v) - 1) for v in pairable.values()) / n
    d_e = sum((a - b) ** 2 for i, a in enumerate(values) for j, b in enumerate(values) if i != j) / (n * (n - 1))
    return None if d_e == 0 else 1 - d_o / d_e


def load(here: Path = HERE):
    key = {r['outfit_id']: r for r in csv.DictReader((here / 'key.csv').open(encoding='utf8'))}
    ratings: dict[str, dict[str, float]] = {}
    for p in sorted((here / 'ratings').glob('*.csv')):
        rows = {r['outfit_id']: float(r['rating']) for r in csv.DictReader(p.open(encoding='utf8')) if r['rating'].strip()}
        if rows: ratings[p.stem] = rows
    return key, ratings


def _rho_ci(pairs, n_boot=2000, seed=0):
    rho = spearman([a for a, _ in pairs], [b for _, b in pairs]); rng = random.Random(seed); bs = []
    for _ in range(n_boot):
        s = [rng.choice(pairs) for _ in pairs]; v = spearman([a for a, _ in s], [b for _, b in s])
        if v is not None: bs.append(v)
    bs.sort()
    return dict(rho=rho, lo=bs[int(.025 * len(bs))] if bs else None, hi=bs[int(.975 * len(bs)) - 1] if bs else None, n=len(pairs))


def summary(here: Path = HERE) -> dict:
    if not (here / 'key.csv').exists(): return dict(available=False, reason='no outfits exported yet (python -m benchmark.human.export)')
    key, ratings = load(here)
    if not ratings: return dict(available=False, reason='no rating files in benchmark/human/ratings/')
    units = defaultdict(list)
    for r in ratings.values():
        for oid, v in r.items(): units[oid].append(v)
    out = dict(available=True, raters=len(ratings), outfits_rated=len(units), ratings=sum(len(v) for v in units.values()))
    out['krippendorff_alpha_interval'] = krippendorff_interval(units)
    pair_rhos = []
    for a, b in combinations(ratings, 2):
        common = sorted(set(ratings[a]) & set(ratings[b]))
        if len(common) >= 3:
            v = spearman([ratings[a][o] for o in common], [ratings[b][o] for o in common])
            if v is not None: pair_rhos.append(v)
    out['mean_pairwise_spearman'] = statistics.fmean(pair_rhos) if pair_rhos else None
    mean = {o: statistics.fmean(v) for o, v in units.items()}
    by_run = defaultdict(list)
    for o, m in mean.items(): by_run[key[o]['run']].append(m)
    out['quality_by_run'] = {r: dict(mean=statistics.fmean(v), ci=bootstrap_ci(v), n=len(v)) for r, v in sorted(by_run.items())}
    for col in ('compat_llm', 'compat_rules'):
        pairs = [(float(key[o][col]), m) for o, m in mean.items() if key[o][col] != '']
        out[f'rho_{col}'] = _rho_ci(pairs) if len(pairs) >= 3 else None
    both = [(float(key[o]['compat_llm']), float(key[o]['compat_rules']), m) for o, m in mean.items() if key[o]['compat_llm'] != '']
    if len(both) >= 3:
        rng = random.Random(0); diffs = []
        for _ in range(2000):
            s = [rng.choice(both) for _ in both]
            a = spearman([x for x, _, _ in s], [h for _, _, h in s]); b = spearman([y for _, y, _ in s], [h for _, _, h in s])
            if a is not None and b is not None: diffs.append(a - b)
        diffs.sort()
        out['rho_difference_llm_minus_rules'] = dict(lo=diffs[int(.025 * len(diffs))], hi=diffs[int(.975 * len(diffs)) - 1]) if diffs else None
    return out


if __name__ == '__main__':
    import json
    print(json.dumps(summary(), indent=1, default=str))
