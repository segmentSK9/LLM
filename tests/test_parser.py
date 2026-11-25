import pytest
from schema import check_request
from llm_parser import WARDROBE
from examples import request

def test_valid(): assert check_request(request(),WARDROBE)
@pytest.mark.parametrize('key,value',[('days',[]),('forbidden_item_ids',['fake']),('avoid_same_bottom_consecutive_days','true')])
def test_invalid(key,value):
 r=request(); r[key]=value
 with pytest.raises(ValueError): check_request(r,WARDROBE)
