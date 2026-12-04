"""WARDROBE-PLAN benchmark generator (fully reproducible: fixed seed, no LLM).

Produces in benchmark/data/:
  wardrobes.json   5 synthetic wardrobes of 30, 35, 40, 45 and 50 garments
  requests.json    150 natural-language requests with gold-standard constraints
  requests.csv     the same requests, flat (for spreadsheets)
Design
  horizons 1, 3 and 7 days (50 requests each); complexity L1 / L2 / L3 (17/17/16 per horizon);
  ~20% French requests; a few deliberately infeasible requests (all shoes of the needed dress code
  excluded). Each request has its own "today" and a SYNTHETIC 7-day forecast (an input of the
  benchmark, not a measurement), so that warmth not stated in the text is resolved deterministically.
Gold annotations
  gold_compiled: what a perfect compiler outputs (min_warmth null when the text states no temperature)
  gold_request:  gold_compiled after filling null warmth from the request's forecast
  expected_status: success / infeasible, computed with the CP-SAT feasibility check on gold_request
Run: python -m benchmark.generate
"""
import csv, datetime as dt, json, random, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from schema import WEEKDAYS, check_item, check_request
from weather import warmth_level, apply_forecast, day_dates
from cpsat_planner import is_feasible

SEED=20261204
OUT=Path(__file__).parent/'data'
BASE_DATE=dt.date(2026,11,30)  # a Monday
SIZES=[30,35,40,45,50]
SHARE={'top':0.34,'bottom':0.24,'shoes':0.2,'jacket':0.22}

TEMPLATES={  # (name, warmth, style)
 ('top','casual'):[('t-shirt',1,'sporty'),('striped tee',1,'classic'),('polo shirt',1,'classic'),('linen shirt',1,'minimal'),('hoodie',2,'sporty'),('flannel shirt',2,'classic'),('sweatshirt',2,'sporty'),('knit sweater',3,'classic'),('cable knit',3,'classic')],
 ('top','formal'):[('dress shirt',1,'classic'),('oxford shirt',1,'classic'),('silk blouse',1,'minimal'),('fine-knit sweater',2,'classic'),('merino sweater',2,'minimal'),('turtleneck',3,'minimal'),('cashmere sweater',3,'classic')],
 ('bottom','casual'):[('jeans',1,'classic'),('chinos',1,'classic'),('cargo trousers',1,'sporty'),('joggers',1,'sporty'),('corduroy trousers',1,'classic'),('denim skirt',1,'minimal')],
 ('bottom','formal'):[('suit trousers',1,'classic'),('wool trousers',1,'classic'),('pleated trousers',1,'minimal'),('pencil skirt',1,'minimal'),('flannel trousers',1,'classic')],
 ('shoes','casual'):[('sneakers',1,'sporty'),('canvas trainers',1,'minimal'),('running shoes',1,'sporty'),('desert boots',1,'classic')],
 ('shoes','formal'):[('oxford shoes',1,'classic'),('loafers',1,'classic'),('derby shoes',1,'classic'),('chelsea boots',1,'minimal')],
 ('jacket','casual'):[('denim jacket',2,'classic'),('bomber jacket',2,'sporty'),('fleece',2,'sporty'),('puffer jacket',3,'sporty'),('parka',3,'classic')],
 ('jacket','formal'):[('blazer',2,'classic'),('trench coat',2,'classic'),('suit jacket',2,'minimal'),('wool coat',3,'classic'),('overcoat',3,'minimal')],
}
PALETTE={'top':['white','black','grey','navy','cream','blue','red','green','pink','yellow','burgundy','olive'],
         'bottom':['black','navy','grey','beige','blue','khaki','olive','brown','charcoal'],
         'shoes':['white','black','brown','grey','navy','burgundy'],
         'jacket':['black','navy','camel','grey','olive','khaki','beige','burgundy','green']}
FR_COLOUR={'white':'blanc','black':'noir','grey':'gris','navy':'bleu marine','cream':'crème','blue':'bleu','red':'rouge','green':'vert','pink':'rose','yellow':'jaune',
           'burgundy':'bordeaux','olive':'olive','beige':'beige','khaki':'kaki','brown':'marron','charcoal':'anthracite','camel':'camel'}
FR_DAY=dict(zip(WEEKDAYS,['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche']))
NUM_EN={1:'one',3:'three',7:'seven'}; NUM_FR={1:'une',3:'trois',7:'sept'}
EVENTS_EN=['a job interview','a client meeting','a wedding','an important presentation','a formal ceremony','a conference']
EVENTS_FR=['un entretien d\'embauche','une réunion client','un mariage','une présentation importante','une cérémonie','une conférence']


