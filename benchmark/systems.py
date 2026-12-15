"""The experimental systems compared on WARDROBE-PLAN. Every system receives the same inputs:
the request text, the wardrobe, the request's "today" and its 7-day forecast.

S0  oracle baseline: gold constraints + the original backtracking planner (no LLM, no aesthetics)
S1  LLM-only: the LLM decides the days, then picks one outfit per day, day by day
S2  LLM + verifier feedback: the LLM compiles constraints (same compiler as S4), plans day by day,
    and the independent validator's violations are sent back for up to `rounds` repair rounds
S3  no LLM: hand-written rule compiler (rule_compiler.py) + forecast + CP-SAT + rule-based colour harmony
S3o oracle: gold constraints + CP-SAT + rule-based colour harmony (upper bound of S3 with a perfect parser)
S4  REWEAR: precheck, LLM constraint compilation, forecast, CP-SAT with LLM compatibility scores
The LLM systems use the model given to run() (same prompts for every model).

Each run returns a dict: status (success | infeasible | clarification | error), outfits, compiled
request (or None), warmth_sources, usage (calls, prompt/completion tokens, LLM seconds), seconds.
"""
import datetime as dt, json, time
import llm
from schema import WEEKDAYS
from validator import validate_plan
from outfit_planner import plan_outfits
from cpsat_planner import plan_cpsat
from compatibility import rule_score
from schema import least_worn_ids

RULES=('Rules: an outfit is exactly one top, one bottom and one pair of shoes, plus an optional jacket. Use only garment IDs from the wardrobe '
       'that are available and have wears left. Every garment of a day must have that day\'s dress code (casual or formal; an interview, '
       'meeting, wedding, ceremony, conference, presentation or office day is formal, otherwise casual). Warmth: an outfit\'s warmth is the '
       'maximum warmth of its top and jacket; a feels-like temperature >= 18 C needs 1, 10-17 C needs 2, < 10 C needs 3; a temperature '
       'stated by the user overrides the forecast. On a day the user says it rains, wear a waterproof jacket. Never use a garment or a colour '
       'the user excludes. Wear the garments the user asks for (on the day given, if any). A garment the user does not want to repeat is worn '
       'at most once. If the user asks for their k least-worn garments, wear the k tops, bottoms or shoes with the lowest wear count at least once. '
       'Unless the user allows it, do not wear the same bottom on two consecutive days. A garment with N wears left can be used at most N times in the whole plan.')
OUTFIT_SCHEMA={'type':'object','properties':{'top':{'type':'string'},'bottom':{'type':'string'},'shoes':{'type':'string'},
               'jacket':{'anyOf':[{'type':'string'},{'type':'null'}]},'impossible':{'type':'boolean'}},
               'required':['top','bottom','shoes','jacket','impossible'],'additionalProperties':False}
DAYS_SCHEMA={'type':'object','properties':{'days':{'type':'array','items':{'type':'string','enum':WEEKDAYS},'minItems':1,'maxItems':7}},'required':['days'],'additionalProperties':False}


def wardrobe_table(wardrobe):
    rows=['id | name | category | colour | dress code | warmth | waterproof | available | wears left | times worn before']
    for x in wardrobe:
        rw=x.get('remaining_wears'); rows.append(f"{x['id']} | {x['name']} | {x['category']} | {x['color']} | {x['formality']} | {x['warmth']} | {'yes' if x.get('waterproof') else 'no'} | {'yes' if x['available'] else 'no'} | {'unlimited' if rw is None else rw} | {x.get('wear_count',0)}")
    return '\n'.join(rows)


def _today_line(today): return f'Today is {WEEKDAYS[today.weekday()]} {today.isoformat()}.'


def _forecast_for(day_name, today, forecast):
    from weather import day_dates
    date=day_dates([day_name],today)[0].isoformat()
    return next((f for f in forecast if f['date']==date),None),date


def _clean(o, day):
    o={k:(o.get(k) or None) for k in ('top','bottom','shoes','jacket')}
    if isinstance(o['jacket'],str) and o['jacket'].strip().lower() in ('','none','null'): o['jacket']=None
    return dict(day=day,**o)


