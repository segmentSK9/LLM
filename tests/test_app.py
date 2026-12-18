"""Interface tests for app.py with Streamlit's AppTest.

The weather service is replaced by a fake forecast (no network) and every test
uses its own data folder through REWEAR_DATA_DIR, so data/user/ is never touched.
"""
import datetime as dt
import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import weather
import agent

APP=str(Path(__file__).resolve().parent.parent/'app.py')
TODAY=dt.date.today()
TIMEOUT=60


def fake_geocode(city, opener=None):
    if city.strip().lower()=='atlantis': raise ValueError(f'City not found: {city}')
    return dict(name=city.strip().title(),country='France',latitude=48.85,longitude=2.35)


def fake_forecast(lat, lon, days, opener=None):
    """Cold days (feels 4 °C, warmth 3) starting today, rain 60% on the first one."""
    return [dict(date=(TODAY+dt.timedelta(days=i)).isoformat(),t_min=2.0,t_max=7.0,feels_like=4.0,
                 rain_probability=60 if i==0 else 10,min_warmth=3) for i in range(days)]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('REWEAR_DATA_DIR',str(tmp_path))
    monkeypatch.setattr(weather,'geocode',fake_geocode)
    monkeypatch.setattr(agent,'warm_up',lambda: False)
    monkeypatch.setattr(weather,'forecast',fake_forecast)
    st.cache_data.clear()
    at=AppTest.from_file(APP,default_timeout=TIMEOUT)
    at.data_dir=tmp_path
    yield at
    st.cache_data.clear()


def html_text(at):
    return '\n'.join(h.value for h in at.get('html'))


def labels(at):
    return [b.label for b in at.button]


def day_selects(at):
    return [s for s in at.selectbox if s.key and s.key.startswith('fm_')]


def test_loads_and_plans_on_open(app):
    at=app.run()
    assert not at.exception
    text=html_text(at)
    assert 'It feels like 4 °C in Paris' in text
    assert 'Take an umbrella' in text                      # rain 60% today
    assert 'Every outfit passed independent verification' in text
    key,plan,verification=at.session_state['week']
    assert plan['status']=='success' and verification['valid']
    assert len(plan['outfits'])==3                          # default horizon
    assert len(day_selects(at))==3
    assert 'I wore this today' in labels(at)


def test_cold_forecast_sets_warm_default(app):
    at=app.run()
    warmth=[s for s in at.selectbox if s.key and s.key.startswith('wm_')]
    assert warmth and all(s.value==3 for s in warmth)


def test_seven_days_give_seven_panels(app):
    at=app.run()
    at.slider[0].set_value(7).run()
    assert not at.exception
    assert len(day_selects(at))==7
    # Seven cold days with the default laundry limits (2 wears per top) cannot be covered:
    # the app must say so instead of showing outfits.
    assert at.session_state['week'][1]['status']=='infeasible'
    assert 'I wore this today' not in labels(at)
    at.toggle[0].set_value(False).run()                      # ignore laundry limits
    assert not at.exception
    plan=at.session_state['week'][1]
    assert plan['status']=='success' and len(plan['outfits'])==7
    assert 'Every outfit passed independent verification' in html_text(at)


def test_changing_dress_code_replans(app):
    at=app.run()
    before=at.session_state['week'][1]['outfits'][0]
    day_selects(at)[0].set_value('formal').run()
    assert not at.exception
    plan=at.session_state['week'][1]
    assert plan['status']=='success'
    after=plan['outfits'][0]
    assert after!=before
    garments={x['id']:x for x in json.loads((app.data_dir/'wardrobe.json').read_text(encoding='utf8'))}
    assert all(garments[after[c]]['formality']=='formal' for c in ('top','bottom','shoes'))


def test_record_today_keeps_plan(app):
    at=app.run()
    planned=at.session_state['week'][1]['outfits'][0]
    next(b for b in at.button if b.label=='I wore this today').click().run()
    assert not at.exception
    history=json.loads((app.data_dir/'history.json').read_text(encoding='utf8'))
    worn=[planned[c] for c in ('top','bottom','shoes','jacket') if planned.get(c)]
    assert history==[{'date':TODAY.isoformat(),'items':worn}]
    record=next(b for b in at.button if b.label=='Recorded for today')
    assert record.disabled
    assert at.session_state['week'][1]['outfits'][0]==planned   # the plan does not move


