import datetime as dt
import html
import json
import base64
import streamlit as st
from agent import run_agent, run_structured, repair_options, warm_up
from examples import EXAMPLES
from outfit_planner import plan_outfits
from cpsat_planner import plan_cpsat, apply_relaxation
from explain import explain_infeasibility
from compatibility import CompatibilityMatrix, rule_score
from preferences import extract_llm
from validator import validate_plan
from schema import WEEKDAYS
from store import Store
from weather import geocode, forecast, day_dates

TODAY=dt.date.today().isoformat()

@st.cache_data(ttl=3600, show_spinner=False)
def geocode_cached(city):
    return geocode(city)

@st.cache_data(ttl=1800, show_spinner='Fetching the forecast…')
def forecast_cached(lat, lon, days):
    return forecast(lat, lon, days)

st.set_page_config(page_title='REWEAR — Wardrobe studio', page_icon=':material/checkroom:', layout='wide')

# Grid: a centred 1100px column (12 x 77 + 11 x 16 = 1100) inside 24px gutters.
# Streamlit's small column gap is 16px, so st.columns(4) lands on the 3/3/3/3 lines.
st.html('''<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif&display=swap');
:root{--surface:#f3f5f1;--raised:#ffffff;--edge:#e2e6de;--text:#1f201d;--muted:#5d615a;--accent:#1b6e66;
  --positive:#2e7d32;--negative:#b42318;--serif:"Instrument Serif",Georgia,serif;}
.block-container{max-width:1148px;padding:56px 24px 96px;}
[data-testid="stHeader"]{background:transparent;}
.stApp{color:var(--text);}
.stApp p,.stApp li{line-height:1.5;}
.num{font-variant-numeric:tabular-nums;}

/* Title row: the greeting is the h1 */
.rw-greet h1{font-family:var(--serif);font-weight:400;font-size:44px;line-height:1.08;letter-spacing:-.01em;margin:0;padding:0;color:var(--text);}
.rw-greet p{font-size:16px;color:var(--muted);margin:12px 0 0;max-width:760px;}
.rw-greet p b{color:var(--text);font-weight:500;}

/* Count tiles, 3/3/3/3 */
.rw-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:40px 0 24px;}
.rw-tile{background:var(--surface);border-radius:22px;padding:16px 20px;min-height:116px;display:flex;flex-direction:column;}
.rw-tile span{font-size:14px;color:var(--muted);}
.rw-tile b{font-weight:400;font-size:32px;line-height:1.1;margin-top:auto;font-variant-numeric:tabular-nums;color:var(--text);}
.rw-tile b small{font-size:16px;color:var(--muted);margin-left:2px;}
.rw-tile em{font-style:normal;font-size:12px;color:var(--muted);margin-top:4px;}

/* Tonal panels: any container keyed panel_* */
.stApp ul.rw-pieces,.stApp ul.rw-bars,.stApp ul.rw-chips{padding:0 !important;margin-left:0 !important;list-style:none !important;}
.stApp ul.rw-pieces li,.stApp ul.rw-bars li,.stApp ul.rw-chips li{margin-left:0 !important;padding-left:0;}
.stApp ul.rw-pieces li{padding:8px 12px;}
[class*="st-key-panel"]{background:var(--surface);border-radius:22px;padding:20px;gap:12px;}
.rw-dayhead{display:flex;justify-content:space-between;align-items:baseline;gap:8px;}
.rw-dayhead b{font-size:16px;font-weight:600;}
.rw-dayhead span{font-size:13px;color:var(--muted);white-space:nowrap;}
.rw-dayhead .today{color:var(--accent);font-weight:600;}
.rw-wx{font-size:14px;color:var(--muted);margin:2px 0 0;}
.rw-wx b{color:var(--text);font-weight:500;font-variant-numeric:tabular-nums;}
.rw-look{display:block;width:100%;height:148px;object-fit:contain;margin:4px 0 0;}
.rw-pieces{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px;}
.rw-pieces li{background:var(--raised);border:1px solid var(--edge);border-radius:14px;min-height:52px;padding:8px 12px;display:flex;align-items:center;gap:10px;margin:0;}
.rw-pieces li.none{background:transparent;border-style:dashed;} .rw-pieces li.none i{background:transparent;box-shadow:inset 0 0 0 1px #b9bdb5;}
.rw-pieces i{flex:none;width:12px;height:12px;border-radius:50%;box-shadow:inset 0 0 0 1px rgba(0,0,0,.18);}
.rw-pieces span{display:flex;flex-direction:column;min-width:0;}
.rw-pieces span b{font-size:14px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.rw-pieces span small{font-size:12px;color:var(--muted);}
.rw-quiet{font-size:13px;color:var(--muted);margin:0;}

/* Pills: pale tint, dark ink of the same hue */
.pill{flex:none;display:inline-block;white-space:nowrap;font-size:12px;font-weight:500;line-height:20px;padding:0 8px;border-radius:999px;}
.pill.ok{background:#dcfae5;color:#04250e;} .pill.wash{background:#fffbeb;color:#92400e;}
.pill.off{background:#eceee9;color:#3d3d3a;} .pill.rain{background:#e6eef0;color:#1f3d44;}
.pill.bad{background:#fdecea;color:#7a1d14;}

/* Section headings and status line */
.rw-sec{display:flex;justify-content:space-between;align-items:baseline;gap:16px;margin:24px 0 4px;}
.rw-sec h2{font-size:20px;font-weight:600;margin:0;padding:0;}
.rw-sec span{font-size:14px;color:var(--muted);}
.rw-status{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--muted);margin:0;}
.rw-status .dot{width:8px;height:8px;border-radius:50%;background:var(--positive);flex:none;}
.rw-status.bad .dot{background:var(--negative);}

/* Wardrobe tiles */
.rw-item img{display:block;width:100%;height:88px;object-fit:contain;margin:4px 0 12px;}
.rw-item b{display:block;font-size:15px;font-weight:500;}
.rw-item small{display:block;font-size:13px;color:var(--muted);margin:2px 0 10px;}
.rw-item .meta{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums;}

/* Bar list (history) */
.rw-bars{list-style:none;margin:0;padding:0;}
.rw-bars li{display:grid;grid-template-columns:1fr auto;align-items:baseline;gap:4px 12px;padding:8px 0;margin:0;}
.rw-bars li span{font-size:14px;}
.rw-bars li b{font-size:14px;font-weight:500;font-variant-numeric:tabular-nums;text-align:right;}
.rw-bars li i{grid-column:1/-1;height:2px;background:#b9bdb5;border-radius:2px;}
.rw-bars li:first-child i{background:var(--text);}
.rw-chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 0;padding:0;list-style:none;}
.rw-chips li{margin:0;}

/* How it works: label column beside a panel */
.rw-how{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,7fr);gap:16px 32px;margin-top:8px;}
.rw-how h3{font-size:16px;font-weight:600;margin:6px 0 4px;padding:0;}
.rw-how p.d{font-size:14px;color:var(--muted);margin:0;}
.rw-how .panel{background:var(--surface);border-radius:16px;padding:16px 20px;font-size:15px;}
.rw-how .panel p{margin:0 0 8px;} .rw-how .panel p:last-child{margin:0;}

/* Sidebar */
.rw-brand{display:flex;align-items:center;gap:10px;margin:0 0 4px;}
.rw-brand b{font-size:17px;font-weight:600;letter-spacing:.01em;}
.rw-scope{font-size:13px;color:var(--muted);margin:0 0 8px 34px;}
.rw-side{font-size:15px;font-weight:600;margin:16px 0 0;}
.rw-side + p{font-size:13px;color:var(--muted);margin:2px 0 0;}

/* Tabs on one rule, ink indicator */
.stTabs [data-baseweb="tab-list"]{gap:24px;}
.stTabs [data-baseweb="tab"]{font-size:15px;padding:0 0 10px;}
.stTabs [data-baseweb="tab-panel"]{padding-top:24px;}

@media (max-width:640px){
  .block-container{padding:56px 16px 64px;}
  .rw-greet h1{font-size:28px;}
  .rw-tiles{grid-template-columns:repeat(2,minmax(0,1fr));margin:28px 0 16px;}
  .rw-tile{min-height:108px;}
  .rw-tile b{font-size:26px;}
  .rw-how{grid-template-columns:1fr;gap:8px;}
  .rw-how h3{margin-top:16px;}
  .rw-sec{flex-direction:column;align-items:flex-start;gap:2px;}
}
</style>''')

