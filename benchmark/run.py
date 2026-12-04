"""Run systems on WARDROBE-PLAN. Results are appended to benchmark/results/raw/<system>.jsonl and the run
resumes where it stopped (requests already in the file are skipped), so long CPU runs can be interrupted.

Examples
  python -m benchmark.run --systems S0,S3                    # all 150 requests, no LLM
  python -m benchmark.run --systems S4 --sample 2 --build-compat
  python -m benchmark.run --systems S1,S2,S4 --sample 2      # 2 requests per (horizon, complexity) cell = 18
  python -m benchmark.run --systems S4 --ids R001,R002
Then: python -m benchmark.evaluate
"""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark.systems import run, USES_LLM

ROOT=Path(__file__).parent
DATA=ROOT/'data'; RAW=ROOT/'results'/'raw'
COMPAT_CACHE=DATA/'compat_cache.json'


def load():
    wardrobes=json.loads((DATA/'wardrobes.json').read_text(encoding='utf8'))
    requests=json.loads((DATA/'requests.json').read_text(encoding='utf8'))
    return wardrobes,requests


def select(requests, ids=None, sample=None, wardrobes=None):
    """Explicit IDs, or a stratified sample: the first `sample` requests of every (horizon, complexity) cell."""
    if ids: return [r for r in requests if r['id'] in ids]
    pool=[r for r in requests if not wardrobes or r['wardrobe_id'] in wardrobes]
    if not sample: return pool
    out=[]; seen={}
    for r in pool:
        cell=(r['horizon'],r['complexity'])
        if seen.get(cell,0)<sample: out.append(r); seen[cell]=seen.get(cell,0)+1
    return out


def matrix():
    from compatibility import CompatibilityMatrix
    return CompatibilityMatrix(COMPAT_CACHE)


def build_compat(wardrobes, wids):
    m=matrix()
    for wid in wids:
        w=wardrobes[wid]; need=m.calls_needed(w)
        print(f'compatibility {wid}: {len(m.pairs(w))} pairs, {need} LLM calls needed',flush=True)
        started=time.perf_counter()
        m.build(w,progress=lambda i,n:print(f'  {i}/{n} calls, {time.perf_counter()-started:.0f}s',flush=True) if i%10==0 or i==n else None)
        print(f'  coverage {m.coverage(w):.2%}',flush=True)
    return m


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--systems',default='S0,S3')
    ap.add_argument('--ids',default='')
    ap.add_argument('--sample',type=int,default=0,help='requests per (horizon, complexity) cell; 0 = all')
    ap.add_argument('--wardrobes',default='',help='restrict to these wardrobe IDs, e.g. W1,W2')
    ap.add_argument('--build-compat',action='store_true',help='rate missing garment pairs with the LLM before running S4')
    a=ap.parse_args(argv)
    wardrobes,requests=load()
    items=select(requests,set(filter(None,a.ids.split(','))),a.sample,set(filter(None,a.wardrobes.split(','))))
    systems=a.systems.split(',')
    if any(USES_LLM[s] for s in systems):
        import llm
        try: llm.warm_up()
        except Exception as e: print('warm-up failed:',e)
    compat=None
    if 'S4' in systems:
        compat=build_compat(wardrobes,sorted({r['wardrobe_id'] for r in items})) if a.build_compat else matrix()
    RAW.mkdir(parents=True,exist_ok=True)
    for s in systems:
        path=RAW/f'{s}.jsonl'
        done={json.loads(l)['request_id'] for l in path.read_text(encoding='utf8').splitlines() if l.strip()} if path.exists() else set()
        todo=[r for r in items if r['id'] not in done]
        print(f'{s}: {len(todo)} to run ({len(done)} already done)',flush=True)
        for k,item in enumerate(todo):
            res=run(s,item,wardrobes[item['wardrobe_id']],compat)
            with path.open('a',encoding='utf8') as f: f.write(json.dumps(res,ensure_ascii=False)+'\n')
            print(f"  {s} {item['id']} h={item['horizon']} {item['complexity']} -> {res['status']} ({res['seconds']:.1f}s, {res['usage']['calls']} calls) [{k+1}/{len(todo)}]",flush=True)


if __name__=='__main__': main()
