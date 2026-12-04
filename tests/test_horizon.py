import datetime as dt
from horizon import anchor_formality, normalize_horizon, stated_days

MON=dt.date(2026,11,30)


def plan(*days, form='casual'):
    return {'days':[dict(day=d,formality=form,min_warmth=None) for d in days],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}


def test_interview_day_becomes_formal():
    c,ch=anchor_formality('Plan Tuesday to Thursday. I have a job interview on Wednesday. It will be cool on Wednesday.',plan('Tuesday','Wednesday','Thursday'),MON)
    assert ch==['Wednesday'] and [d['formality'] for d in c['days']]==['casual','formal','casual']


def test_french_event():
    c,ch=anchor_formality("J'ai un entretien jeudi.",plan('Thursday'),MON)
    assert ch==['Thursday']


def test_never_downgrades_and_ignores_negation_and_ambiguous_clauses():
    assert anchor_formality('Casual on Monday.',plan('Monday',form='formal'),MON)[1]==[]
    assert anchor_formality('No meeting on Friday.',plan('Friday'),MON)[1]==[]
    assert anchor_formality('Interview Monday or Tuesday.',plan('Monday','Tuesday'),MON)[1]==[]


def test_day_not_in_plan_is_not_added():
    c,ch=anchor_formality('Wedding on Sunday.',plan('Monday'),MON)
    assert ch==[] and len(c['days'])==1


def test_stated_days_unchanged():
    assert stated_days('the whole week')==7 and stated_days('same trousers two days in a row') is None