COLORS={'white':'#fffdf7','navy':'#34465b','cream':'#d8c6a2','blue':'#6886a1','black':'#343638','grey':'#929698','olive':'#777b4f','brown':'#855d45','camel':'#ba9367'}
LABELS={'top':'Top','bottom':'Trousers','shoes':'Shoes','jacket':'Outerwear'}
WARMTH={1:'Light',2:'Moderate',3:'Warm'}
HANGER_SVG='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#1b6e66" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 6a2 2 0 1 1 2 2v1.6"/><path d="M12 9.6 2.8 17h18.4Z"/></svg>'
HANGER='<img width="24" height="24" alt="" src="data:image/svg+xml;base64,'+base64.b64encode(HANGER_SVG.encode()).decode()+'">'

def esc(x): return html.escape(str(x))

def short_date(iso):
    d=dt.date.fromisoformat(iso); return f'{d:%a} {d.day} {d:%b}'

def garment_shape(item):
    """SVG paths for one garment on a 120 x 100 canvas."""
    color=COLORS.get(item['color'],'#aaa')
    cat=item['category']; name=item['name'].lower()
    stroke='#6c746c'
    if cat=='bottom':
        return f'<path d="M30 10 H90 L98 91 H66 L60 43 L54 91 H22 Z" fill="{color}" stroke="{stroke}"/><path d="M30 21 H90 M60 21 V37 M34 23 L43 35 M86 23 L77 35" fill="none" stroke="{stroke}"/>'
    if cat=='shoes':
        return ''.join(f'<path d="M{x} 32 Q{x+12} 25 {x+24} 45 L{x+33} 60 Q{x+47} 63 {x+45} 77 H{x} Z" fill="{color}" stroke="{stroke}"/><path d="M{x} 77 H{x+45} V83 H{x} Z" fill="#d2c9b6" stroke="{stroke}"/>' for x in (10,64))
    short='tee' in name
    shape=f'<path d="M38 12 L51 7 Q60 20 69 7 L82 12 L111 33 L{94 if short else 103} {49 if short else 83} L83 40 V92 H37 V40 L{26 if short else 17} {49 if short else 83} L9 33 Z" fill="{color}" stroke="{stroke}"/>'
    if cat=='jacket' or 'shirt' in name:
        shape+=f'<path d="M51 7 L47 28 L60 20 L73 28 L69 7 M60 20 V92" fill="none" stroke="{stroke}"/>'
    if 'striped' in name:
        shape+=''.join(f'<path d="M38 {y} H82" stroke="#f8f5ea" stroke-width="3"/>' for y in range(32,90,10))
    return shape

