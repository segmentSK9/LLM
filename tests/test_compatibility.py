import json, re
from llm_parser import WARDROBE
from compatibility import CompatibilityMatrix, rule_score, signature


def fake_llm(calls):
    """Rates by colour: the anchor gets 5 with navy/white, else 3; records every prompt."""
    def client(messages, schema):
        calls.append(messages[1]['content'])
        labels=list(schema['properties'])
        lines=dict(re.findall(r'^(c\d+): (.*)$',messages[1]['content'],re.M))
        return json.dumps({l:5 if any(c in lines[l] for c in ('navy','white')) else 3 for l in labels})
    return client


def test_both_orders_rated_and_cached(tmp_path):
    calls=[]
    m=CompatibilityMatrix(tmp_path/'c.json',model='test',client=fake_llm(calls),chunk=3)
    pairs=m.pairs(WARDROBE)
    assert all(a['formality']==b['formality'] for a,b in pairs)
    n=m.build(WARDROBE)
    assert n==len(calls)>0 and m.coverage(WARDROBE)==1.0
    a,b=pairs[0]
    assert len(m.ratings_for(a,b))==2                       # anchor a / candidate b and the reverse
    assert 0<=m(a,b)<=1
    again=CompatibilityMatrix(tmp_path/'c.json',model='test',client=fake_llm(calls))
    assert again.missing(WARDROBE)==[] and again.build(WARDROBE)==0   # cache reused, no new call


def test_cache_key_is_attribute_based(tmp_path):
    m=CompatibilityMatrix(tmp_path/'c.json',model='test',client=fake_llm([]))
    m.build(WARDROBE)
    renamed=[dict(x,id='other_'+x['id']) for x in WARDROBE]   # same garments, other IDs (another wardrobe)
    assert m.missing(renamed)==[]


def test_scores_normalised_and_fallback(tmp_path):
    m=CompatibilityMatrix(tmp_path/'c.json',model='test',client=fake_llm([]),fallback=0.5)
    a,b=m.pairs(WARDROBE)[0]
    assert m.score(a,b) is None and m(a,b)==0.5 and m.misses==1
    m.ratings[m._key(a,b)]=dict(r=5,pos=0,k=2); m.ratings[m._key(b,a)]=dict(r=1,pos=1,k=2)
    assert m.score(a,b)==0.5                                # mean of 5 and 1 -> 3 -> (3-1)/4


def test_bias_report(tmp_path):
    m=CompatibilityMatrix(tmp_path/'c.json',model='test',client=fake_llm([]))
    m.build(WARDROBE)
    rep=m.bias_report(WARDROBE)
    assert rep['pairs_with_both_orders']==len(m.pairs(WARDROBE))
    assert 0<=rep['order_disagreement_rate']<=1


def test_invalid_ratings_ignored(tmp_path):
    m=CompatibilityMatrix(tmp_path/'c.json',model='test',client=lambda msgs,schema: json.dumps({l:9 for l in schema['properties']}))
    m.build(WARDROBE,max_calls=1)
    assert m.ratings=={}


def test_signature_ignores_id():
    x=WARDROBE[0]
    assert signature(x)==signature(dict(x,id='zzz'))
    assert rule_score({'color':'red'},{'color':'green'})<rule_score({'color':'navy'},{'color':'white'})
