import json
import pytest
from guard import precheck, grounding_warnings
from agent import run_structured, run_agent
from llm_parser import WARDROBE
from examples import request, EXAMPLES

AMBIGUOUS=json.load(open('evaluation/ambiguous_requests.json'))

@pytest.mark.parametrize('text',AMBIGUOUS+[
    'Mets ma tenue préférée demain.','Plan 10 outfits.','Plan my outfits for the next two weeks.',
    'Something matching for Friday.','Prévois des tenues pour la neige mardi.','Habille-moi correctement.'])
def test_precheck_refuses(text):
    assert precheck(text)

@pytest.mark.parametrize('text',[e[0] for e in EXAMPLES.values()]+[
    'Friday only, casual.','Five casual outfits starting tomorrow.','Tuesday interview, Wednesday 5 degrees.',
    'Plan 7 days.','Dress appropriately for my interview on Tuesday.','Entretien mardi, mercredi froid.',
    'Monday formal, Tuesday casual.','Three casual outfits, it is cool on Wednesday.','Prévois des tenues pour la pluie mardi.'])
def test_precheck_accepts(text):
    assert precheck(text) is None

def test_refused_request_never_calls_llm():
    def boom(*a): raise AssertionError('LLM called')
    for run in (run_structured, run_agent):
        r=run('Use my favourite outfit.',client=boom)
        assert r['clarification'] and r['plan'] is None and r['request'] is None

def test_llm_error_is_a_clarification():
    r=run_structured('Plan Monday.',client=lambda m,s: json.dumps({'request':None,'error':'Which occasion?'}))
    assert r['clarification'] and r['answer']=='Which occasion?'

def test_grounded_request_has_no_warnings():
    r=request(formal=(1,),cold=(2,))
    assert grounding_warnings('Tuesday interview, Wednesday cold, no repeated trousers.',r,['default','default','user'],WARDROBE)==[]

def test_invented_constraints_are_flagged():
    r=request(formal=(0,1,2),cold=(1,),forbidden=['pants_03'],repeat=False)
    w=grounding_warnings('Plan Monday to Wednesday.',r,['forecast','user','forecast'],WARDROBE)
    assert len(w)==4

def test_unrequested_day_count_flagged():
    r=request()
    r['days']=r['days'][:1]
    assert grounding_warnings('Something nice please.',r,['default'],WARDROBE)

def test_structured_reports_warnings():
    out=json.dumps({'request':request(formal=(0,)),'error':''})
    r=run_structured('Plan Monday to Wednesday.',client=lambda m,s: out)
    assert r['verification']['valid'] and r['warnings'] and 'Check before using it' in r['answer']