def svg_uri(body, w, h):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
    return 'data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()

def garment_svg(item):
    return svg_uri(garment_shape(item),120,100)

def look_svg(pieces):
    """The day's flat-lay: the outfit's garments laid out two by two."""
    body=''
    for k,item in enumerate(pieces):
        row,col=divmod(k,2)
        x=60 if (k==len(pieces)-1 and len(pieces)%2) else col*120
        body+=f'<g transform="translate({x} {row*100})">{garment_shape(item)}</g>'
    rows=(len(pieces)+1)//2
    return svg_uri(body,240,rows*100)

def piece_rows(pieces, no_jacket=False):
    rows=('<li class="none"><i></i><span><b>No outerwear</b><small>Not needed for this warmth</small></span></li>' if no_jacket else '')+''.join(f'<li><i style="background:{COLORS.get(x["color"],"#aaa")}"></i><span><b>{esc(x["name"])}</b>'
                 f'<small>{esc(LABELS[x["category"]])} · {esc(x["formality"].title())} · {WARMTH[x["warmth"]]}</small></span></li>' for x in pieces)
    return f'<ul class="rw-pieces">{rows}</ul>'

def section(title, aside=''):
    st.html(f'<div class="rw-sec"><h2>{esc(title)}</h2>{f"<span>{esc(aside)}</span>" if aside else ""}</div>')

@st.cache_resource(show_spinner=False)
def start_model():
    """Load the local model in the background once per server, so the first request does not pay the cold start."""
    import threading
    def run():
        try: warm_up()
        except Exception: pass  # Ollama not running: the request itself will report it
    threading.Thread(target=run,daemon=True).start()
    return True


def status(text, ok=True):
    st.html(f'<p class="rw-status{"" if ok else " bad"}"><span class="dot"></span>{esc(text)}</p>')

def grid_columns(n):
    """Up to four day panels per row; 5-7 days split over two rows of equal widths."""
    return n if n<=4 else (n+1)//2

store=Store()
settings=store.settings()

# ---------- sidebar: the product, then its rules ----------
with st.sidebar:
    st.html(f'<div class="rw-brand">{HANGER}<b>REWEAR</b></div><p class="rw-scope">Wardrobe studio · {esc(settings["city"])}</p>')
    st.html('<p class="rw-side">Laundry rules</p><p>Wears before a garment goes to the wash. 0 means no limit.</p>')
    limits={}
    for cat in ('top','bottom','shoes','jacket'):
        limits[cat]=int(st.number_input(LABELS[cat],min_value=0,max_value=30,value=int(settings['wear_limits'][cat]),step=1,key='limit_'+cat))
    if limits!=settings['wear_limits']:
        settings=store.save_settings(wear_limits=limits)
    respect_laundry=st.toggle('Respect laundry limits when planning',value=True)
    st.html('<p class="rw-side">AI assistant</p><p>Runs a local model through Ollama. Used by the AI assistant tab only.</p>')
    mode=st.radio('Planning method',['Structured LLM + Python tools','Experimental native tool calling'],format_func=lambda x:'Reliable · structured LLM' if x.startswith('Structured') else 'Research · native tool calling')
    st.html('<p class="rw-side">Planner</p><p>CP-SAT plans all days together and optimises compatibility, rotation and your preferences. Backtracking is the original baseline.</p>')
    planner_name=st.radio('Planner',['cpsat','backtracking'],key='planner',format_func=lambda x:'Optimised · CP-SAT' if x=='cpsat' else 'Baseline · backtracking',label_visibility='collapsed')
    use_llm_compat=st.toggle('Use LLM compatibility scores',value=True,help='Garment pairs rated by the local LLM (My wardrobe tab). Pairs not rated yet use colour-harmony rules.')
    llm_feedback=st.toggle('Let the LLM read feedback the rules do not understand',value=False,help='Keyword rules read your feedback first; the LLM is only asked when they find nothing.')

wardrobe=store.effective_wardrobe(respect_laundry)
index={x['id']:x for x in wardrobe}
prefs=store.preferences()
hard_excluded=[i for i in prefs.hard_exclusions if i in index]
compat_matrix=CompatibilityMatrix(store.dir/'compat_cache.json',fallback=rule_score)
compat_coverage=compat_matrix.coverage(wardrobe)
compat_fn=compat_matrix if use_llm_compat and compat_coverage>0 else rule_score


def make_plan(w, request):
    """The selected planner. Confirmed permanent exclusions are added as hard constraints."""
    r={**request,'forbidden_item_ids':sorted(set(request['forbidden_item_ids'])|set(hard_excluded))}
    if planner_name=='cpsat': return plan_cpsat(w,r,compat=compat_fn,prefs=prefs if prefs else None,time_limit=5)
    return plan_outfits(w,r)
