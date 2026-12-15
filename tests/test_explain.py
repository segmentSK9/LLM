import json
from cpsat_planner import plan_cpsat
from explain import explain_infeasibility
from test_constraints_v2 import W, req


def diagnosis():
    r = req(forbidden_item_ids=['j1']); r['days'][0]['rain'] = True
    return plan_cpsat(W, r, time_limit=2)['diagnosis']


def fake(text):
    return lambda messages, schema: json.dumps({'explanation': text})


def test_grounded_llm_text_is_used():
    d = diagnosis()
    e = explain_infeasibility(d, W, client=fake('Monday is rainy and your only waterproof jacket is left out. Allowing it again would work; nothing changes until you choose.'))
    assert e['source'] == 'llm'


def test_invented_garment_or_applied_change_falls_back_to_template():
    d = diagnosis()
    e = explain_infeasibility(d, W, client=fake('I suggest your red top t1 with the denim jacket j2.'))  # garment not in the diagnosis
    assert e['source'].startswith('template') and e['text'] == d['explanation']
    e = explain_infeasibility(d, W, client=fake('I have removed the exclusion, so the plan works now.'))
    assert e['source'].startswith('template')


def test_llm_failure_falls_back():
    def boom(m, s): raise RuntimeError('server down')
    assert explain_infeasibility(diagnosis(), W, client=boom)['source'] == 'template'
