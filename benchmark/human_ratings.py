"""Human ratings of garment pairs, to measure how well compatibility scores agree with people.

  python -m benchmark.human_ratings export [--n 60]
      writes benchmark/results/human_ratings.csv: a stratified sample of rated pairs (low, medium and high
      LLM scores) with an EMPTY human_rating column. Raters fill in 1-5 (how well the two garments go
      together), without looking at the score columns (hide them in the spreadsheet).
  python -m benchmark.evaluate
      then reports Spearman's rho between human ratings and the LLM and rule scores, with a bootstrap 95% CI.

No ratings are generated or simulated by this script: until people fill the file, the correlation is
reported as unavailable.
"""
import argparse, csv, random, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark.run import load, COMPAT_CACHE, V1
from compatibility import CompatibilityMatrix, rule_score, describe

OUT=Path(__file__).parent/'v1'/'results'/'human_ratings.csv'  # v1 pair study (superseded by benchmark/human/)


def export(n=60, seed=0):
    wardrobes,_=load(V1); m=CompatibilityMatrix(COMPAT_CACHE)
    rated=[(wid,a,b,m.score(a,b)) for wid,w in wardrobes.items() for a,b in m.pairs(w) if m.score(a,b) is not None]
    if not rated: raise SystemExit('No LLM-rated pairs yet: run python -m benchmark.run --systems S4 --build-compat first.')
    rng=random.Random(seed); bins=[[r for r in rated if lo<=r[3]<hi] for lo,hi in ((0,.4),(.4,.7),(.7,1.01))]
    sample=[]
    for b in bins: sample+=rng.sample(b,min(len(b),n//3))
    rng.shuffle(sample)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    if OUT.exists(): raise SystemExit(f'{OUT} exists; move it away first so no ratings are overwritten.')
    with OUT.open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f); w.writerow(['pair_id','wardrobe_id','garment_a','garment_b','human_rating','llm_score','rule_score'])
        for k,(wid,a,b,s) in enumerate(sample): w.writerow([f'P{k+1:03}',wid,describe(a),describe(b),'',round(s,3),round(rule_score(a,b),3)])
    print(f'{len(sample)} pairs written to {OUT}')


if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('command',choices=['export']); ap.add_argument('--n',type=int,default=60)
    a=ap.parse_args(); export(a.n)