laundry=store.laundry()
history=store.history()
clean=[x for x in wardrobe if x['available'] and x['remaining_wears']!=0]
due_wash=[x for x in wardrobe if x['remaining_wears']==0]
dirty=[i for i in laundry if i in index]
never_worn=[x for x in wardrobe if x['wear_count']==0]
worn_today=next((h for h in history if h['date']==TODAY),None)

# ---------- the forecast for the saved city, loaded once per half hour ----------
place=week_fc=None; fc_error=None
if settings['city']:
    try:
        place=geocode_cached(settings['city'])
        week_fc=forecast_cached(place['latitude'],place['longitude'],7)
    except ValueError as e:
        fc_error=str(e)

# ---------- title row: the greeting carries today's one fact ----------
hour=dt.datetime.now().hour
hello='Good morning' if hour<12 else 'Good afternoon' if hour<18 else 'Good evening'
now=dt.date.today(); today_line=f'{now:%A} {now.day} {now:%B}'
if week_fc:
    t=week_fc[0]
    headline=f'{hello}. It feels like {t["feels_like"]:.0f} °C in {esc(place["name"])}.'
    need={1:'no outerwear needed',2:'a light layer will do',3:'a warm layer is needed'}[t['min_warmth']]
    rain=f', rain {t["rain_probability"]}%' if t['rain_probability'] is not None else ''
    umbrella=' Take an umbrella.' if (t['rain_probability'] or 0)>=50 else ''
    sub=f'{today_line} · <b class="num">{t["t_min"]:.0f}–{t["t_max"]:.0f} °C{rain}</b> — {need}.{umbrella}'
else:
    headline=f'{hello}.'
    sub=f'{today_line} · No forecast right now ({esc(fc_error or "no city set")}). Outfits are planned for mild weather until it loads.'
st.html(f'<div class="rw-greet"><h1>{headline}</h1><p>{sub}</p></div>')

limited=any(limits.values()) and respect_laundry
tiles=[
    ('Ready to wear',f'{len(clean)}<small>/{len(wardrobe)}</small>','pieces clean and available'),
    ('Due for the wash',str(len(due_wash)),f'{len(dirty)} worn since the last wash' if limited else 'laundry limits are off'),
    ('Days recorded',str(len(history)),'today is recorded' if worn_today else 'nothing recorded today'),
    ('Never worn',str(len(never_worn)),'rotated in first when planning'),
]
st.html('<div class="rw-tiles">'+''.join(f'<div class="rw-tile"><span>{a}</span><b>{b}</b><em>{c}</em></div>' for a,b,c in tiles)+'</div>')


def outfit_html(o, d=None):
    """The day's look (flat-lay drawing) and its garments as rows."""
    pieces=[index[o[c]] for c in ('jacket','top','bottom','shoes') if o.get(c)]
    need=f'<p class="rw-wx">{esc(d["formality"].title())} · {WARMTH[d["min_warmth"]]} warmth</p>' if d else ''
    return (need+f'<img class="rw-look" alt="The {esc(o["day"])} outfit laid out" src="{look_svg(pieces)}">'+piece_rows(pieces,no_jacket=not o.get('jacket')))


def record_button(o, key, i):
    done=worn_today is not None
    if st.button('Recorded for today' if done else 'I wore this today',key=f'wore_{key}_{i}',width='stretch',disabled=done,type='secondary' if done else 'primary'):
        store.record_worn(TODAY,o); st.rerun()


def feedback_controls(o, key):
    """Accept or reject an outfit, optionally saying why. Learned preferences are soft; see preferences.py."""
    with st.popover('Feedback',width='stretch'):
        with st.form('fb_'+key,clear_on_submit=True):
            verdict=st.radio('Your verdict',['accept','reject'],format_func=lambda v:'I like it' if v=='accept' else 'Not for me',horizontal=True,key='fbv_'+key)
            reason=st.text_input('Why? (optional)',placeholder="I don't like this colour combination",key='fbt_'+key)
            if st.form_submit_button('Send feedback'):
                try:
                    out=prefs.add_feedback(o,verdict,reason,wardrobe,date=TODAY,llm_extractor=extract_llm if llm_feedback else None)
                    store.save_preferences(prefs)
                    st.session_state['feedback_note']=f"Thanks. {len(out['updates'])} preference update{'s' if len(out['updates'])!=1 else ''} learned ({out['extraction']}); future plans use them."
                    st.rerun()
                except Exception as e: st.error(f'Could not record the feedback: {e}')


def pending_exclusions():
    """Subjective feedback never becomes a hard constraint without an explicit confirmation."""
    for i in [x for x in prefs.pending if x in index]:
        with st.container(key='panel_pending_'+i):
            st.html(f'<p class="rw-status bad"><span class="dot"></span>You said you do not want to wear {esc(index[i]["name"])} again. It is now avoided when possible. Exclude it from every plan?</p>')
            a,b=st.columns(2)
            if a.button('Exclude it from every plan',key='confirm_'+i,type='primary'):
                prefs.confirm_exclusion(i); store.save_preferences(prefs); st.rerun()
            if b.button('Just avoid it',key='dismiss_'+i):
                prefs.dismiss_exclusion(i); store.save_preferences(prefs); st.rerun()


