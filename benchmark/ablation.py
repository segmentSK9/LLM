"""Ablation: S4 with vs without LLM compatibility ratings, on the same held-out requests (W2-W5).

  python -m benchmark.ablation
Reads benchmark/results/ablation/S4_sans_compat_W2-W5.jsonl (S4 run before the W2-W5 ratings existed: every pair
scored neutral) and the W2-W5 rows of benchmark/results/raw/S4.jsonl (same code, ratings available), scores both
with the same metrics and the same compatibility matrix, and writes benchmark/results/ablation/ablation.md.
"""
import json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark.run import load, COMPAT_CACHE, V1
from benchmark.metrics import evaluate_result
from benchmark.evaluate import summarize, table
from compatibility import CompatibilityMatrix

HERE=Path(__file__).parent/'v1'/'results'  # v1 benchmark (archived)
OFF=HERE/'ablation'/'S4_sans_compat_W2-W5.jsonl'; ON=HERE/'raw'/'S4.jsonl'


def rows(path, keep):
    return {r['request_id']:r for r in map(json.loads,filter(str.strip,path.read_text(encoding='utf8').splitlines())) if r['request_id'] in keep}


def main():
    wardrobes,requests=load(V1); items={r['id']:r for r in requests}
    held={i for i,r in items.items() if r['wardrobe_id']!='W1'}
    off,on=rows(OFF,held),rows(ON,held); ids=sorted(set(off)&set(on))
    if not ids: raise SystemExit('No request run in both conditions yet.')
    compat=CompatibilityMatrix(COMPAT_CACHE)
    score=lambda res:[evaluate_result(items[i],wardrobes[items[i]['wardrobe_id']],res[i],compat) for i in ids]
    summ={'S4 without LLM compatibility':summarize(score(off),wardrobes),'S4 with LLM compatibility':summarize(score(on),wardrobes)}
    md=['# Ablation: LLM compatibility ratings in S4','',f'Same {len(ids)} held-out requests (W2-W5), same code; only the availability of the cached pair ratings differs. '
        'The "LLM compatibility" aesthetic proxy is the quantity S4 optimises in the second condition, so it is circular there; '
        'the colour-rule proxy is independent of the LLM ratings.','',table(summ,'S4 with vs without LLM compatibility')]
    out=HERE/'ablation'/'ablation.md'; out.write_text('\n'.join(md)+'\n',encoding='utf8'); print('\n'.join(md))


if __name__=='__main__': main()
