import json
from agent import run_agent
from examples import request

def test_agent_tools():
    seq=[('get_wardrobe',{}),('plan_outfits',{'request':request()}),('validate_plan',{})]
    def mock(messages,tools):
        if not seq: return {'role':'assistant','content':'Done'}
        name,args=seq.pop(0)
        return {'role':'assistant','content':None,'tool_calls':[{'id':name,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
    result=run_agent('test',client=mock)
    assert result['verification']['valid'] and len(result['trace'])==3

def test_structured_retry():
    from agent import run_structured
    outputs=iter(['{"request": {"days": []}, "error": ""}',json.dumps({'request':request(),'error':''})])
    result=run_structured('three casual outfits',client=lambda m,s: next(outputs))
    assert result['verification']['valid']

def test_structured_rejects_invalid():
    from agent import run_structured
    result=run_structured('test',client=lambda m,s: '{}')
    assert result['plan'] is None