def show_plan(plan, request, dates=None, allow_record=False, key='week'):
    """Verified outfits, at most four per row, each day as one panel."""
    outfits=plan['outfits']; days={d['day']:d for d in request['days']}
    cols_n=grid_columns(len(outfits))
    for start in range(0,len(outfits),cols_n):
        for k,(col,o) in enumerate(zip(st.columns(cols_n),outfits[start:start+cols_n])):
            i=start+k; date=dates[i] if dates else None
            with col, st.container(key=f'panel_{key}_{i}'):
                when=('<span class="today">Today</span>' if date==TODAY else f'<span>{short_date(date)}</span>') if date else ''
                st.html(f'<div class="rw-dayhead"><b>{esc(o["day"])}</b>{when}</div>'+outfit_html(o,days.get(o['day'])))
                if allow_record and date==TODAY: record_button(o,key,i)
                feedback_controls(o,f'{key}_{i}')


week_tab, ai_tab, closet_tab, history_tab, about_tab=st.tabs(['This week','AI assistant','My wardrobe','History','How it works'])

with week_tab:
    a,b,c=st.columns([3,3,6])
    city=a.text_input('City',settings['city'],placeholder='Paris')
    n_days=b.slider('Days to plan, from today',1,7,3)
    excluded=c.multiselect('Leave out',list(index),format_func=lambda i:index[i]['name'],placeholder='Garments to skip this time')
    if city.strip() and city.strip()!=settings['city']:
        try:
            geocode_cached(city.strip())
            settings=store.save_settings(city=city.strip()); st.rerun()
        except ValueError as e:
            st.error(f'{e}. Still showing {settings["city"]}.')
    if not week_fc:
        with st.container(key='panel_fc_error'):
            st.html(f'<p class="rw-status bad"><span class="dot"></span>Could not load the forecast for {esc(settings["city"] or "your city")}: {esc(fc_error or "no city set")}.</p>')
            if st.button('Retry'): st.cache_data.clear(); st.rerun()
    else:
        fc=week_fc[:n_days]
        dates=[f['date'] for f in fc]
        section('Your outfits',f'{place["name"]}, {place["country"]} · Open-Meteo, mean feels-like of the day')
        if 'feedback_note' in st.session_state: status(st.session_state.pop('feedback_note'))
        pending_exclusions()
        if hard_excluded: st.caption('Always left out (your choice): '+', '.join(index[i]['name'] for i in hard_excluded)+'. Manage this in My wardrobe.')
        status_col,avoid_col=st.columns([9,3])
        avoid=avoid_col.checkbox('No same trousers two days running',value=True)
        days=[]; slots=[]; cols_n=grid_columns(len(fc))
        for start in range(0,len(fc),cols_n):
            for col,f in zip(st.columns(cols_n),fc[start:start+cols_n]):
                day_name=WEEKDAYS[dt.date.fromisoformat(f['date']).weekday()]
                with col, st.container(key='panel_day_'+f['date']):
                    when='<span class="today">Today</span>' if f['date']==TODAY else f'<span>{short_date(f["date"])}</span>'
                    rain=f['rain_probability']
                    rain_pill=f' <span class="pill rain">Rain {rain}%</span>' if rain is not None and rain>=50 else ''
                    st.html(f'<div class="rw-dayhead"><b>{day_name}</b>{when}</div>'
                            f'<p class="rw-wx">Feels <b>{f["feels_like"]:.0f} °C</b> · {f["t_min"]:.0f}–{f["t_max"]:.0f} °C{rain_pill}</p>')
                    c1,c2=st.columns(2)
                    formality=c1.selectbox('Dress code',['casual','formal'],key='fm_'+f['date'],format_func=str.title)
                    warmth=c2.selectbox('Warmth',[1,2,3],index=f['min_warmth']-1,key='wm_'+f['date'],format_func=lambda w:WARMTH[w])
                    days.append(dict(day=day_name,formality=formality,min_warmth=warmth))
                    slots.append(st.container())
        request={'days':days,'avoid_same_bottom_consecutive_days':avoid,'forbidden_item_ids':excluded}
        # Plan as soon as the inputs change. Recording today's wear does not re-plan:
        # the plan already counted that wear, so the later days stay as shown.
        state_key=json.dumps([request,limits,respect_laundry,[(x['id'],x['available'],x['formality'],x['warmth']) for x in wardrobe],
                              planner_name,use_llm_compat,compat_coverage,prefs.weights,hard_excluded])
        if st.session_state.get('week',(None,))[0]!=state_key:
            plan=make_plan(wardrobe,request)
            verification=validate_plan(wardrobe,request,plan) if plan['status']=='success' else None
            st.session_state['week']=(state_key,plan,verification)
        _,plan,verification=st.session_state['week']
        with status_col:
            if plan['status']=='success' and verification['valid']:
                status('Every outfit passed independent verification: dress code, warmth, laundry and repetition.')
            elif plan['status']=='success':
                status('The plan failed independent verification: '+'; '.join(verification['violations']),ok=False)
            else:
                status(plan['message'],ok=False)
        if plan['status']=='success' and verification['valid']:
            for i,o in enumerate(plan['outfits']):
                with slots[i]:
                    st.html(outfit_html(o))
                    if dates[i]==TODAY: record_button(o,'week',i)
                    feedback_controls(o,f'week_{dates[i]}')
            if dates[0]!=TODAY: st.caption('The forecast does not start today in your timezone; recording is only offered for today.')
        elif plan['status']!='success':
            with st.container(key='panel_infeasible'):
                options=list(plan['diagnosis']['relaxations']) if plan.get('diagnosis') else repair_options(wardrobe,request)
                if respect_laundry and laundry: options.append('do the laundry (mark garments as washed in My wardrobe)')
                st.write('What would make it work (nothing is changed for you): '+('; '.join(options) or 'nothing found.'))

