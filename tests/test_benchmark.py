import datetime as dt, json
from collections import Counter
import pytest
import llm
from horizon import normalize_horizon, stated_days
from benchmark.generate import generate
from benchmark import metrics, systems
from guard import precheck


@pytest.fixture(scope='module')
def bench():
    return generate()


def test_generator_reproducible_and_balanced(bench):
    wardrobes,requests=bench
    w2,r2=generate()
    assert json.dumps(requests)==json.dumps(r2) and json.dumps(wardrobes)==json.dumps(w2)
    assert sorted(len(w) for w in wardrobes.values())==[30,35,40,45,50]
    assert len(requests)==150 and Counter(r['horizon'] for r in requests)=={1:50,3:50,7:50}
    assert set(Counter(r['complexity'] for r in requests))=={'L1','L2','L3'}
    assert 'infeasible' in {r['expected_status'] for r in requests}
    assert all(precheck(r['text']) is None for r in requests)   # benchmark requests are all plannable


def test_gold_days_match_text_horizon(bench):
    _,requests=bench
    for r in requests:
        assert len(r['gold_request']['days'])==r['horizon']


def test_metrics_basics():
    assert metrics.gini([1,1,1,1])==0 and metrics.gini([0,0,0,4])>0.7
    assert metrics.prf({1,2},{2,3})==(0.5,0.5,0.5)
    lo,hi=metrics.wilson(8,10); assert 0.4<lo<0.8<hi<1
    lo,hi=metrics.bootstrap_ci([1,2,3,4,5]); assert lo<3<hi
    assert metrics.spearman([1,2,3,4],[10,20,30,40])==pytest.approx(1.0)


def test_check_plan_counts_violations_and_invented(bench):
    wardrobes,requests=bench
    item=next(r for r in requests if r['expected_status']=='success' and r['horizon']==3)
    w=wardrobes[item['wardrobe_id']]
    good=systems.s3_solver_rules(item,w)
    checks,invented,_=metrics.check_plan(item,w,good['outfits'])
    assert all(ok==tot for ok,tot in checks.values()) and invented==[]
    bad=[dict(o,top='made_up_top') for o in good['outfits']]
    checks,invented,_=metrics.check_plan(item,w,bad)
    assert invented==['made_up_top'] and checks['complete'][0]==0


def test_s0_s3_on_benchmark_sample(bench):
    wardrobes,requests=bench
    for item in requests[::15]:
        w=wardrobes[item['wardrobe_id']]
        for s in ('S0','S3'):
            res=systems.run(s,item,w)
            row=metrics.evaluate_result(item,w,res)
            assert row['correct'], (s,item['id'],res.get('message'))
            assert res['usage']['calls']==0


def _fake_llm(gold, wardrobe):
    """Plays a perfect LLM for every prompt type, recording usage like the real client."""
    def chat_json(messages, schema=None, model=None, temperature=0):
        llm.record(100,10,0.01)
        props=set((schema or {}).get('properties',{}))
        if props=={'days'}: return json.dumps({'days':[d['day'] for d in gold['days']]})
        if props=={'request','error'}: return json.dumps({'request':gold,'error':''})
        if 'top' in props:
            day=next(d for d in gold['days'] if d['day'] in messages[1]['content'].split('Choose the outfit for ')[1][:12])
            from cpsat_planner import plan_cpsat
            p=plan_cpsat(wardrobe,{**gold,'days':[day],'avoid_same_bottom_consecutive_days':False})
            return json.dumps({**{k:p['outfits'][0][k] for k in ('top','bottom','shoes','jacket')},'impossible':False})
        raise AssertionError(props)
    return chat_json


def test_llm_systems_with_mocked_model(bench, monkeypatch):
    wardrobes,requests=bench
    item=next(r for r in requests if r['horizon']==1 and r['complexity']=='L3' and r['expected_status']=='success')
    w=wardrobes[item['wardrobe_id']]
    gold={**item['gold_compiled']}
    monkeypatch.setattr(llm,'chat_json',_fake_llm(item['gold_request'],w))
    from compatibility import rule_score
    for s in ('S1','S2','S4'):
        res=systems.run(s,item,w,compat=rule_score)
        row=metrics.evaluate_result(item,w,res)
        assert res['status']=='success', (s,res)
        assert row['hard_valid'] and res['usage']['calls']>=1 and res['usage']['prompt_tokens']>=100
        if s in ('S2','S4'): assert row['compile_r']>0


def test_horizon_resolution():
    today=dt.date(2026,11,30)
    mk=lambda *names:{'days':[{'day':d,'formality':'casual','min_warmth':None} for d in names],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    r,ch=normalize_horizon('Plan three outfits: Tuesday interview.',mk('Tuesday'),today)
    assert ch and [d['day'] for d in r['days']]==['Monday','Tuesday','Wednesday']
    r,ch=normalize_horizon('Five outfits starting tomorrow.',mk('Monday'),today)
    assert [d['day'] for d in r['days']]==['Tuesday','Wednesday','Thursday','Friday','Saturday']
    assert stated_days("I don't mind the same trousers two days in a row.") is None
    assert normalize_horizon('Friday only.',mk('Friday'),today)==(mk('Friday'),False)