def _llm_day(text, wardrobe, today, forecast, day, previous, constraints=None, feedback=None):
    f,date=_forecast_for(day,today,forecast)
    weather=f"forecast feels like {f['feels_like']} C" if f else 'no forecast'
    # The wardrobe comes first: it is identical across the days of a request, so Ollama reuses its prompt cache.
    user=('Wardrobe:\n'+wardrobe_table(wardrobe)+f'\n\nUser request: {text}\n{_today_line(today)}\nChoose the outfit for {day} {date} ({weather}).\n'
          +(f'Constraints for this day: {constraints}\n' if constraints else '')
          +('Outfits already chosen for the other days: '+json.dumps(previous)+'\n' if previous else '')
          +(f'Your previous answer for this day broke these rules: {feedback}. Fix them.\n' if feedback else '')
          +'Set impossible to true only if no outfit can satisfy the rules.')
    raw=llm.chat_json([{'role':'system','content':'You are a careful wardrobe planner. '+RULES},{'role':'user','content':user}],OUTFIT_SCHEMA)
    data=json.loads(raw)
    return data.get('impossible') is True,_clean(data,day)


def s1_llm_only(item, wardrobe):
    today=dt.date.fromisoformat(item['today'])
    raw=llm.chat_json([{'role':'system','content':'List the consecutive weekdays the user wants outfits for, in calendar order. If no days or number are given, plan 3 days starting today.'},
                       {'role':'user','content':_today_line(today)+'\nRequest: '+item['text']}],DAYS_SCHEMA)
    days=json.loads(raw)['days']
    outfits=[]
    for day in days:
        impossible,o=_llm_day(item['text'],wardrobe,today,item['forecast'],day,outfits)
        if impossible: return dict(status='infeasible',outfits=[])
        outfits.append(o)
    return dict(status='success',outfits=outfits,llm_days=days)


def _compile(item, wardrobe):
    """The REWEAR structured compiler (precheck + LLM + forecast), shared by S2 and S4. Returns the agent result."""
    from agent import run_structured
    return run_structured(item['text'],wardrobe,today=dt.date.fromisoformat(item['today']),forecast_days=item['forecast'],
                          planner=lambda w,r: dict(status='skipped',outfits=[],message=''))


def _compiled_fields(r):
    return dict(compiled=r['request'],warmth_sources=r.get('warmth_sources'),clarification=r.get('clarification',False),warnings=r.get('warnings',[]))


def s2_llm_verifier(item, wardrobe, rounds=2):
    r=_compile(item,wardrobe)
    if r['request'] is None: return dict(status='clarification' if r.get('clarification') else 'error',outfits=[],answer=r['answer'],**_compiled_fields(r))
    request=r['request']; today=dt.date.fromisoformat(item['today'])
    least=least_worn_ids(wardrobe,request)
    def describe(d):
        req=[q['item_id'] for q in request['required_items'] if q['day']==d['day']]
        anywhere=[q['item_id'] for q in request['required_items'] if q['day'] is None]+least
        return (f"dress code {d['formality']}, warmth at least {d['min_warmth']}, "+('rain: a waterproof jacket is required, ' if d.get('rain') else '')
                +f"excluded IDs {request['forbidden_item_ids'] or 'none'}, excluded colours {request['forbidden_colours'] or 'none'}, "
                +(f"must wear {req} today, " if req else '')+(f"these IDs must be worn on at least one day of the plan: {anywhere}, " if anywhere else '')
                +(f"wear at most once in the whole plan: {request['once_only_item_ids']}, " if request['once_only_item_ids'] else '')
                +('no same bottom as the previous day' if request['avoid_same_bottom_consecutive_days'] else 'bottom repeats allowed'))
    outfits=[]
    for d in request['days']:
        impossible,o=_llm_day(item['text'],wardrobe,today,item['forecast'],d['day'],outfits,describe(d))
        if impossible: return dict(status='infeasible',outfits=[],**_compiled_fields(r))
        outfits.append(o)
    repairs=0
    for _ in range(rounds):
        v=validate_plan(wardrobe,request,dict(status='success',outfits=outfits))
        if v['valid']: break
        bad={d['day'] for d in request['days'] if any(msg.startswith(d['day']+':') for msg in v['violations'])}
        global_msgs=[m for m in v['violations'] if not any(m.startswith(d['day']+':') for d in request['days'])]
        if global_msgs: bad|={d['day'] for d in request['days']}  # wear-limit violations concern the whole plan
        for i,d in enumerate(request['days']):
            if d['day'] not in bad: continue
            msgs='; '.join(m for m in v['violations'] if m.startswith(d['day']+':') or m in global_msgs)
            _,outfits[i]=_llm_day(item['text'],wardrobe,today,item['forecast'],d['day'],outfits[:i]+outfits[i+1:],describe(d),feedback=msgs)
            repairs+=1
    return dict(status='success',outfits=outfits,repairs=repairs,**_compiled_fields(r))


