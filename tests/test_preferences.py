import json
import pytest
from llm_parser import WARDROBE
from preferences import Preferences, extract_rules, extract_llm, CLIP
from store import Store

IDX={x['id']:x for x in WARDROBE}
OUTFIT={'day':'Monday','top':'top_03','bottom':'pants_03','shoes':'shoes_03','jacket':'jacket_03'}
ITEMS=[IDX[OUTFIT[c]] for c in ('top','bottom','shoes','jacket')]


@pytest.mark.parametrize('text,feature,sign',[
    ("I don't like this colour combination.",'colour_pair:blue|cream',-1),
    ("I don't want to wear this jacket again.",'item:jacket_03',-1),
    ('I prefer neutral colours.','class:neutral',1),
    ("Je n'aime pas cette veste.",'item:jacket_03',-1),
    ("J'adore ces chaussures.",'item:shoes_03',1),
    ('No more olive please.','colour:olive',-1),
    ('Je préfère les couleurs neutres.','class:neutral',1)])
def test_rule_extraction(text, feature, sign):
    ops,_=extract_rules(text,ITEMS,WARDROBE)
    assert any(f==feature and v*sign>0 for f,v in ops)


def test_never_again_is_only_pending_until_confirmed():
    p=Preferences()
    out=p.add_feedback(OUTFIT,'reject',"I don't want to wear this jacket again.",WARDROBE)
    assert out['pending']==['jacket_03'] and p.pending==['jacket_03']
    assert p.hard_exclusions==[]                  # subjective feedback never changes hard constraints by itself
    assert p.item_score(IDX['jacket_03'])<0       # ...but it is a soft penalty right away
    p.confirm_exclusion('jacket_03')
    assert p.hard_exclusions==['jacket_03'] and p.pending==[]


def test_verdict_without_text_and_clipping():
    p=Preferences()
    p.add_feedback(OUTFIT,'accept','',WARDROBE)
    assert p.pair_score(IDX['top_03'],IDX['pants_03'])>0
    for _ in range(10): p.update([('colour:navy',-1.0)])
    assert p.weights['colour:navy']==-CLIP


def test_llm_extractor_is_validated():
    fake=lambda m,s: json.dumps({'preferences':[{'kind':'garment','target':'jacket_99','sentiment':'dislike','permanent':True},
                                                {'kind':'colour','target':'olive','sentiment':'dislike','permanent':False},
                                                {'kind':'colour_combination','target':'navy+black','sentiment':'dislike','permanent':False}]})
    ops,permanent=extract_llm('whatever',ITEMS,WARDROBE,client=fake)
    assert ('colour:olive',-1.0) in ops and ('colour_pair:black|navy',-1.0) in ops
    assert permanent==[] and not any(f.startswith('item:') for f,_ in ops)   # unknown garment discarded


def test_llm_used_only_when_rules_find_nothing():
    used=[]
    def extractor(text, items, wardrobe): used.append(text); return [('colour:white',-1.0)],[]
    p=Preferences()
    p.add_feedback(OUTFIT,'reject','I prefer neutral colours.',WARDROBE,llm_extractor=extractor)
    p.add_feedback(OUTFIT,'reject','meh, not my vibe',WARDROBE,llm_extractor=extractor)
    assert used==['meh, not my vibe'] and p.feedback[-1]['extraction']=='llm'


def test_persistence(tmp_path):
    s=Store(tmp_path); p=s.preferences()
    p.add_feedback(OUTFIT,'reject','No more olive please.',WARDROBE); s.save_preferences(p)
    again=s.preferences()
    assert again.weights==p.weights and len(again.feedback)==1
    assert again.describe(WARDROBE)[0]['text'].startswith('avoids')


def test_sentiment_is_per_clause():
    """Regression found by the persona experiment: 'too' must not flip the preference for neutrals."""
    from preferences import extract_rules
    ops, _ = extract_rules('Too bright for me, I prefer neutral colours.', [], [])
    w = {}
    for f, d in ops: w[f] = w.get(f, 0) + d
    assert w['class:colourful'] < 0 and w['class:neutral'] > 0
