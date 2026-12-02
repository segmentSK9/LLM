import csv,sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from examples import request
from llm_parser import WARDROBE,parse_request
from outfit_planner import plan_outfits
from validator import validate_plan
from schema import check_request
cases=[]
for i in range(5):
 r=request(formal=() if i==0 else (i%3,)); cases.append((f'S{i+1}','simple',r,'success'))
for i in range(5):
 r=request(formal=(i%3,),cold=((i+1)%3,),forbidden=['pants_03'] if i%2 else ['top_04']); cases.append((f'M{i+1}','multi',r,'success'))
for i,cat in enumerate(['shoes','top','bottom','jacket','shoes']):
 ids=[x['id'] for x in WARDROBE if x['category']==cat]
 r=request(forbidden=ids if cat!='jacket' else ids+['top_03'],cold=(0,) if cat=='jacket' else ()); cases.append((f'I{i+1}','impossible',r,'infeasible'))
# Ambiguity needs natural-language interpretation, not an oracle JSON.
ambiguous=['Dress appropriately.','Plan my outfits for next month.','Use my favourite outfit.','Make Monday both strictly casual and strictly formal.','Wear something suitable for rain (rain protection required).']
rows=[]
for ident,group,r,expected in cases:
 start=time.perf_counter(); p=plan_outfits(WARDROBE,r); v=validate_plan(WARDROBE,r,p) if p['status']=='success' else None
 rows.append(dict(id=ident,group=group,mode='gold_json',expected=expected,status=p['status'],valid=v['valid'] if v else '',violations=len(v['violations']) if v else '',solver_ms=round((time.perf_counter()-start)*1000,3)))
path=Path(__file__).parent/'results.csv'
with path.open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
(Path(__file__).parent/'ambiguous_requests.json').write_text(json.dumps(ambiguous,indent=2))
print(f'{sum(r["expected"]==r["status"] for r in rows)}/{len(rows)} expected statuses; gold JSON only, no LLM calls.')