def relaxation_panel(plan, request, dates, key):
    """Explain an infeasible plan and let the user CONFIRM one relaxation before anything is replanned."""
    d=plan.get('diagnosis') or {}
    if not d.get('options'): return
    if st.button('Explain this with the LLM',key=f'explain_{key}'):
        with st.spinner('Asking the LLM to explain the conflict…'):
            st.session_state[f'explanation_{key}']=explain_infeasibility(d,wardrobe)
    e=st.session_state.get(f'explanation_{key}')
    if e: st.info(e['text']+('' if e['source']=='llm' else f"  \n(source: {e['source']})"))
    st.write('Each change below would make a plan possible. Nothing changes until you confirm one; your wardrobe is never modified.')
    for k,o in enumerate(d['options']):
        c1,c2=st.columns([3,1])
        ok=c1.checkbox(f"I accept: {o['text']}",key=f'confirm_{key}_{k}')
        if c2.button('Replan',key=f'relax_{key}_{k}',disabled=not ok):
            w2,r2=apply_relaxation(wardrobe,o)
            st.session_state[f'relaxed_{key}']=(o['text'],r2,make_plan(w2,r2),w2)
    got=st.session_state.get(f'relaxed_{key}')
    if got:
        text,r2,p2,w2=got
        v2=validate_plan(w2,r2,p2) if p2['status']=='success' else None
        if v2 and v2['valid']:
            status(f'Plan after your confirmed change ({text}); verified.')
            show_plan(p2,r2,dates,allow_record=False,key=f'relaxed_{key}')
        else: status(f'Even with that change no verified plan exists: {p2.get("message","")}',ok=False)


start_model()

with ai_tab:
    section('Describe the days ahead')
    st.caption('A local LLM turns your words into constraints for 1–7 consecutive days. Python fills any unstated warmth from the forecast, then plans and verifies with your current wardrobe.')
    if week_fc: st.caption(f"Weather: {place['name']}, {place['country']} · Open-Meteo, next 7 days.")
    else: st.caption('No forecast; days without a stated temperature are planned as mild.')
    a,b=st.columns([1,2])
    example=a.selectbox('Start from an example',list(EXAMPLES))
    query=b.text_area('Your request',EXAMPLES[example][0],key='request_'+example,height=112)
    if st.button('Create my outfits',type='primary',disabled=not query.strip()):
        st.session_state.pop('result',None)
        try:
            with st.spinner('Your LLM is interpreting your request and planning outfits…'):
                if mode.startswith('Structured'): result=run_structured(query,wardrobe,today=dt.date.fromisoformat(TODAY),forecast_days=week_fc,planner=make_plan)
                else: result=run_agent(query,wardrobe,today=dt.date.fromisoformat(TODAY),forecast_days=week_fc)
            st.session_state['result']=(query,mode,result)
        except Exception as e:
            st.error(f'Could not complete the LLM session: {e}')
            st.caption('Check that Ollama is running and the model in .env is installed.')
    if 'result' in st.session_state:
        q,m,r=st.session_state['result']
        if (q,m)!=(query,mode):
            status('Your request or method changed. Create the outfits again to update them.',ok=False)
        elif r.get('clarification'):
            section('Please clarify your request','nothing was planned')
            status(r['answer'],ok=False)
            st.caption('REWEAR asks instead of guessing when a request is ambiguous, unsupported or conflicting.')
        else:
            req=r['request']; p=r['plan']; v=r['verification']
            section('What the model understood','check it against your words')
            ai_dates=[x.isoformat() for x in day_dates([d['day'] for d in req['days']],dt.date.fromisoformat(TODAY))] if req else None
            if req:
                SOURCE={'user':'Warmth from your request','forecast':'Warmth from the forecast','default':'No forecast · mild assumed'}
                srcs=r.get('warmth_sources') or [None]*len(req['days'])
                cols_n=grid_columns(len(req['days']))
                for start in range(0,len(req['days']),cols_n):
                    for k,(col,d,date,src) in enumerate(zip(st.columns(cols_n),req['days'][start:start+cols_n],ai_dates[start:start+cols_n],srcs[start:start+cols_n])):
                        with col, st.container(key=f'panel_ai_{start+k}'):
                            st.html(f'<div class="rw-dayhead"><b>{esc(d["day"])}</b><span>{short_date(date)}</span></div>'
                                    f'<p class="rw-wx"><b>{esc(d["formality"].title())}</b> · {WARMTH[d["min_warmth"]]} warmth</p>'
                                    +(f'<p class="rw-quiet">{SOURCE[src]}</p>' if src else ''))
                excluded_names=', '.join(index.get(i,{'name':i})['name'] for i in req['forbidden_item_ids']) or 'nothing'
                nm=lambda i:index.get(i,{'name':i})['name']
                extra=([f"Rain: {', '.join(d['day'] for d in req['days'] if d.get('rain'))}"] if any(d.get('rain') for d in req['days']) else [])
                extra+=([f"No {', '.join(req['forbidden_colours'])}"] if req.get('forbidden_colours') else [])
                extra+=[f"Wear {nm(q['item_id'])}"+(f" on {q['day']}" if q['day'] else '') for q in req.get('required_items',[])]
                extra+=[f"{nm(i)} at most once" for i in req.get('once_only_item_ids',[])]
                extra+=([f"Include the {req['include_least_worn']} least-worn garments"] if req.get('include_least_worn') else [])
                st.caption(' · '.join([('No same trousers two days running' if req['avoid_same_bottom_consecutive_days'] else 'Trouser repeats allowed'),'Left out: '+excluded_names]+extra))
            else:
                status('The LLM did not compile a valid request. Try rephrasing it.',ok=False)
            section('Your outfits')
            if p and p['status']=='infeasible':
                status(p['message'],ok=False)
                relaxation_panel(p,req,ai_dates,'ai')
            elif p and v and v['valid']:
                if r.get('warnings'):
                    status('The outfits pass verification, but the model may have misread your request. Check before using them: '+' '.join(r['warnings']),ok=False)
                else: status('All compiled constraints passed independent verification and are supported by your request.')
                show_plan(p,req,ai_dates,allow_record=True,key='result')
                st.download_button('Download the verified plan (JSON)',json.dumps(p,indent=2),'plan.json',mime='application/json')
            else: status('No independently verified outfit plan is available.',ok=False)
            section('What the model said','unverified text')
            st.write(r['answer'])
            st.caption('Only the verified plan above is authoritative.')
            with st.expander('Research details · constraints, trace, verification'):
                st.metric('Execution time',f"{r['seconds']:.2f} s")
                st.json({'request':req,'trace':r['trace'],'verification':v})

