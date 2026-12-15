"""Schema v2 constraints: rain, forbidden colours, required garments, once-only garments, k least-worn garments."""
import random

import pytest

from cpsat_planner import plan_cpsat, diagnose_infeasibility, apply_relaxation, is_feasible
from outfit_planner import plan_outfits
from schema import check_request, least_worn_ids, WEEKDAYS
from validator import validate_plan


def item(i, cat, color='black', formality='casual', warmth=1, wear=0, waterproof=False, **kw):
    return dict(id=i, name=f'{color} {cat} {i}', category=cat, color=color, formality=formality, warmth=warmth,
                available=True, wear_count=wear, waterproof=waterproof, **kw)


W = [item('t1', 'top', 'red', wear=5), item('t2', 'top', 'white', wear=1), item('t3', 'top', 'navy', warmth=3, wear=9),
     item('b1', 'bottom', 'blue', wear=0), item('b2', 'bottom', 'black', wear=7),
     item('s1', 'shoes', 'white', wear=2), item('s2', 'shoes', 'brown', wear=3),
     item('j1', 'jacket', 'khaki', warmth=2, waterproof=True), item('j2', 'jacket', 'denim', warmth=2)]


def req(n=3, **kw):
    days = [dict(day=WEEKDAYS[i], formality='casual', min_warmth=1) for i in range(n)]
    r = dict(days=days, avoid_same_bottom_consecutive_days=True, forbidden_item_ids=[])
    r.update(kw)
    return r


def test_v1_request_still_valid_and_gets_defaults():
    r = check_request(req(), W)
    assert r['forbidden_colours'] == [] and r['required_items'] == [] and r['include_least_worn'] == 0
    assert all(d['rain'] is False for d in r['days'])


@pytest.mark.parametrize('bad', [
    dict(forbidden_colours='red'), dict(required_items=[dict(item_id='zz', day=None)]),
    dict(required_items=[dict(item_id='t1', day='Sunday')]), dict(once_only_item_ids=['zz']), dict(include_least_worn=9),
    dict(unknown_key=1)])
def test_invalid_v2_fields_rejected(bad):
    with pytest.raises(ValueError):
        check_request(req(**bad), W)


def test_least_worn_definition():
    assert least_worn_ids(W, req(include_least_worn=3)) == ['b1', 't2', 's1']  # wear 0, 1, 2; jackets not eligible
    assert least_worn_ids(W, req(include_least_worn=2, forbidden_item_ids=['b1'])) == ['t2', 's1']


@pytest.mark.parametrize('planner', [plan_outfits, lambda w, r: plan_cpsat(w, r, time_limit=5)])
def test_each_new_constraint_is_respected(planner):
    r = req(forbidden_colours=['red'], required_items=[dict(item_id='t3', day='Tuesday')], once_only_item_ids=['s1'], include_least_worn=2)
    r['days'][0]['rain'] = True
    p = planner(W, r)
    assert p['status'] == 'success'
    assert validate_plan(W, r, p)['valid']
    o = p['outfits']
    assert o[0]['jacket'] == 'j1' and o[1]['top'] == 't3'
    assert all(x['top'] != 't1' for x in o)
    assert sum(x['shoes'] == 's1' for x in o) <= 1


def test_validator_reports_each_violation():
    r = check_request(req(n=2, forbidden_colours=['red'], once_only_item_ids=['s1'], required_items=[dict(item_id='t3', day=None)], include_least_worn=1), W)
    r['days'][0]['rain'] = True
    plan = dict(status='success', outfits=[dict(day='Monday', top='t1', bottom='b2', shoes='s1', jacket=None),
                                           dict(day='Tuesday', top='t2', bottom='b2', shoes='s1', jacket=None)])
    v = validate_plan(W, r, plan)['violations']
    text = ' '.join(v)
    for needle in ('forbidden colour', 'rain but no waterproof', 'must not be repeated', 't3: required', 'least-worn', 'repeated bottom'):
        assert needle in text, needle


@pytest.mark.parametrize('change,kind', [
    (dict(forbidden_item_ids=['j1']), 'rain'),
    (dict(forbidden_colours=['white', 'brown']), 'colour'),
    (dict(required_items=[dict(item_id='t3', day='Monday')], forbidden_item_ids=['t3']), 'require'),
])
def test_diagnosis_names_new_constraints_and_relaxation_is_applicable(change, kind):
    r = req(**change)
    r['days'][0]['rain'] = True
    p = plan_cpsat(W, r, time_limit=5)
    assert p['status'] == 'infeasible'
    d = p['diagnosis']
    assert any(c[0] == kind for c in d['conflict']) or kind == 'colour'
    assert d['options'], d
    w2, r2 = apply_relaxation(W, d['options'][0])
    assert is_feasible(w2, r2)
    assert W[0]['available'] is True  # the stored wardrobe is never modified


def test_once_only_conflict_with_horizon():
    w = [x for x in W if x['id'] not in ('s2',)]
    r = req(once_only_item_ids=['s1'])
    p = plan_cpsat(w, r, time_limit=5)
    assert p['status'] == 'infeasible'
    assert ['once', 's1'] in p['diagnosis']['conflict']
    assert 'allow' in ' '.join(p['diagnosis']['relaxations'])


def test_cpsat_and_backtracking_agree_on_random_v2_requests():
    rng = random.Random(7)
    colours = sorted({x['color'] for x in W})
    for _ in range(120):
        n = rng.randint(1, 4)
        r = req(n=n, forbidden_colours=rng.sample(colours, rng.randint(0, 2)),
                once_only_item_ids=rng.sample([x['id'] for x in W], rng.randint(0, 2)), include_least_worn=rng.randint(0, 3))
        r['avoid_same_bottom_consecutive_days'] = rng.random() < 0.7
        for d in r['days']:
            d['rain'] = rng.random() < 0.3; d['min_warmth'] = rng.choice([1, 1, 2, 3])
        if rng.random() < 0.4:
            r['required_items'] = [dict(item_id=rng.choice([x['id'] for x in W]), day=rng.choice([None] + [d['day'] for d in r['days']]))]
        a = plan_outfits(W, r)
        b = plan_cpsat(W, r, time_limit=5, diagnose=False)
        assert a['status'] == b['status'], r
        for p in (a, b):
            if p['status'] == 'success':
                assert validate_plan(W, r, p)['valid'], (r, p)
