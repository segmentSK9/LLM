"""Paired live benchmark against the configured LLM; no results fabricated. Run from the project directory.

Today is fixed to a Monday and no forecast is given, so unstated warmth defaults to mild (1) and
the gold requests from examples.py (Monday-Wednesday) are the exact expected compilations.
Methods: direct (LLM writes the plan itself), structured (default UI mode), agent (native tool calling).
Ambiguous requests are expected to end in a clarification, never in a plan.
"""
import sys,json,csv,time,datetime as dt
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import chat,run_agent,run_structured,warm_up,WARDROBE
from examples import EXAMPLES,request
from validator import validate_plan

TODAY=dt.date(2026,11,30)  # a Monday
cases=[(text,gold,'success' if name!='No shoes available' else 'infeasible') for name,(text,gold) in EXAMPLES.items()]+[
('Monday and Tuesday formal, Wednesday casual, no repeated trousers on consecutive days.',request((0,1)),'success'),
('Three casual days, Wednesday cold, exclude pants_03, no repeated trousers.',request(cold=(2,),forbidden=['pants_03']),'success')]
ambiguous=json.loads((Path(__file__).parent/'ambiguous_requests.json').read_text())
DIRECT='Return only JSON with status success or infeasible, outfits list, message string. Each outfit has day, top, bottom, shoes, jacket (ID or null). Exactly Monday Tuesday Wednesday. Casual/formal exact; warmth max of top and jacket; mild default 1, cold 3; no repeat bottom by default. Use only available owned items. Wardrobe: '+json.dumps(WARDROBE)

def correct(plan,gold,expected):
    if not plan: return False
    if expected=='infeasible': return plan.get('status')=='infeasible'
    return plan.get('status')=='success' and validate_plan(WARDROBE,gold,plan)['valid']

warm_up()
rows=[]
for i,(text,gold,expected) in enumerate(cases):
    for method in ('direct','structured','agent'):
        t=time.perf_counter(); row=dict(case=f'C{i+1}',method=method,expected=expected,status='',correct=False,exact_compile='',warnings='',error='')
        try:
            if method=='direct':
                raw=chat([{'role':'system','content':DIRECT},{'role':'user','content':text}])['content'] or ''
                p=json.loads(raw[raw.find('{'):raw.rfind('}')+1])  # tolerate ```json fences around the object
            else:
                r=(run_structured if method=='structured' else run_agent)(text,today=TODAY)
                p=r['plan']; row['exact_compile']=r['request']==gold; row['warnings']=len(r.get('warnings') or [])
            row['status']=(p or {}).get('status','none'); row['correct']=correct(p,gold,expected)
        except Exception as e: row['error']=str(e)[:200]
        row['seconds']=round(time.perf_counter()-t,1); rows.append(row); print(row,flush=True)
for i,text in enumerate(ambiguous):
    for method in ('structured','agent'):
        t=time.perf_counter(); row=dict(case=f'A{i+1}',method=method,expected='clarification',status='',correct=False,exact_compile='',warnings='',error='')
        try:
            r=(run_structured if method=='structured' else run_agent)(text,today=TODAY)
            row['status']='clarification' if r.get('clarification') or not r['plan'] else r['plan']['status']; row['correct']=row['status']=='clarification'
        except Exception as e: row['error']=str(e)[:200]
        row['seconds']=round(time.perf_counter()-t,1); rows.append(row); print(row,flush=True)
with (Path(__file__).parent/'live_results.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
for method in ('direct','structured','agent'):
    sub=[r for r in rows if r['method']==method]
    print(f"{method}: {sum(r['correct'] for r in sub)}/{len(sub)} correct, mean {sum(r['seconds'] for r in sub)/len(sub):.1f} s")
