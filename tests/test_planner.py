import copy,pytest
from llm_parser import WARDROBE
from examples import request,EXAMPLES
from outfit_planner import plan_outfits
from validator import validate_plan
@pytest.mark.parametrize('name',list(EXAMPLES))
def test_examples(name):
 r=EXAMPLES[name][1]; p=plan_outfits(WARDROBE,r)
 if name=='No shoes available': assert p['status']=='infeasible'
 else: assert validate_plan(WARDROBE,r,p)['valid']
def test_repeat():
 r=request(); p=plan_outfits(WARDROBE,r); p['outfits'][1]['bottom']=p['outfits'][0]['bottom']; assert not validate_plan(WARDROBE,r,p)['valid']
def test_unknown():
 r=request(); p=plan_outfits(WARDROBE,r); p['outfits'][0]['top']='fake'; assert not validate_plan(WARDROBE,r,p)['valid']
def test_unavailable():
 w=copy.deepcopy(WARDROBE)
 for x in w:
  if x['category']=='shoes': x['available']=False
 assert plan_outfits(w,request())['status']=='infeasible'
def test_bad_request():
 with pytest.raises(ValueError): plan_outfits(WARDROBE,{})