def build_wardrobe(rng, wid, size):
    counts={c:max(4,round(size*s)) for c,s in SHARE.items()}
    counts['top']+=size-sum(counts.values())
    items=[]
    for cat,n in counts.items():
        chosen=set()
        for f in ('casual','formal'):  # at least 2 garments of each dress code per category
            while sum(1 for k in chosen if k[0]==f)<2: chosen.add((f,rng.choice(TEMPLATES[cat,f])[0],rng.choice(PALETTE[cat])))
        while len(chosen)<n:
            f=rng.choice(('casual','formal')); chosen.add((f,rng.choice(TEMPLATES[cat,f])[0],rng.choice(PALETTE[cat])))
        for k,(f,name,colour) in enumerate(sorted(chosen)):
            warmth,style=next((w,s) for nm,w,s in TEMPLATES[cat,f] if nm==name)
            x=dict(id=f'{wid}_{cat}_{k+1:02}',name=f'{colour.capitalize()} {name}',category=cat,color=colour,formality=f,warmth=warmth,available=rng.random()>0.05,
                   style=style,wear_count=rng.randint(0,12))
            if rng.random()<0.2: x['remaining_wears']=rng.randint(1,3)
            items.append(check_item(x))
    for f in ('casual','formal'):  # cold days must be possible in each dress code
        if not any(x['formality']==f and x['category'] in ('top','jacket') and x['warmth']==3 and x['available'] for x in items):
            x=next(x for x in items if x['formality']==f and x['category']=='jacket'); x.update(warmth=3,available=True)
    return items


def synthetic_forecast(rng, today):
    mode=rng.choice([(-2,9),(8,17),(15,26)])
    t=rng.uniform(*mode); out=[]
    for i in range(7):
        t=max(-5,min(30,t+rng.uniform(-3,3)))
        out.append(dict(date=(today+dt.timedelta(days=i)).isoformat(),feels_like=round(t,1),min_warmth=warmth_level(t),synthetic=True))
    return out


def horizon_phrase(rng, today, h, fr):
    """(first weekday, text)."""
    kind=rng.choice(['relative','named'] if h<7 else ['relative','named','week'])
    if kind=='relative':
        start=rng.choice([0,1]); first=WEEKDAYS[(today.weekday()+start)%7]
        when_fr="aujourd'hui" if start==0 else 'demain'
        if fr: return first,(f"Prévois mes tenues pour les {NUM_FR[h]} prochains jours." if start==0 and h>1 else f"Prévois une tenue pour {when_fr}." if h==1 else f"Prévois {NUM_FR[h]} tenues à partir de demain.")
        return first,(f"Plan my outfits for the next {NUM_EN[h]} days." if start==0 and h>1 else f"Plan an outfit for {'today' if start==0 else 'tomorrow'}." if h==1 else f"Plan {NUM_EN[h]} outfits starting tomorrow.")
    if kind=='week':
        first=WEEKDAYS[today.weekday()]
        return first,("Prévois mes tenues pour toute la semaine, à partir d'aujourd'hui." if fr else "Plan my outfits for the whole week, starting today.")
    first=WEEKDAYS[(today.weekday()+rng.randint(0,6))%7]; last=WEEKDAYS[(WEEKDAYS.index(first)+h-1)%7]
    if h==1: return first,(f"Prévois une tenue pour {FR_DAY[first]}." if fr else f"Plan an outfit for {first}.")
    return first,(f"Prévois mes tenues de {FR_DAY[first]} à {FR_DAY[last]}." if fr else f"Plan my outfits from {first} to {last}.")


def temperature_phrase(rng, day, level, fr):
    d=FR_DAY[day] if fr else day
    if rng.random()<0.5:
        word={3:('cold','froid'),2:('cool','frais'),1:('warm','chaud')}[level][fr]
        return f"Il fera {word} {d}." if fr else f"It will be {word} on {d}."
    t={3:rng.randint(0,8),2:rng.randint(11,16),1:rng.randint(20,27)}[level]
    return f"Il fera environ {t} degrés {d}." if fr else f"It will be about {t} degrees on {d}."