with closet_tab:
    section('My wardrobe',f'{len(wardrobe)} pieces · {len(clean)} ready to wear')
    a,b,c=st.columns([2,1,1])
    category=a.segmented_control('Show',['All']+list(LABELS),default='All',format_func=lambda x:LABELS.get(x,x),label_visibility='collapsed') or 'All'
    with b.popover('Add a garment',width='stretch'):
        with st.form('add_item',clear_on_submit=True):
            name=st.text_input('Name',max_chars=60,placeholder='Grey flannel trousers')
            category_new=st.selectbox('Category',list(LABELS),format_func=LABELS.get)
            color=st.selectbox('Colour',list(COLORS),format_func=str.title)
            formality=st.selectbox('Dress code',['casual','formal'],format_func=str.title)
            warmth=st.selectbox('Warmth',[1,2,3],format_func=lambda w:WARMTH[w])
            if st.form_submit_button('Add to wardrobe',type='primary'):
                try:
                    store.add_item(name,category_new,color,formality,warmth); st.rerun()
                except ValueError as e: st.error(str(e))
    if c.button('Laundry done',width='stretch',disabled=not dirty,help='Reset the wear count of every garment'):
        store.wash(); st.rerun()
    items=[x for x in wardrobe if category=='All' or x['category']==category]
    for start in range(0,len(items),4):
        for col,item in zip(st.columns(4),items[start:start+4]):
            with col, st.container(key='panel_item_'+item['id']):
                if not item['available']: pill='<span class="pill off">Unavailable</span>'
                elif item['remaining_wears']==0: pill='<span class="pill wash">In the wash</span>'
                else: pill='<span class="pill ok">Ready</span>'
                left='' if item['remaining_wears'] is None else f"{item['remaining_wears']} wear{'s' if item['remaining_wears']!=1 else ''} left · "
                st.html(f'<div class="rw-item"><img alt="{esc(item["name"])}" src="{garment_svg(item)}"><b>{esc(item["name"])}</b>'
                        f'<small>{esc(LABELS[item["category"]])} · {esc(item["formality"].title())} · {WARMTH[item["warmth"]]}</small>'
                        f'<div class="meta">{pill}<span>{left}worn {item["wear_count"]}×</span></div></div>')
                with st.popover('Edit',width='stretch'):
                    with st.form('edit_'+item['id']):
                        new_name=st.text_input('Name',item['name'],max_chars=60)
                        new_color=st.selectbox('Colour',list(COLORS),index=list(COLORS).index(item['color']) if item['color'] in COLORS else 0,format_func=str.title)
                        new_form=st.selectbox('Dress code',['casual','formal'],index=['casual','formal'].index(item['formality']),format_func=str.title)
                        new_warm=st.selectbox('Warmth',[1,2,3],index=item['warmth']-1,format_func=lambda w:WARMTH[w])
                        new_av=st.checkbox('Available (not lent, not at the tailor…)',item['available'])
                        if st.form_submit_button('Save'):
                            try: store.update_item(item['id'],name=new_name,color=new_color,formality=new_form,warmth=new_warm,available=new_av); st.rerun()
                            except ValueError as e: st.error(str(e))
                    if laundry.get(item['id']) and st.button('Mark as washed',key='wash_'+item['id']):
                        store.wash([item['id']]); st.rerun()
                    st.caption(f"ID {item['id']}")
                    if st.button('Delete garment',key='del_'+item['id']):
                        store.delete_item(item['id']); st.rerun()

    section('Outfit compatibility',f'{compat_coverage:.0%} of garment pairs rated by the LLM')
    with st.container(key='panel_compat'):
        need=compat_matrix.calls_needed(wardrobe)
        st.html('<p class="rw-quiet">The local LLM rates how well two garments go together (1 to 5), in both orders to reduce position bias. '
                'Scores are cached and reused by every plan; pairs not rated use colour-harmony rules. Garments of different dress codes are never worn together, so they are not rated.</p>')
        if need and st.button(f'Rate {need} groups of pairs with the LLM (about {need*10//60+1} min on CPU)',key='rate_pairs'):
            bar=st.progress(0.0,text='Rating garment pairs…')
            try:
                compat_matrix.build(wardrobe,progress=lambda i,n:bar.progress(i/n,text=f'Rating garment pairs… {i}/{n}'))
                st.rerun()
            except Exception as e: st.error(f'The LLM could not rate the pairs: {e}. Ratings done so far are kept.')
        elif not need: st.html('<p class="rw-quiet">Every pair of your current wardrobe is rated.</p>')

    section('What REWEAR learned from your feedback',f'{len(prefs.feedback)} feedback{"s" if len(prefs.feedback)!=1 else ""}')
    with st.container(key='panel_prefs'):
        learned=prefs.describe(wardrobe)
        if not learned and not hard_excluded:
            st.html('<p class="rw-quiet">Nothing yet. Use <b>Feedback</b> under an outfit in This week: accept it, or say what you do not like.</p>')
        for k,d in enumerate(learned[:12]):
            a,b=st.columns([5,1])
            a.html(f'<p class="rw-status{"" if d["weight"]>0 else " bad"}"><span class="dot"></span>{esc(d["text"].capitalize())} <span class="rw-quiet">· weight {d["weight"]:+.1f} (soft)</span></p>')
            if b.button('Forget',key=f'forget_{k}'):
                prefs.forget(d['feature']); store.save_preferences(prefs); st.rerun()
        for i in hard_excluded:
            a,b=st.columns([5,1])
            a.html(f'<p class="rw-status bad"><span class="dot"></span>{esc(index[i]["name"])} is always left out <span class="rw-quiet">· hard, you confirmed it</span></p>')
            if b.button('Allow again',key='unexclude_'+i):
                prefs.remove_exclusion(i); store.save_preferences(prefs); st.rerun()

