"""Compare LLMs as constraint compilers: accuracy, latency and memory (CPU or GPU).

For each model, every selected request is compiled once by the REWEAR compiler (precheck + LLM + Python horizon
rules, no planning) and scored against the gold atoms. Per call we record latency, prompt/completion tokens and
generation speed; after each model we record its memory as reported by the server (Ollama /api/ps: size and
size_vram, i.e. how much of the model sits in GPU memory) and, if available, nvidia-smi.

    python -m benchmark.model_bench --models qwen2.5-3b,qwen2.5-7b [--text paraphrase] [--sample 3]
writes benchmark/results/models/<label>[~para].jsonl and models.md / models.csv (all models found).
Models must be pulled first (ollama pull qwen2.5:3b). A model that is not installed is reported and skipped.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
import llm
from benchmark.run import load, select
from benchmark.metrics import atoms, prf, gold_atoms, bootstrap_ci, wilson

OUT = Path(__file__).parent / 'results' / 'models'


def gpu_memory() -> dict:
    """nvidia-smi memory use (MiB) of every GPU, or {} when there is no NVIDIA GPU."""
    if not shutil.which('nvidia-smi'): return {}
    try:
        q = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.used,memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10)
        return {f'gpu{i}': dict(name=n.strip(), used_mib=int(u), total_mib=int(t)) for i, (n, u, t) in enumerate(l.split(',') for l in q.stdout.strip().splitlines())}
    except Exception:
        return {}


def ollama_ps() -> list[dict]:
    cfg = llm.settings()
    if not llm.is_local(cfg['base']): return []
    try:
        with urllib.request.urlopen(cfg['base'][:-3] + '/api/ps', timeout=10) as r:
            return [dict(name=m['name'], size_mb=round(m.get('size', 0) / 2**20), vram_mb=round(m.get('size_vram', 0) / 2**20)) for m in json.load(r).get('models', [])]
    except Exception:
        return []


def compile_one(item, wardrobe):
    from agent import run_structured
    started = time.perf_counter()
    with llm.meter() as u:
        r = run_structured(item['text'], wardrobe, today=dt.date.fromisoformat(item['today']), forecast_days=item['forecast'],
                           planner=lambda w, req: dict(status='skipped', outfits=[], message=''))
    req = r['request']
    stated = [s == 'user' for s in r.get('warmth_sources') or []] or None
    p, rc, f1 = prf(atoms(req, stated), gold_atoms(item)) if req else (0.0, 0.0, 0.0)
    return dict(request_id=item['id'], horizon=item['horizon'], n_constraints=item['n_constraints'], language=item['language'],
                status='compiled' if req else ('clarification' if r.get('clarification') else 'error'), precision=p, recall=rc, f1=f1,
                exact=bool(req) and atoms(req, stated) == gold_atoms(item), **{**u.dict(), 'seconds': round(time.perf_counter() - started, 3)})


def bench_model(label, items, wardrobes, text_field):
    m = config.model(label); path = OUT / f"{m['label']}{'~para' if text_field != 'text' else ''}.jsonl"
    done = {r['request_id'] for r in (json.loads(l) for l in path.read_text(encoding='utf8').splitlines() if l.strip()) if r.get('status') != 'error'} if path.exists() else set()
    with llm.use_model(label):
        try:
            t = time.perf_counter(); llm.warm_up(); load_s = time.perf_counter() - t
        except Exception as e:
            print(f"{m['label']}: not available ({e})"); return
        mem = dict(ollama=ollama_ps(), nvidia=gpu_memory(), load_seconds=round(load_s, 1))
        (OUT / f"{m['label']}.memory.json").write_text(json.dumps(mem, indent=1), encoding='utf8')
        for k, it in enumerate([i for i in items if i['id'] not in done]):
            try: row = compile_one(dict(it, text=it[text_field]), wardrobes[it['wardrobe_id']])
            except Exception as e: row = dict(request_id=it['id'], status='error', error=str(e)[:200], f1=0.0, exact=False)
            row.update(model=m['label'], text_field=text_field)
            with path.open('a', encoding='utf8') as f: f.write(json.dumps(row) + '\n')
            print(f"  {m['label']} {it['id']} f1={row['f1']:.2f} {row.get('seconds', 0):.1f}s [{k + 1}]", flush=True)


def report():
    rows = []
    for p in sorted(OUT.glob('*.jsonl')):
        rs = [json.loads(l) for l in p.read_text(encoding='utf8').splitlines() if l.strip()]
        if not rs: continue
        label = p.stem.split('~')[0]
        memf = OUT / f'{label}.memory.json'; mem = json.loads(memf.read_text()) if memf.exists() else {}
        olla = next((x for x in mem.get('ollama', []) if x['name'] == config.model(label)['name']), {})
        f1 = [r['f1'] for r in rs]; secs = [r['seconds'] for r in rs if r.get('seconds')]
        tps = [r['completion_tokens'] / r['seconds'] for r in rs if r.get('completion_tokens') and r.get('seconds')]
        ex = sum(bool(r['exact']) for r in rs); lo, hi = wilson(ex, len(rs)); flo, fhi = bootstrap_ci(f1)
        rows.append(dict(run=p.stem, n=len(rs), f1=statistics.fmean(f1), f1_lo=flo, f1_hi=fhi, exact=ex / len(rs), exact_lo=lo, exact_hi=hi,
                         median_seconds=statistics.median(secs) if secs else None, completion_tokens_per_s=statistics.median(tps) if tps else None,
                         model_size_mb=olla.get('size_mb'), vram_mb=olla.get('vram_mb'), load_seconds=mem.get('load_seconds'),
                         gpu=';'.join(f"{g['name']} {g['used_mib']}/{g['total_mib']} MiB" for g in mem.get('nvidia', {}).values())))
    if not rows: print('no model runs yet'); return
    with (OUT / 'models.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    fmt = lambda v, d=2: '—' if v is None else f'{v:.{d}f}'
    md = ['# LLMs as constraint compilers', '', 'One compile call per request (REWEAR compiler, no planning). F1 over constraint atoms vs gold; '
          'bootstrap / Wilson 95% CI. Memory from Ollama /api/ps (vram = part of the model held in GPU memory) and nvidia-smi.', '',
          '| Run | n | F1 | Exact match | Median s / request | Completion tok/s | Model MB | In VRAM MB | GPU |', '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        md.append(f"| {r['run']} | {r['n']} | {fmt(r['f1'])} [{fmt(r['f1_lo'])}, {fmt(r['f1_hi'])}] | {r['exact']:.0%} [{r['exact_lo']:.0%}, {r['exact_hi']:.0%}] | "
                  f"{fmt(r['median_seconds'], 1)} | {fmt(r['completion_tokens_per_s'], 1)} | {r['model_size_mb'] or '—'} | {r['vram_mb'] if r['vram_mb'] is not None else '—'} | {r['gpu'] or 'none'} |")
    (OUT / 'models.md').write_text('\n'.join(md) + '\n', encoding='utf8'); print('\n'.join(md))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', default='')
    ap.add_argument('--text', choices=['original', 'paraphrase'], default='original')
    ap.add_argument('--sample', type=int, default=0)
    ap.add_argument('--report-only', action='store_true')
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if not a.report_only:
        wardrobes, requests = load(); items = select(requests, sample=a.sample)
        for label in filter(None, a.models.split(',')):
            bench_model(label, items, wardrobes, 'text' if a.text == 'original' else 'text_paraphrase')
    report()


if __name__ == '__main__':
    main()
