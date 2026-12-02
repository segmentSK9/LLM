import copy, io, json
import pytest
from schema import check_request, WEEKDAYS
from llm_parser import WARDROBE
from outfit_planner import plan_outfits
from validator import validate_plan
from store import Store
from weather import warmth_level, forecast, geocode


def week(names, formal=(), cold=(), forbidden=(), repeat=True):
    return {'days':[{'day':d,'formality':'formal' if i in formal else 'casual','min_warmth':3 if i in cold else 1} for i,d in enumerate(names)],'avoid_same_bottom_consecutive_days':repeat,'forbidden_item_ids':list(forbidden)}


def with_capacity(limits):
    w=copy.deepcopy(WARDROBE)
    for x in w: x['remaining_wears']=limits.get(x['category'])
    return w

# ---------- schema ----------
@pytest.mark.parametrize('names',[['Friday'],WEEKDAYS,['Saturday','Sunday','Monday']])
def test_variable_horizon(names):
    assert check_request(week(names),WARDROBE)

@pytest.mark.parametrize('names',[['Monday','Wednesday'],WEEKDAYS+['Monday'],['Funday']])
def test_bad_horizon(names):
    with pytest.raises(ValueError): check_request(week(names),WARDROBE)

# ---------- planner / validator ----------
def test_seven_days_with_laundry_limits():
    w=with_capacity({'top':3,'bottom':4})  # 2 casual tops x 3 wears covers the 6 casual days
    r=week(WEEKDAYS,formal=(1,),cold=(4,))
    p=plan_outfits(w,r)
    assert plan_outfits(with_capacity({'top':2,'bottom':4}),r)['message'].startswith('No plan')  # 4 casual wears < 6 days
    assert p['status']=='success' and len(p['outfits'])==7
    assert validate_plan(w,r,p)['valid']

def test_capacity_makes_plan_infeasible():
    w=with_capacity({'top':1})
    r=week(WEEKDAYS)  # only 2 casual tops (top_03, top_04) for 7 casual days
    assert plan_outfits(w,r)['status']=='infeasible'

def test_dirty_items_are_skipped():
    w=with_capacity({})
    for x in w:
        if x['id']=='top_04': x['remaining_wears']=0
    p=plan_outfits(w,week(['Monday']))
    assert p['status']=='success' and p['outfits'][0]['top']!='top_04'

def test_validator_catches_overuse():
    w=with_capacity({'top':1})
    r=week(['Monday','Tuesday'],repeat=False)
    p={'status':'success','outfits':[{'day':d,'top':'top_04','bottom':'pants_04','shoes':'shoes_03','jacket':None} for d in ('Monday','Tuesday')]}
    v=validate_plan(w,r,p)
    assert not v['valid'] and any('wears left' in e for e in v['violations'])

def test_rotation_prefers_least_worn():
    w=copy.deepcopy(WARDROBE)
    for x in w: x['wear_count']=10 if x['id']=='top_04' else 0
    p=plan_outfits(w,week(['Monday']))
    assert p['outfits'][0]['top']!='top_04'

# ---------- store ----------
def test_store_crud_and_laundry(tmp_path):
    s=Store(tmp_path)
    assert len(s.wardrobe())==len(WARDROBE)
    item=s.add_item('Linen shirt','top','white','casual',1)
    assert item['id']=='top_06'
    s.update_item(item['id'],name='Linen shirt (blue)',color='blue')
    assert next(x for x in s.wardrobe() if x['id']=='top_06')['color']=='blue'
    with pytest.raises(ValueError): s.update_item(item['id'],category='bottom')
    with pytest.raises(ValueError): s.add_item('','top','white','casual',1)
    outfit={'top':'top_06','bottom':'pants_04','shoes':'shoes_03','jacket':None}
    s.record_worn('2026-11-25',outfit); s.record_worn('2026-11-25',outfit)  # same day twice = replace
    assert s.laundry()=={'top_06':1,'pants_04':1,'shoes_03':1} and len(s.history())==1
    eff={x['id']:x for x in s.effective_wardrobe()}
    assert eff['top_06']['remaining_wears']==1 and eff['shoes_03']['remaining_wears'] is None and eff['top_06']['wear_count']==1
    s.wash(['top_06']); assert 'top_06' not in s.laundry()
    s.wash(); assert s.laundry()=={}
    s.delete_item('top_06'); assert 'top_06' not in {x['id'] for x in s.wardrobe()}
    with pytest.raises(ValueError): s.record_worn('2026-11-26',outfit)

def test_settings(tmp_path):
    s=Store(tmp_path)
    s.save_settings(city='Lyon',wear_limits={'top':3,'bottom':4,'shoes':0,'jacket':0})
    assert s.settings()['city']=='Lyon' and s.settings()['wear_limits']['top']==3
    with pytest.raises(ValueError): s.save_settings(wear_limits={'top':-1})

# ---------- weather ----------
@pytest.mark.parametrize('t,level',[(25,1),(18,1),(17.9,2),(10,2),(9.9,3),(-5,3)])
def test_warmth_level(t,level):
    assert warmth_level(t)==level

def fake_opener(payload):
    return lambda req,timeout: io.BytesIO(json.dumps(payload).encode())

def test_forecast_parsing():
    daily={'time':['2026-11-25','2026-11-26'],'temperature_2m_min':[3,12],'temperature_2m_max':[9,22],'apparent_temperature_min':[0,11],'apparent_temperature_max':[6,21],'precipitation_probability_max':[80,None]}
    out=forecast(48.8,2.3,2,opener=fake_opener({'daily':daily}))
    assert [d['min_warmth'] for d in out]==[3,2] and out[0]['rain_probability']==80

def test_geocode_not_found():
    with pytest.raises(ValueError): geocode('Nowhere',opener=fake_opener({}))


# ---------- V3: LLM assistant with 1-7 days and the forecast ----------
import datetime as dt
from weather import day_dates, apply_forecast

WED=dt.date(2026,12,2)  # a Wednesday

def test_day_dates_next_occurrence():
    assert day_dates(['Wednesday'],WED)==[WED]
    assert day_dates(['Friday','Saturday'],WED)==[dt.date(2026,12,4),dt.date(2026,12,5)]
    assert day_dates(['Monday'],WED)==[dt.date(2026,12,7)]

def test_apply_forecast_sources():
    fc=[{'date':'2026-12-02','min_warmth':3},{'date':'2026-12-03','min_warmth':2}]
    r={'days':[{'day':'Wednesday','formality':'casual','min_warmth':None},{'day':'Thursday','formality':'casual','min_warmth':1},{'day':'Friday','formality':'casual','min_warmth':None}],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    out,src=apply_forecast(r,fc,WED)
    assert [d['min_warmth'] for d in out['days']]==[3,1,1] and src==['forecast','user','default']
    assert r['days'][0]['min_warmth'] is None  # input not mutated

def test_structured_uses_forecast_for_null_warmth():
    from agent import run_structured
    compiled={'days':[{'day':'Friday','formality':'casual','min_warmth':None}],'avoid_same_bottom_consecutive_days':True,'forbidden_item_ids':[]}
    fc=[{'date':'2026-12-04','t_min':0,'t_max':4,'feels_like':0.5,'rain_probability':10,'min_warmth':3}]
    r=run_structured('Friday only',client=lambda m,s: json.dumps({'request':compiled,'error':''}),today=WED,forecast_days=fc)
    assert r['request']['days'][0]['min_warmth']==3 and r['warmth_sources']==['forecast']
    assert r['verification']['valid'] and any(t['tool']=='get_forecast' for t in r['trace'])