def test_excluding_all_shoes_is_infeasible(app):
    at=app.run()
    shoes=[o for o in at.multiselect[0].options]
    ids=[x['id'] for x in json.loads((app.data_dir/'wardrobe.json').read_text(encoding='utf8')) if x['category']=='shoes']
    at.multiselect[0].set_value(ids).run()
    assert not at.exception and shoes
    plan=at.session_state['week'][1]
    assert plan['status']=='infeasible'
    assert 'you left out' in html_text(at)                    # CP-SAT names the conflicting exclusions
    assert plan['diagnosis']['conflict']
    assert any('What would make it work' in m.value for m in at.markdown)
    assert 'I wore this today' not in labels(at)


def test_unknown_city_keeps_saved_city(app):
    at=app.run()
    at.text_input(key="city").set_value('Atlantis').run()
    assert not at.exception
    assert any('City not found: Atlantis' in e.value and 'Still showing Paris' in e.value for e in at.error)
    settings_file=app.data_dir/'settings.json'
    assert not settings_file.exists() or json.loads(settings_file.read_text(encoding='utf8'))['city']=='Paris'


def test_new_city_is_saved(app):
    at=app.run()
    at.text_input(key="city").set_value('Lyon').run()
    assert not at.exception
    assert json.loads((app.data_dir/'settings.json').read_text(encoding='utf8'))['city']=='Lyon'
    assert 'It feels like 4 °C in Lyon' in html_text(at)


def test_forecast_down_shows_retry(app, monkeypatch):
    def down(*a, **k): raise ValueError('Weather service unavailable: timeout')
    monkeypatch.setattr(weather,'forecast',down)
    at=app.run()
    assert not at.exception
    text=html_text(at)
    assert 'Could not load the forecast for Paris' in text
    assert 'No forecast right now' in text
    assert 'Retry' in labels(at)
    assert 'week' not in at.session_state


def test_other_tabs_render(app):
    at=app.run()
    text=html_text(at)
    assert 'Never worn' in text and 'How REWEAR plans an outfit' in text
    assert sum(1 for b in at.get('popover'))>=18             # one Edit per garment + Add a garment
    assert 'Nothing recorded yet' in text


def test_ambiguous_request_asks_for_clarification(app):
    at=app.run()
    area=next(t for t in at.text_area if t.key and t.key.startswith('request_'))
    area.set_value('Use my favourite outfit.').run()
    next(b for b in at.button if b.label=='Create my outfits').click().run()
    assert not at.exception
    q,m,r=at.session_state['result']
    assert r['clarification'] and r['plan'] is None
    assert 'Ambiguous reference' in html_text(at)+' '.join(m.value for m in at.markdown)


def test_feedback_needs_confirmation_before_hard_exclusion(app):
    at=app.run()
    shoes=at.session_state['week'][1]['outfits'][0]['shoes']
    date=TODAY.isoformat()
    at.radio(key='fbv_week_'+date).set_value('reject')
    at.text_input(key='fbt_week_'+date).set_value("I don't like these shoes, never again.")
    next(b for b in at.button if b.label=='Send feedback').click().run()
    assert not at.exception
    prefs=json.loads((app.data_dir/'preferences.json').read_text(encoding='utf8'))
    assert prefs['pending_exclusions']==[shoes] and prefs['hard_exclusions']==[]
    assert prefs['weights']['item:'+shoes]<0                       # soft penalty applied immediately
    at.button(key='confirm_'+shoes).click().run()
    assert not at.exception
    prefs=json.loads((app.data_dir/'preferences.json').read_text(encoding='utf8'))
    assert prefs['hard_exclusions']==[shoes]
    plan=at.session_state['week'][1]
    assert plan['status']=='success' and all(o['shoes']!=shoes for o in plan['outfits'])


def test_baseline_planner_still_available(app):
    at=app.run()
    at.radio(key='planner').set_value('backtracking').run()
    assert not at.exception
    assert at.session_state['week'][1]['status']=='success' and 'solver' not in at.session_state['week'][1]
    at.radio(key='planner').set_value('cpsat').run()
    assert at.session_state['week'][1]['solver']['status'] in ('OPTIMAL','FEASIBLE')