def s3o_solver_gold(item, wardrobe):
    p=plan_cpsat(wardrobe,item['gold_request'],compat=rule_score)
    return dict(status=p['status'],outfits=p['outfits'],message=p['message'],compiled=item['gold_request'],solver=p.get('solver'),diagnosis=p.get('diagnosis'))


def s3_solver_rules(item, wardrobe):
    from rule_compiler import compile_rules
    from agent import compile_request
    today=dt.date.fromisoformat(item['today'])
    try: compiled=compile_rules(item['text'],wardrobe,today)
    except ValueError as e: return dict(status='clarification',outfits=[],answer=str(e),compiled=None)
    try: request,sources=compile_request(compiled,wardrobe,today,item['forecast'])
    except ValueError as e: return dict(status='error',outfits=[],error=f'invalid compiled request: {e}',compiled=None)
    p=plan_cpsat(wardrobe,request,compat=rule_score)
    return dict(status=p['status'],outfits=p['outfits'],message=p['message'],compiled=request,warmth_sources=sources,solver=p.get('solver'),diagnosis=p.get('diagnosis'))


def s0_backtracking(item, wardrobe):
    p=plan_outfits(wardrobe,item['gold_request'])
    return dict(status=p['status'],outfits=p['outfits'],message=p['message'],compiled=item['gold_request'])


def s4_rewear(item, wardrobe, compat):
    from agent import run_structured
    r=run_structured(item['text'],wardrobe,today=dt.date.fromisoformat(item['today']),forecast_days=item['forecast'],
                     planner=lambda w,req: plan_cpsat(w,req,compat=compat))
    if r['request'] is None: return dict(status='clarification' if r.get('clarification') else 'error',outfits=[],answer=r['answer'],**_compiled_fields(r))
    p=r['plan']
    return dict(status=p['status'],outfits=p['outfits'],message=p.get('message',''),solver=p.get('solver'),diagnosis=p.get('diagnosis'),**_compiled_fields(r))


SYSTEMS={'S0':s0_backtracking,'S1':s1_llm_only,'S2':s2_llm_verifier,'S3':s3_solver_rules,'S3o':s3o_solver_gold,'S4':s4_rewear}
USES_LLM={'S0':False,'S1':True,'S2':True,'S3':False,'S3o':False,'S4':True}
USES_TEXT={'S0':False,'S1':True,'S2':True,'S3':True,'S3o':False,'S4':True}


def run_key(system, model=None, text_field='text'):
    """Name of a run: system, @model for LLM systems, ~para for the paraphrased requests."""
    key=system+(f'@{model}' if USES_LLM[system] and model else '')
    return key+('~para' if text_field!='text' and USES_TEXT[system] else '')


def run(system, item, wardrobe, compat=None, model=None, text_field='text'):
    """Run one system on one benchmark item with usage accounting; exceptions become status=error.

    model: server model name for the LLM systems (None = LLM_MODEL from .env); text_field: 'text' or 'text_paraphrase'.
    """
    item=dict(item,text=item[text_field])
    started=time.perf_counter()
    with llm.meter() as usage, llm.use_model(model):
        try:
            out=SYSTEMS[system](item,wardrobe,compat) if system=='S4' else SYSTEMS[system](item,wardrobe)
        except Exception as e:
            out=dict(status='error',outfits=[],error=f'{type(e).__name__}: {e}'[:300])
    out.update(system=system,model=(model or llm.settings()['model']) if USES_LLM[system] else '',text_field=text_field,
               request_id=item['id'],seconds=round(time.perf_counter()-started,3),usage=usage.dict())
    return out
