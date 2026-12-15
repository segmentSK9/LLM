"""Ratings of the 60 human_ratings.csv pairs by a larger LLM (Claude Opus 5.5), used as a REFERENCE JUDGE,
not as human ratings. The rater saw only the garment descriptions (the score columns of P001-P004 had been
displayed earlier in the session, so the correlation is also reported without them).

    python -m benchmark.reference_ratings    -> writes results/reference_ratings.csv and results/reference_ratings.md
"""
import csv, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark.metrics import spearman

RES = Path(__file__).parent / 'v1' / 'results'  # v1 pair study (archived)
JUDGE = 'claude-opus-5-5'
RATINGS = [4,4,5,4,3,3,4,2,5,3, 4,4,2,5,3,3,4,3,3,5, 4,4,4,5,5,4,3,4,3,4,
           2,4,3,3,4,3,3,4,4,5, 2,3,4,3,3,3,5,4,4,4, 4,4,3,3,3,5,5,5,5,3]


def rho_ci(x, y, n_boot=2000, seed=0):
    r = spearman(x, y); rng = random.Random(seed); bs = []
    for _ in range(n_boot):
        idx = [rng.randrange(len(x)) for _ in x]
        bx, by = [x[i] for i in idx], [y[i] for i in idx]
        if len(set(bx)) > 1 and len(set(by)) > 1: bs.append(spearman(bx, by))
    bs.sort(); return r, bs[int(.025*len(bs))], bs[int(.975*len(bs))]


def main():
    rows = list(csv.DictReader((RES/'human_ratings.csv').open(encoding='utf8')))
    assert len(rows) == len(RATINGS)
    with (RES/'reference_ratings.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f); w.writerow(['pair_id','wardrobe_id','garment_a','garment_b','judge','judge_rating','llm_score','rule_score'])
        for r, k in zip(rows, RATINGS): w.writerow([r['pair_id'],r['wardrobe_id'],r['garment_a'],r['garment_b'],JUDGE,k,r['llm_score'],r['rule_score']])
    md = [f'# Compatibility scores vs a reference LLM judge ({JUDGE})', '',
          'Not human ratings. Spearman rho with bootstrap 95% CI (2000 resamples).', '',
          '| Pairs | Score | rho | 95% CI |', '|---|---|---|---|']
    for name, sel in (('all 60', rows), ('P005-P060 (56)', rows[4:])):
        j = [RATINGS[rows.index(r)] for r in sel]
        for key in ('llm_score','rule_score'):
            rho, lo, hi = rho_ci([float(r[key]) for r in sel], j)
            md.append(f'| {name} | {key} | {rho:.2f} | [{lo:.2f}, {hi:.2f}] |')
    rho, lo, hi = rho_ci([float(r['llm_score']) for r in rows], [float(r['rule_score']) for r in rows])
    md += ['', f'llm_score vs rule_score (all 60): rho {rho:.2f} [{lo:.2f}, {hi:.2f}]']
    (RES/'reference_ratings.md').write_text('\n'.join(md)+'\n', encoding='utf8'); print('\n'.join(md))


if __name__ == '__main__': main()
