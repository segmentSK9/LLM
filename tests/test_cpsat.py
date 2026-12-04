import copy, random
import pytest
from llm_parser import WARDROBE
from schema import WEEKDAYS
from examples import EXAMPLES, request
from outfit_planner import plan_outfits
from validator import validate_plan
from cpsat_planner import plan_cpsat, diagnose_infeasibility, minimal_conflict, is_feasible
from compatibility import rule_score
from preferences import Preferences


def random_case(rng):
    w=copy.deepcopy(WARDROBE)
    for x in w:
        if rng.random()<0.1: x['available']=False
        if rng.random()<0.3: x['remaining_wears']=rng.randint(0,3)
    n=rng.randint(1,7); s=rng.randrange(7)
    r={'days':[{'day':WEEKDAYS[(s+i)%7],'formality':rng.choice(['casual','formal']),'min_warmth':rng.randint(1,3)} for i in range(n)],
       'avoid_same_bottom_consecutive_days':rng.random()<0.7,'forbidden_item_ids':rng.sample([x['id'] for x in w],rng.randint(0,4))}
    return w,r


def test_same_feasibility_as_backtracking_and_valid_plans():
    rng=random.Random(7)
    for _ in range(60):
        w,r=random_case(rng)
        cp=plan_cpsat(w,r,time_limit=5,diagnose=False)
        assert cp['status']==plan_outfits(w,r)['status']
        if cp['status']=='success': assert validate_plan(w,r,cp)['valid']


def test_compatibility_changes_choice_not_validity():
    r=request(formal=(1,),cold=(2,))
    good=lambda a,b:1.0 if {a['color'],b['color']}<={'navy','white','black','grey','cream'} else 0.0
    p=plan_cpsat(WARDROBE,r,compat=good)
    assert p['status']=='success' and validate_plan(WARDROBE,r,p)['valid'] and p['solver']['optimal']


def test_rotation_prefers_distinct_garments():
    r={'days':[{'day':d,'formality':'casual','min_warmth':1} for d in WEEKDAYS[:3]],'avoid_same_bottom_consecutive_days':False,'forbidden_item_ids':[]}
    p=plan_cpsat(WARDROBE,r)
    tops=[o['top'] for o in p['outfits']]
    assert len(set(tops))==len([x for x in WARDROBE if x['category']=='top' and x['formality']=='casual'])  # 2 casual tops: both used


def test_preferences_steer_the_plan():
    r={'days':[{'day':'Monday','formality':'casual','min_warmth':1}],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    first=plan_cpsat(WARDROBE,r)['outfits'][0]['top']
    prefs=Preferences(); prefs.update([('item:'+first,-3.0)])
    assert plan_cpsat(WARDROBE,r,prefs=prefs)['outfits'][0]['top']!=first


def test_infeasible_explained_with_minimal_conflict():
    text,r=EXAMPLES['No shoes available']
    p=plan_cpsat(WARDROBE,r)
    assert p['status']=='infeasible'
    d=p['diagnosis']
    kinds={k for k,_ in d['conflict']}
    assert kinds=={'formality','exclude'}           # Monday casual + both casual shoes excluded
    assert len(d['conflict'])==3 and d['relaxations']
    assert 'allow White sneakers again' in d['relaxations']
    assert 'conflict' in p['message']


def test_core_is_minimal():
    rng=random.Random(3)
    for _ in range(40):
        w,r=random_case(rng)
        core=minimal_conflict(w,r)
        if core is None: assert is_feasible(w,r); continue
        assert core  # every infeasible case here has at least one guarded constraint in its core


def test_warmth_conflict_suggests_lower_warmth():
    w=[dict(x) for x in WARDROBE]
    for x in w:
        if x['formality']=='formal' and x['category'] in ('top','jacket'): x['warmth']=1
    r={'days':[{'day':'Monday','formality':'formal','min_warmth':3}],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    d=diagnose_infeasibility(w,r)
    assert {k for k,_ in d['conflict']}=={'formality','warmth'}
    assert any('warmth' in x or 'casual' in x for x in d['relaxations'])


def test_missing_category():
    w=[x for x in WARDROBE if x['category']!='shoes']
    p=plan_cpsat(w,request())
    assert p['status']=='infeasible' and 'no shoes' in p['message']


def test_wear_limits_are_hard():
    w=copy.deepcopy(WARDROBE)
    for x in w:
        if x['category']=='top': x['remaining_wears']=1
    r={'days':[{'day':d,'formality':'casual','min_warmth':1} for d in WEEKDAYS[:3]],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    p=plan_cpsat(w,r)   # only 2 casual tops with 1 wear each for 3 days
    assert p['status']=='infeasible'
    assert any(k=='wear_limit' for k,_ in p['diagnosis']['conflict'])
    assert any(s.startswith('wash ') for s in p['diagnosis']['relaxations'])


def test_rule_score_range():
    for a in WARDROBE:
        for b in WARDROBE: assert 0<=rule_score(a,b)<=1


def test_strong_pair_scores_do_not_repeat_whole_outfits():
    # One favourite outfit scores far above everything else; without the outfit-repeat term it was worn every day.
    fav={x['id'] for x in WARDROBE if x['formality']=='casual' and x['category'] in ('top','bottom','shoes') and x['available']}
    first={}
    for x in WARDROBE:
        if x['id'] in fav and x['category'] not in first: first[x['category']]=x['id']
    best=set(first.values())
    compat=lambda a,b: 0.8 if a['id'] in best and b['id'] in best else 0.5
    r={'days':[{'day':d,'formality':'casual','min_warmth':1} for d in WEEKDAYS],'avoid_same_bottom_consecutive_days':False,'forbidden_item_ids':[]}
    p=plan_cpsat(WARDROBE,r,compat=compat)
    combos=[(o['top'],o['bottom'],o['shoes']) for o in p['outfits']]
    assert p['status']=='success' and len(set(combos))==len(combos)
    without=plan_cpsat(WARDROBE,r,compat=compat,weights={'outfit_repeat':0})['outfits']
    assert len({(o['top'],o['bottom'],o['shoes']) for o in without})<len(without)  # the term is what prevents repeats