with history_tab:
    section('What you wore',f'{len(history)} day{"s" if len(history)!=1 else ""} recorded')
    if not history:
        with st.container(key='panel_history_empty'):
            st.html('<p class="rw-quiet">Nothing recorded yet. Press <b>I wore this today</b> on today’s outfit in This week.</p>')
    else:
        st.dataframe([{'Date':h['date'],**{LABELS[index[i]['category']]:index[i]['name'] for i in h['items'] if i in index}} for h in reversed(history)],width='stretch',hide_index=True)
    a,b=st.columns(2)
    with a, st.container(key='panel_most_worn'):
        top=[x for x in sorted(wardrobe,key=lambda x:-x['wear_count']) if x['wear_count']][:5]
        st.html('<div class="rw-dayhead"><b>Most worn</b><span>times worn</span></div>')
        if top:
            peak=top[0]['wear_count']
            st.html('<ul class="rw-bars">'+''.join(f'<li><span>{esc(x["name"])}</span><b>{x["wear_count"]}×</b><i style="width:{x["wear_count"]/peak*100:.0f}%"></i></li>' for x in top)+'</ul>')
        else:
            st.html('<p class="rw-quiet">No wears recorded yet.</p>')
    with b, st.container(key='panel_never_worn'):
        st.html(f'<div class="rw-dayhead"><b>Never worn</b><span class="num">{len(never_worn)} of {len(wardrobe)}</span></div>')
        if never_worn:
            st.html('<ul class="rw-chips">'+''.join(f'<li><span class="pill off">{esc(x["name"])}</span></li>' for x in never_worn)+'</ul>')
        else:
            st.html('<p class="rw-quiet">Everything has been worn at least once.</p>')

with about_tab:
    section('How REWEAR plans an outfit')
    how=[('Sense','The forecast sets the warmth.','Real forecasts from Open-Meteo set the warmth needed each day, from the mean feels-like temperature. You can override it per day.'),
         ('Plan','A solver optimises the whole period.','Google OR-Tools CP-SAT chooses every day at once. Dress code, warmth, laundry limits, exclusions and repetition are hard constraints; garment compatibility, rotation of rarely worn pieces and your learned preferences are optimised. If no plan exists, it names the conflicting requirements and the single changes that would fix them.'),
         ('Learn','Your feedback shapes the next plans.','Accept or reject an outfit and say why. Preferences are soft: they change which outfits are chosen, never which rules are respected. Excluding a garment for good needs your explicit confirmation.'),
         ('Verify','A separate check reads the result.','An independent validator re-checks every rule on the finished plan. Only a plan that passes is shown as verified.'),
         ('Understand','Optional: plain language in.','In the AI assistant tab a local LLM translates your words into the same constraints. Its free text is never treated as verified.'),
         ('Limits','What it does not promise.','Warmth is a simplified three-level scale, not a physical model. The plan assumes no laundry during the planned days. Verification covers the compiled rules, not whether the LLM understood every word.')]
    st.html('<div class="rw-how">'+''.join(f'<div><h3>{a}</h3><p class="d">{b}</p></div><div class="panel"><p>{c}</p></div>' for a,b,c in how)+'</div>')
    st.caption('REWEAR V5 · data stored locally in data/user/')
