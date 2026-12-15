"""Run systems on WARDROBE-PLAN. Results are appended to benchmark/results/raw/<run key>.jsonl and a run resumes
where it stopped (requests already in the file are skipped), so long runs can be interrupted.

Run keys: S0, S3, S3o (no LLM); S1@<model>, S2@<model>, S4@<model> (LLM systems); a ~para suffix for the
paraphrased requests (text_paraphrase), e.g. S4@qwen2.5-7b~para.

Examples
  python -m benchmark.run --systems S0,S3,S3o                       # all 150 requests, no LLM
  python -m benchmark.run --systems S3 --text paraphrase            # rule compiler on the held-out paraphrases
  python -m benchmark.run --systems S4 --model qwen2.5-7b --build-compat
  python -m benchmark.run --systems S1,S2,S4 --model qwen2.5-7b --sample 2   # 2 requests per (horizon, #constraints) cell
  python -m benchmark.run --systems S4 --ids R001,R002
Then: python -m benchmark.evaluate
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark.systems import run, run_key, USES_LLM

ROOT = Path(__file__).parent
DATA = ROOT / 'data'; RAW = ROOT / 'results' / 'raw'
COMPAT_CACHE = DATA / 'compat_cache.json'
V1 = ROOT / 'v1' / 'data'


def load(data_dir: Path = DATA):
    wardrobes = json.loads((data_dir / 'wardrobes.json').read_text(encoding='utf8'))
    requests = json.loads((data_dir / 'requests.json').read_text(encoding='utf8'))
    return wardrobes, requests


def select(requests, ids=None, sample=None, wardrobes=None):
    """Explicit IDs, or a stratified sample: the first `sample` requests of every (horizon, #constraints) cell."""
    if ids: return [r for r in requests if r['id'] in ids]
    pool = [r for r in requests if not wardrobes or r['wardrobe_id'] in wardrobes]
    if not sample: return pool
    out = []; seen = {}
    for r in pool:
        cell = (r['horizon'], r.get('n_constraints', r.get('complexity')))
        if seen.get(cell, 0) < sample: out.append(r); seen[cell] = seen.get(cell, 0) + 1
    return out


def matrix(model=None):
    from compatibility import CompatibilityMatrix
    import config
    return CompatibilityMatrix(COMPAT_CACHE, model=config.model(model)['name'] if model else None)


def build_compat(wardrobes, wids, model=None):
    import llm
    m = matrix(model)
    with llm.use_model(model):
        for wid in wids:
            w = wardrobes[wid]; need = m.calls_needed(w)
            print(f'compatibility {wid} ({m.model}): {len(m.pairs(w))} pairs, {need} LLM calls needed', flush=True)
            started = time.perf_counter()
            m.build(w, progress=lambda i, n: print(f'  {i}/{n} calls, {time.perf_counter() - started:.0f}s', flush=True) if i % 10 == 0 or i == n else None)
            print(f'  coverage {m.coverage(w):.2%}', flush=True)
    return m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--systems', default='S0,S3,S3o')
    ap.add_argument('--model', default='', help='model label or name from config/rewear.toml for the LLM systems (default: LLM_MODEL in .env)')
    ap.add_argument('--text', choices=['original', 'paraphrase'], default='original')
    ap.add_argument('--ids', default='')
    ap.add_argument('--sample', type=int, default=0, help='requests per (horizon, #constraints) cell; 0 = all')
    ap.add_argument('--wardrobes', default='', help='restrict to these wardrobe IDs, e.g. W1,W2')
    ap.add_argument('--build-compat', action='store_true', help='rate missing garment pairs with the LLM before running S4')
    a = ap.parse_args(argv)
    import config, llm
    model = a.model or None
    label = config.model(model)['label'] if model else config.model(llm.settings()['model'])['label']
    field = 'text' if a.text == 'original' else 'text_paraphrase'
    wardrobes, requests = load()
    items = select(requests, set(filter(None, a.ids.split(','))), a.sample, set(filter(None, a.wardrobes.split(','))))
    systems = a.systems.split(',')
    if any(USES_LLM[s] for s in systems):
        try:
            with llm.use_model(model): llm.warm_up()
        except Exception as e: print('warm-up failed:', e)
    compat = None
    if 'S4' in systems:
        compat = build_compat(wardrobes, sorted({r['wardrobe_id'] for r in items}), model) if a.build_compat else matrix(model)
    RAW.mkdir(parents=True, exist_ok=True)
    for s in systems:
        key = run_key(s, label, field)
        path = RAW / f'{key}.jsonl'
        done = {json.loads(l)['request_id'] for l in path.read_text(encoding='utf8').splitlines() if l.strip()} if path.exists() else set()
        todo = [r for r in items if r['id'] not in done]
        print(f'{key}: {len(todo)} to run ({len(done)} already done)', flush=True)
        for k, item in enumerate(todo):
            res = run(s, item, wardrobes[item['wardrobe_id']], compat, model=model if USES_LLM[s] else None, text_field=field)
            res['run_key'] = key
            with path.open('a', encoding='utf8') as f: f.write(json.dumps(res, ensure_ascii=False) + '\n')
            print(f"  {key} {item['id']} h={item['horizon']} n={item.get('n_constraints')} -> {res['status']} ({res['seconds']:.1f}s, {res['usage']['calls']} calls) [{k + 1}/{len(todo)}]", flush=True)


if __name__ == '__main__':
    main()
