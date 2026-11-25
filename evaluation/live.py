"""Small paired live benchmark; no results fabricated. Run from project directory."""
import sys,json,csv,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import chat,run_agent,WARDROBE
from examples import EXAMPLES,request
from validator import validate_plan
cases=list(EXAMPLES.values())+[
('Monday and Tuesday formal, Wednesday casual, no repeated trousers on consecutive days.',request((0,1))),
('Three casual days, Wednesday cold, exclude pants_03, no repeated trousers.',request(cold=(2,),forbidden=['pants_03']))]
rows=[]
for i,(text,gold) in enumerate(cases):
 for method in ('direct','agent'):
  t=time.perf_counter(); row=dict(case=i+1,method=method,valid=False,exact_compile='',status='',error='')
  try:
   if method=='agent':
    r=run_agent(text); p=r['plan']; row['exact_compile']=r['request']==gold
   else:
    prompt='Return only JSON with status success or infeasible, outfits list, message string. Each outfit has day, top, bottom, shoes, jacket (ID or null). Exactly Monday Tuesday Wednesday. Casual/formal exact; warmth max of top and jacket; mild default 1, cold 3; no repeat bottom by default. Use only available owned items. Wardrobe: '+json.dumps(WARDROBE)
    p=json.loads(chat([{'role':'system','content':prompt},{'role':'user','content':text}])['content'])
   if p:
    row['status']=p.get('status'); row['valid']=validate_plan(WARDROBE,gold,p)['valid'] if p.get('status')=='success' else (p.get('status')=='infeasible' and i==1)
  except Exception as e: row['error']=str(e)
  row['seconds']=round(time.perf_counter()-t,3); rows.append(row); print(row)
with (Path(__file__).parent/'live_results.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