def make_request(rng, rid, wardrobe, wid, h, level, infeasible, fr):
    today=BASE_DATE+dt.timedelta(days=rng.randint(0,6))
    fc=synthetic_forecast(rng,today)
    first,head=horizon_phrase(rng,today,h,fr)
    names=[WEEKDAYS[(WEEKDAYS.index(first)+i)%7] for i in range(h)]
    days=[dict(day=n,formality='casual',min_warmth=None) for n in names]
    sentences=[head]; features=[]; forbidden=[]; avoid=True
    if level=='L1':
        if rng.random()<0.35:
            for d in days: d['formality']='formal'
            sentences.append("Je suis au bureau tous les jours, donc des tenues formelles." if fr else "I am at the office every day, so formal outfits please.")
            features.append('all_formal')
        elif rng.random()<0.5:
            sentences.append("Des tenues décontractées." if fr else "Casual outfits.")
    else:
        n_events=1 if level=='L2' else min(h,rng.randint(1,2))
        n_temps=(1 if level=='L2' else min(h,rng.randint(1,2)))
        n_excl=(1 if level=='L2' else rng.randint(2,3))
        chosen=rng.sample(['event','temp','excl'],2) if level=='L2' else ['event','temp','excl']
        if 'event' in chosen:
            for i in sorted(rng.sample(range(h),n_events)):
                days[i]['formality']='formal'
                ev=rng.choice(EVENTS_FR if fr else EVENTS_EN)
                sentences.append(f"J'ai {ev} {FR_DAY[names[i]]}." if fr else f"I have {ev} on {names[i]}.")
            features.append('formal_days')
        if 'temp' in chosen:
            for i in sorted(rng.sample(range(h),n_temps)):
                level_w=rng.choice([1,2,3]); days[i]['min_warmth']=level_w
                sentences.append(temperature_phrase(rng,names[i],level_w,fr))
            features.append('stated_temperature')
        if 'excl' in chosen:
            pool=[x for x in wardrobe if x['available']]
            ex=rng.sample(pool,n_excl); forbidden=[x['id'] for x in ex]
            listed=', '.join(x['name'].lower() for x in ex[:-1])+(' et ' if fr else ' or ')+ex[-1]['name'].lower() if len(ex)>1 else ex[0]['name'].lower()
            sentences.append(f"N'utilise pas {'mes' if len(ex)>1 else 'mon'} {listed}." if fr else f"Don't use my {listed}.")
            features.append('exclusions')
        if level=='L3' and h>1 and rng.random()<0.4:
            avoid=False
            sentences.append("Ça ne me dérange pas de porter le même pantalon deux jours de suite." if fr else "I don't mind wearing the same trousers two days in a row.")
            features.append('allow_repeat')
    if infeasible:  # every shoe of the first day's dress code is excluded
        f=days[0]['formality']; shoes=[x for x in wardrobe if x['category']=='shoes' and x['formality']==f and x['id'] not in forbidden]
        forbidden+=[x['id'] for x in shoes]
        listed=(' et ' if fr else ' or ').join(x['name'].lower() for x in shoes)
        sentences.append(f"N'utilise pas non plus {listed}." if fr else f"Also don't use my {listed}.")
        features.append('infeasible_exclusions')
    gold=dict(days=days,avoid_same_bottom_consecutive_days=avoid,forbidden_item_ids=forbidden)
    resolved,_=apply_forecast(gold,fc,today)
    check_request(resolved,wardrobe)
    assert [d.isoformat() for d in day_dates(names,today)][0]>=today.isoformat()
    return dict(id=rid,wardrobe_id=wid,language='fr' if fr else 'en',horizon=h,complexity=level,today=today.isoformat(),forecast=fc,text=' '.join(sentences),
                features=features,gold_compiled=gold,gold_request=resolved,expected_status='success' if is_feasible(wardrobe,resolved) else 'infeasible')


def generate(seed=SEED):
    rng=random.Random(seed)
    wardrobes={f'W{k+1}':build_wardrobe(rng,f'w{k+1}',n) for k,n in enumerate(SIZES)}
    wids=list(wardrobes); requests=[]; k=0
    for h in (1,3,7):
        for j in range(50):
            level=['L1','L2','L3'][j%3]
            wid=wids[k%len(wids)]
            infeasible=level!='L1' and j%12==5
            requests.append(make_request(rng,f'R{k+1:03}',wardrobes[wid],wid,h,level,infeasible,rng.random()<0.2)); k+=1
    return wardrobes,requests


def main():
    wardrobes,requests=generate()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'wardrobes.json').write_text(json.dumps(wardrobes,indent=1,ensure_ascii=False),encoding='utf8')
    (OUT/'requests.json').write_text(json.dumps(requests,indent=1,ensure_ascii=False),encoding='utf8')
    with (OUT/'requests.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f); w.writerow(['id','wardrobe_id','language','horizon','complexity','today','expected_status','features','text','gold_request'])
        for r in requests: w.writerow([r['id'],r['wardrobe_id'],r['language'],r['horizon'],r['complexity'],r['today'],r['expected_status'],'+'.join(r['features']),r['text'],json.dumps(r['gold_request'])])
    from collections import Counter
    print({k:len(v) for k,v in wardrobes.items()},'garments')
    print(len(requests),'requests',dict(Counter((r['horizon'],r['complexity']) for r in requests)))
    print(dict(Counter(r['expected_status'] for r in requests)),dict(Counter(r['language'] for r in requests)))


if __name__=='__main__': main()
