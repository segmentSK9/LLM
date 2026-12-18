import datetime as dt
import html
import json
import base64
import streamlit as st
from agent import run_agent, run_structured, repair_options, warm_up
from examples import EXAMPLES
from outfit_planner import plan_outfits
from cpsat_planner import plan_cpsat, apply_relaxation, PAIR_TYPES
from explain import explain_infeasibility
from compatibility import CompatibilityMatrix, rule_score
from preferences import extract_llm
from validator import validate_plan
from schema import WEEKDAYS
from store import Store
from weather import geocode, forecast, day_dates
from llm import settings as llm_settings

TODAY=dt.date.today().isoformat()

@st.cache_data(ttl=3600, show_spinner=False)
def geocode_cached(city):
    return geocode(city)

@st.cache_data(ttl=1800, show_spinner='Fetching the forecast…')
def forecast_cached(lat, lon, days):
    return forecast(lat, lon, days)

st.set_page_config(page_title='REWEAR — AI wardrobe studio', page_icon=':material/checkroom:', layout='wide')

# Cabine: a fitting room. A mannequin wears the day's outfit and the page takes the colour of the day's
# feels-like temperature (frost blue, cold blue, sage, sand, apricot). One family: Bricolage Grotesque.
# Paper-white cards on the tinted field, near-black ink for actions.
st.html('''<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wdth,wght@12..96,75..100,400..800&display=swap');
:root{--field:#cde0f0;--floor:#b2cbe2;--ink:#111820;--muted:#3c4650;--paper:#ffffff;--soft:rgba(255,255,255,.55);--line:#eef1f4;
  --positive:#2e7d32;--negative:#b42318;--font:"Bricolage Grotesque",system-ui,sans-serif;}
.stApp{background:var(--field);color:var(--ink);transition:background .6s ease;}
.stApp,.stApp button,.stApp input,.stApp textarea{font-family:var(--font);}
.block-container{max-width:1280px;padding:28px 32px 120px;}
[data-testid="stHeader"]{background:transparent;}
.stApp p,.stApp li{line-height:1.5;}
.num{font-variant-numeric:tabular-nums;}
.stApp h1,.stApp h2,.stApp h3{font-family:var(--font);color:var(--ink);}

/* Top bar: brand and what it is */
.rw-top{display:flex;align-items:baseline;gap:18px;flex-wrap:wrap;margin:0 0 14px;}
.rw-top b{font-weight:800;font-stretch:80%;font-size:28px;letter-spacing:-.03em;}
.rw-top span{font-weight:600;color:var(--muted);}
.rw-top .ai{margin-left:auto;background:var(--ink);color:#fff;border-radius:999px;padding:6px 14px;font-size:13px;font-weight:700;}

/* Navigation: the tabs are pills, the current one in ink */
.stTabs [role="tablist"]{gap:6px;flex-wrap:wrap;border:0;box-shadow:none;}
.stTabs [role="tablist"]::before,.stTabs [role="tablist"]::after{display:none;}
.stTabs [role="tab"]{height:40px;padding:0 16px;border-radius:999px;background:transparent;transition:background .15s;display:flex;align-items:center;}
.stTabs [role="tab"] p{font-weight:600;font-size:15px;}
.stTabs [role="tab"]:hover{background:var(--soft);}
.stTabs [role="tab"][aria-selected="true"]{background:var(--ink);}
.stTabs [role="tab"][aria-selected="true"] p{color:#fff;}
.stTabs .react-aria-SelectionIndicator,.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none;}
.stTabs [role="tabpanel"]{padding-top:20px;}

/* Buttons: ink pills, white pills */
.stApp [data-testid^="stBaseButton"]{border-radius:999px;font-weight:700;min-height:44px;}
.stApp [data-testid="stBaseButton-primary"]{background:var(--ink);border-color:var(--ink);color:#fff;}
.stApp [data-testid="stBaseButton-primary"]:hover{background:#26313c;border-color:#26313c;}
.stApp [data-testid="stBaseButton-secondary"],.stApp [data-testid="stPopoverButton"]{background:var(--paper);border:0;color:var(--ink);}
.stApp [data-testid="stBaseButton-secondary"]:hover,.stApp [data-testid="stPopoverButton"]:hover{background:#f2f2f2;color:var(--ink);}
.stApp [data-testid^="stBaseButton"]:disabled{background:var(--soft);color:var(--muted);}

/* The stage: temperature, mannequin, pieces */
.stApp .rw-temp{font-weight:800;font-stretch:75%;font-size:200px;line-height:.8;letter-spacing:-.06em;margin:0;padding-top:.1em;}
.stApp .rw-eyebrow{font-weight:600;color:var(--muted);margin:0 0 8px;}
.rw-stage h1{font-weight:800;font-stretch:80%;font-size:52px;line-height:.98;letter-spacing:-.03em;margin:22px 0 0;padding:0;}
.stApp .rw-lede{font-size:18px;margin:14px 0 18px;max-width:36ch;color:var(--muted);}
.rw-lede b{color:var(--ink);font-weight:700;}
.rw-room{position:relative;height:540px;display:flex;align-items:flex-end;justify-content:center;}
.rw-room::before{content:"";position:absolute;bottom:4px;left:12%;right:12%;height:42px;border-radius:50%;background:var(--floor);}
.rw-room img{position:relative;height:520px;width:auto;animation:rw-sway 6s ease-in-out infinite;transform-origin:50% 100%;}
.rw-room.sm{height:300px;}.rw-room.sm::before{height:26px;}.rw-room.sm img{height:290px;}
.rw-room.xs{height:220px;}.rw-room.xs::before{height:20px;left:18%;right:18%;}.rw-room.xs img{height:212px;animation:none;}
@keyframes rw-sway{50%{transform:rotate(.8deg)}}
.stApp ul.rw-pieces{list-style:none !important;margin:0 !important;padding:0 !important;display:flex;flex-direction:column;gap:8px;}
.stApp ul.rw-pieces li{background:var(--paper);border-radius:18px;padding:10px 12px;display:flex;align-items:center;gap:12px;margin:0 !important;}
.rw-pieces i{width:40px;height:40px;border-radius:12px;flex:none;box-shadow:inset 0 0 0 1px rgba(0,0,0,.12);}
.rw-pieces span{display:flex;flex-direction:column;min-width:0;}
.rw-pieces b{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.rw-pieces small{color:var(--muted);font-size:13px;}
.rw-pieces li.none{background:transparent;box-shadow:inset 0 0 0 1.5px rgba(17,24,32,.25);}
.rw-pieces li.none i{background:transparent;box-shadow:inset 0 0 0 1.5px rgba(17,24,32,.25);}
.rw-pieces.compact{gap:6px;} .stApp ul.rw-pieces.compact li{padding:6px 10px;border-radius:14px;}
.rw-pieces.compact i{width:22px;height:22px;border-radius:7px;} .rw-pieces.compact b{font-size:14px;}
.rw-check{display:flex;align-items:center;gap:10px;font-weight:600;margin:16px 0 0;}
.rw-check i{width:22px;height:22px;border-radius:50%;background:var(--ink);display:grid;place-items:center;flex:none;}
.rw-check i::after{content:"";width:9px;height:5px;border-left:2px solid #fff;border-bottom:2px solid #fff;transform:rotate(-45deg) translate(1px,-1px);}
.rw-check.bad i{background:var(--negative);} .rw-check.bad i::after{content:"!";border:0;transform:none;width:auto;height:auto;color:#fff;font-size:14px;font-weight:800;line-height:1;}

/* Day panels: each takes its own temperature tone (set below, per date) */
[class*="st-key-panel"]{background:var(--soft);border-radius:24px;padding:16px;gap:10px;}
[class*="st-key-panel_day_"]{padding:16px 14px 14px;}
.rw-dayhead{display:flex;justify-content:space-between;align-items:baseline;gap:8px;}
.rw-dayhead b{font-size:16px;font-weight:700;}
.rw-dayhead span{font-size:13px;color:var(--muted);white-space:nowrap;}
.rw-dayhead .today{color:#fff;background:var(--ink);border-radius:999px;padding:2px 10px;font-weight:700;}
.stApp .rw-daytemp{font-weight:800;font-stretch:75%;font-size:48px;line-height:1;letter-spacing:-.04em;margin:4px 0 0;}
.rw-wx{font-size:13px;color:var(--muted);margin:2px 0 0;}
.rw-wx b{color:var(--ink);font-weight:700;font-variant-numeric:tabular-nums;}
.rw-quiet{font-size:14px;color:var(--muted);margin:0;}

/* Pills */
.pill{flex:none;display:inline-block;white-space:nowrap;font-size:12px;font-weight:700;line-height:22px;padding:0 9px;border-radius:999px;}
.pill.ok{background:#dcfae5;color:#04250e;} .pill.wash{background:#fff3d6;color:#7a3e00;}
.pill.off{background:var(--line);color:#3d3d3a;} .pill.rain{background:var(--ink);color:#fff;}
.pill.bad{background:#fdecea;color:#7a1d14;}

/* Section headings and status line */
.rw-sec{display:flex;justify-content:space-between;align-items:baseline;gap:20px;margin:56px 0 18px;}
.rw-sec h2{font-weight:800;font-stretch:80%;font-size:40px;letter-spacing:-.03em;margin:0;padding:0;line-height:1;}
.rw-sec span{color:var(--muted);max-width:46ch;text-align:right;}
.rw-sec.first{margin-top:8px;}
.rw-title h1{font-weight:800;font-stretch:80%;font-size:56px;line-height:.98;letter-spacing:-.03em;margin:8px 0 0;padding:0;}
.rw-title p{font-size:18px;color:var(--muted);margin:12px 0 8px;max-width:60ch;}
.rw-status{display:flex;align-items:center;gap:10px;font-weight:600;margin:0;}
.rw-status .dot{width:10px;height:10px;border-radius:50%;background:var(--positive);flex:none;}
.rw-status.bad .dot{background:var(--negative);}

/* The AI pipeline strip */
.rw-ai{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;}
.rw-ai article{background:var(--paper);border-radius:28px;padding:24px 24px 22px;display:flex;flex-direction:column;min-height:220px;}
.rw-ai .n{font-weight:800;font-stretch:75%;font-size:15px;letter-spacing:.02em;color:var(--muted);}
.rw-ai h3{font-weight:800;font-stretch:80%;font-size:30px;line-height:1;letter-spacing:-.02em;margin:10px 0 0;padding:0;}
.rw-ai p{margin:10px 0 0;color:var(--muted);font-size:15px;}
.rw-ai .live{margin-top:auto;padding-top:16px;font-weight:700;color:var(--ink);font-size:15px;}

/* Settings bar */
.st-key-panel_settings{padding:20px 24px;border-radius:28px;}

/* Ask the AI */
.st-key-panel_ask{background:var(--paper);border-radius:32px;padding:26px 28px;}
.st-key-panel_ask textarea{font-weight:700;font-size:22px;line-height:1.25;letter-spacing:-.01em;}
.st-key-panel_ask [data-baseweb="textarea"]{background:#f5f7f9;border:0;border-radius:18px;}
.st-key-panel_ask [data-testid="stWidgetLabel"] p{font-weight:700;}

/* Wardrobe tiles */
[class*="st-key-panel_item_"]{background:var(--soft);transition:background .15s;}
[class*="st-key-panel_item_"]:hover{background:var(--paper);}
.rw-item img{display:block;width:100%;height:84px;object-fit:contain;margin:4px 0 10px;}
.rw-item b{display:block;font-size:15px;font-weight:700;}
.rw-item small{display:block;font-size:13px;color:var(--muted);margin:2px 0 10px;}
.rw-item .meta{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums;}
.rw-verdict{background:var(--paper);border-radius:22px;padding:16px 18px;}
.rw-verdict b{font-weight:800;font-size:20px;display:block;}
.rw-verdict span{color:var(--muted);display:block;}
.rw-verdict .ai{margin-top:10px;color:var(--ink);font-weight:700;}
.stApp .rw-big{font-weight:800;font-stretch:75%;font-size:88px;line-height:.9;letter-spacing:-.04em;margin:6px 0 0;}
.rw-meter{height:14px;border-radius:7px;background:var(--line);overflow:hidden;margin:14px 0;}
.rw-meter i{display:block;height:100%;background:var(--ink);}
[class*="st-key-panel_card_"]{background:var(--paper);border-radius:28px;padding:24px 26px;}
[class*="st-key-panel_card_"] [data-testid="stBaseButton-secondary"],[class*="st-key-panel_tryon"] [data-testid="stBaseButton-secondary"]{background:var(--line);}
[class*="st-key-panel_card_"] [data-testid="stBaseButton-secondary"]:hover{background:#e2e6ea;}
.rw-card h3{font-weight:800;font-stretch:80%;font-size:28px;margin:0 0 6px;padding:0;letter-spacing:-.02em;}
.rw-card p{color:var(--muted);margin:0;}

/* History */
.stApp ul.rw-bars{list-style:none !important;margin:0 !important;padding:0 !important;}
.stApp ul.rw-bars li{display:grid;grid-template-columns:1fr auto;align-items:baseline;gap:4px 12px;padding:8px 0;margin:0 !important;}
.rw-bars li span{font-size:15px;}
.rw-bars li b{font-size:15px;font-weight:700;font-variant-numeric:tabular-nums;text-align:right;}
.rw-bars li i{grid-column:1/-1;height:6px;background:rgba(17,24,32,.18);border-radius:3px;}
.rw-bars li:first-child i{background:var(--ink);}
.stApp ul.rw-chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 0 !important;padding:0 !important;list-style:none !important;}
.stApp ul.rw-chips li{margin:0 !important;background:var(--line);border-radius:999px;padding:6px 14px;font-weight:600;font-size:14px;}

/* How it works */
.rw-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;}
.rw-steps article{border-radius:32px;padding:28px 26px;min-height:280px;display:flex;flex-direction:column;}
.rw-steps h2{font-weight:800;font-stretch:75%;font-size:56px;line-height:.9;letter-spacing:-.04em;margin:0;padding:0;}
.rw-steps h3{font-weight:700;font-size:17px;margin:10px 0 0;padding:0;}
.rw-steps p{margin:auto 0 0;padding-top:18px;font-size:15px;}
.rw-how{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,7fr);gap:14px 32px;margin-top:8px;}
.rw-how h3{font-size:18px;font-weight:800;margin:8px 0 4px;padding:0;}
.rw-how p.d{font-size:15px;color:var(--muted);margin:0;}
.rw-how .panel{background:var(--paper);border-radius:22px;padding:18px 22px;font-size:15px;}
.rw-how .panel p{margin:0;}
.rw-bench{background:var(--paper);border-radius:32px;padding:28px 30px;}
.rw-bench .row{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr) 64px;align-items:center;gap:16px;padding:10px 0;border-top:1px solid var(--line);}
.rw-bench .row:first-of-type{border-top:0;}
.rw-bench .row b{font-weight:700;display:block;} .rw-bench .row small{color:var(--muted);font-size:13px;}
.rw-bench .bar{height:16px;border-radius:8px;background:var(--line);overflow:hidden;}
.rw-bench .bar i{display:block;height:100%;background:rgba(17,24,32,.35);border-radius:8px;}
.rw-bench .row.us .bar i{background:var(--ink);}
.rw-bench .row em{font-style:normal;font-weight:800;font-size:22px;text-align:right;font-variant-numeric:tabular-nums;}
.rw-bench .src{color:var(--muted);font-size:13px;margin:16px 0 0;}

/* Sidebar */
[data-testid="stSidebar"]{background:#f6f8fa;}
.rw-brand{display:flex;align-items:center;gap:10px;margin:0 0 4px;}
.rw-brand b{font-size:20px;font-weight:800;font-stretch:80%;letter-spacing:-.02em;}
.rw-scope{font-size:13px;color:var(--muted);margin:0 0 8px 34px;}
.rw-side{font-size:15px;font-weight:700;margin:16px 0 0;}
.rw-side + p{font-size:13px;color:var(--muted);margin:2px 0 0;}

@media (max-width:1050px){
  .stApp .rw-temp{font-size:150px;} .rw-stage h1{font-size:42px;}
  .rw-ai,.rw-steps{grid-template-columns:1fr 1fr;}
}
@media (max-width:640px){
  .block-container{padding:24px 16px 80px;}
  .rw-top .ai{margin-left:0;}
  .stApp .rw-temp{font-size:130px;margin-top:8px;} .rw-stage h1{font-size:38px;}
  .rw-room{height:420px;} .rw-room img{height:400px;}
  .rw-sec{flex-direction:column;align-items:flex-start;margin-top:44px;gap:8px;} .rw-sec h2{font-size:32px;} .rw-sec span{text-align:left;}
  .rw-title h1{font-size:40px;}
  .rw-ai,.rw-steps{grid-template-columns:1fr;}
  .rw-how{grid-template-columns:1fr;gap:6px;} .rw-how h3{margin-top:16px;}
  .rw-bench{padding:22px;} .rw-bench .row{grid-template-columns:1fr 52px;} .rw-bench .bar{grid-column:1/-1;grid-row:2;}
  .st-key-panel_ask textarea{font-size:18px;}
}
@media (prefers-reduced-motion:reduce){.stApp *{transition:none !important;animation:none !important;}}
</style>''')

COLORS={'white':'#fffdf7','navy':'#34465b','cream':'#d8c6a2','blue':'#6886a1','black':'#343638','grey':'#929698','olive':'#777b4f','brown':'#855d45','camel':'#ba9367'}
LABELS={'top':'Top','bottom':'Trousers','shoes':'Shoes','jacket':'Outerwear'}
WARMTH={1:'Light',2:'Moderate',3:'Warm'}
ORDER=('jacket','top','bottom','shoes')
INK='#3b3a37'; SKIN='#e9e1d6'
# Room tones by feels-like temperature: (up to °C, field, floor).
TONES=[(0,'#b9d3ec','#9dbedf'),(3,'#cde0f0','#b2cbe2'),(6,'#d3e4cc','#b9cfb0'),(10,'#eadfb8','#d6c999'),(99,'#f0cfb0','#ddb592')]
NEUTRAL_TONE=(None,'#e6e9ec','#d3d8dd')
HANGER_SVG='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111820" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 6a2 2 0 1 1 2 2v1.6"/><path d="M12 9.6 2.8 17h18.4Z"/></svg>'
HANGER='<img width="24" height="24" alt="" src="data:image/svg+xml;base64,'+base64.b64encode(HANGER_SVG.encode()).decode()+'">'

def esc(x): return html.escape(str(x))

def tone(feels):
    if feels is None: return NEUTRAL_TONE
    return next(t for t in TONES if feels<=t[0])

def long_date(iso):
    d=dt.date.fromisoformat(iso); return f'{d:%A} {d.day} {d:%B}'

def short_date(iso):
    d=dt.date.fromisoformat(iso); return f'{d:%a} {d.day} {d:%b}'

def svg_uri(body, viewbox):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}">{body}</svg>'
    return 'data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()

def colour(x): return COLORS.get(x['color'],'#aaa')

# ---------- flat garment drawings (wardrobe tiles), 120 x 100 ----------
def garment_shape(item):
    color=colour(item); cat=item['category']; name=item['name'].lower()
    s=f'stroke="{INK}" stroke-width="1.4" stroke-linejoin="round"'
    if cat=='bottom':
        return f'<path d="M30 10 H90 L98 91 H66 L60 43 L54 91 H22 Z" fill="{color}" {s}/><path d="M30 21 H90 M60 21 V37 M34 23 L43 35 M86 23 L77 35" fill="none" {s}/>'
    if cat=='shoes':
        return ''.join(f'<path d="M{x} 32 Q{x+12} 25 {x+24} 45 L{x+33} 60 Q{x+47} 63 {x+45} 77 H{x} Z" fill="{color}" {s}/><path d="M{x} 77 H{x+45} V83 H{x} Z" fill="#d2c9b6" {s}/>' for x in (10,64))
    short='tee' in name
    shape=f'<path d="M38 12 L51 7 Q60 20 69 7 L82 12 L111 33 L{94 if short else 103} {49 if short else 83} L83 40 V92 H37 V40 L{26 if short else 17} {49 if short else 83} L9 33 Z" fill="{color}" {s}/>'
    if cat=='jacket' or 'shirt' in name:
        shape+=f'<path d="M51 7 L47 28 L60 20 L73 28 L69 7 M60 20 V92" fill="none" {s}/>'
    if 'striped' in name:
        shape+=''.join(f'<path d="M38 {y} H82" stroke="#f8f5ea" stroke-width="3"/>' for y in range(32,90,10))
    if 'turtleneck' in name:
        shape+=f'<path d="M50 7 Q60 16 70 7 L70 2 Q60 9 50 2 Z" fill="{color}" {s}/>'
    if 'puffer' in name:
        shape+=''.join(f'<path d="M37 {y} H83" fill="none" {s}/>' for y in range(30,90,14))
    return shape

def garment_svg(item):
    return svg_uri(garment_shape(item),'0 0 120 100')

# ---------- the mannequin (ported from inspirations/shared/art.js), canvas 200 x 400 ----------
ARMS=dict(l='M74 82 L58 142 L52 204',r='M126 82 L142 142 L148 204',ls='M74 82 L63 118',rs='M126 82 L137 118')

def tube(d, w, fill):
    return (f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="{w+3}" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="{fill}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')

def _top(x):
    c=colour(x); n=x['name'].lower(); short='tee' in n; body='M68 74 Q100 64 132 74 L139 198 L61 198 Z'
    o=tube(ARMS['ls' if short else 'l'],18,c)+tube(ARMS['rs' if short else 'r'],18,c)
    o+=f'<path d="{body}" fill="{c}" stroke="{INK}" stroke-width="1.5" stroke-linejoin="round"/>'
    if 'striped' in n:
        o+=f'<clipPath id="cl"><path d="{body}"/></clipPath><g clip-path="url(#cl)">'+''.join(f'<path d="M55 {y} H145" stroke="#f8f5ea" stroke-width="4"/>' for y in range(88,198,12))+'</g>'
    if 'turtleneck' not in n: o+=f'<path d="M88 69 Q100 80 112 69" fill="none" stroke="{INK}" stroke-width="1.5"/>'
    if 'knit' in n or 'sweater' in n: o+=f'<path d="M62 190 H138" stroke="{INK}" stroke-width="1.2" stroke-dasharray="2 3"/>'
    return o

def _jacket(x):
    c=colour(x); n=x['name'].lower()
    ln=272 if 'coat' in n else 226 if 'blazer' in n else 214 if 'puffer' in n else 206
    o=tube(ARMS['l'],22,c)+tube(ARMS['r'],22,c)
    o+=f'<path d="M64 72 Q80 64 91 70 L88 {ln} L58 {ln} Z" fill="{c}" stroke="{INK}" stroke-width="1.5" stroke-linejoin="round"/>'
    o+=f'<path d="M136 72 Q120 64 109 70 L112 {ln} L142 {ln} Z" fill="{c}" stroke="{INK}" stroke-width="1.5" stroke-linejoin="round"/>'
    if 'puffer' in n: o+=''.join(f'<path d="M59 {y} H88 M112 {y} H141" stroke="{INK}" stroke-width="1.2"/>' for y in range(96,ln,22))
    if 'blazer' in n or 'coat' in n: o+=f'<path d="M91 70 L80 112 L90 128 M109 70 L120 112 L110 128" fill="none" stroke="{INK}" stroke-width="1.3"/>'
    if 'denim' in n: o+='<path d="M66 110 H90 M110 110 H134" stroke="#e7d9a8" stroke-width="1.4" stroke-dasharray="3 2"/>'
    return o

def _trousers(x, y0=192, y1=378):
    c=colour(x); n=x['name'].lower()
    o=f'<path d="M68 {y0} H132 L128 {y1} H104 L100 {y0+40} L96 {y1} H72 Z" fill="{c}" stroke="{INK}" stroke-width="1.5" stroke-linejoin="round"/>'
    o+=f'<path d="M68 {y0+10} H132" stroke="{INK}" stroke-width="1.2"/>'
    if 'corduroy' in n: o+=''.join(f'<path d="M{78+i*4} {y0+16} L{76+i*4} {y1-8} M{108+i*4} {y0+16} L{110+i*4} {y1-8}" stroke="{INK}" stroke-opacity=".35" stroke-width="1"/>' for i in range(6))
    if 'jeans' in n: o+=f'<path d="M74 {y0+14} Q80 {y0+26} 90 {y0+16} M126 {y0+14} Q120 {y0+26} 110 {y0+16}" fill="none" stroke="#e7d9a8" stroke-width="1.3"/>'
    return o

def _shoes(x, y=372):
    c=colour(x); n=x['name'].lower()
    sole='#f1efe9' if 'sneaker' in n or 'trainer' in n else '#3b3430'
    h=18 if 'boot' in n else 0
    return (f'<path d="M72 {y-h} h24 v{16+h} q0 6 -6 6 h-30 q-6 0 -3 -7 q5 -6 15 -8 z" fill="{c}" stroke="{INK}" stroke-width="1.5"/>'
            f'<path d="M104 {y-h} h24 q0 {8+h} 12 {10+h} q6 2 6 8 q0 4 -6 4 h-36 z" fill="{c}" stroke="{INK}" stroke-width="1.5"/>'
            f'<path d="M51 {y+21} H96 M104 {y+21} H146" stroke="{sole}" stroke-width="3" stroke-linecap="round"/>')

def figure_svg(o):
    """The mannequin wearing o = {category: garment or None}."""
    g=tube('M88 196 L87 372',22,SKIN)+tube('M112 196 L113 372',22,SKIN)
    g+=tube(ARMS['l'],13,SKIN)+tube(ARMS['r'],13,SKIN)
    g+=f'<path d="M70 74 Q100 66 130 74 L136 198 L64 198 Z" fill="{SKIN}" stroke="{INK}" stroke-width="1.5"/>'
    if o.get('bottom'): g+=_trousers(o['bottom'])
    if o.get('shoes'): g+=_shoes(o['shoes'])
    if o.get('top'): g+=_top(o['top'])
    if o.get('jacket'): g+=_jacket(o['jacket'])
    g+=f'<rect x="92" y="52" width="16" height="20" fill="{SKIN}" stroke="{INK}" stroke-width="1.5"/>'
    if o.get('top') and 'turtleneck' in o['top']['name'].lower():
        g+=f'<rect x="88" y="54" width="24" height="18" rx="5" fill="{colour(o["top"])}" stroke="{INK}" stroke-width="1.5"/>'
    g+=f'<ellipse cx="100" cy="34" rx="19" ry="22" fill="{SKIN}" stroke="{INK}" stroke-width="1.5"/>'
    g+=f'<circle cx="51" cy="210" r="7" fill="{SKIN}" stroke="{INK}" stroke-width="1.5"/><circle cx="149" cy="210" r="7" fill="{SKIN}" stroke="{INK}" stroke-width="1.5"/>'
    return svg_uri(g,'30 0 140 400')

def room(o, alt, size=''):
    return f'<div class="rw-room {size}"><img alt="{esc(alt)}" src="{figure_svg(o)}"></div>'

def wears_left(x):
    r=x.get('remaining_wears')
    return 'no wash limit' if r is None else f'{r} wear{"s" if r!=1 else ""} before the wash'

def piece_rows(pieces, no_jacket=False, compact=False):
    rows=('<li class="none"><i></i><span><b>No outerwear</b><small>The other pieces are warm enough</small></span></li>' if no_jacket else '')
    rows+=''.join(f'<li><i style="background:{colour(x)}"></i><span><b>{esc(x["name"])}</b>'
                  f'<small>{esc(LABELS[x["category"]])} · {esc(x["formality"].title())}{"" if compact else " · "+wears_left(x)}</small></span></li>' for x in pieces)
    return f'<ul class="rw-pieces{" compact" if compact else ""}">{rows}</ul>'

def section(title, aside='', first=False):
    st.html(f'<div class="rw-sec{" first" if first else ""}"><h2>{esc(title)}</h2>{f"<span>{esc(aside)}</span>" if aside else ""}</div>')

def page_title(title, sub):
    st.html(f'<div class="rw-title"><h1>{esc(title)}</h1><p>{sub}</p></div>')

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
MODEL=llm_settings()['model']

# ---------- sidebar: the product, then its rules ----------
with st.sidebar:
    st.html(f'<div class="rw-brand">{HANGER}<b>REWEAR</b></div><p class="rw-scope">AI wardrobe studio · {esc(settings["city"].title())}</p>')
    st.html('<p class="rw-side">Laundry rules</p><p>Wears before a garment goes to the wash. 0 means no limit.</p>')
    limits={}
    for cat in ('top','bottom','shoes','jacket'):
        limits[cat]=int(st.number_input(LABELS[cat],min_value=0,max_value=30,value=int(settings['wear_limits'][cat]),step=1,key='limit_'+cat))
    if limits!=settings['wear_limits']:
        settings=store.save_settings(wear_limits=limits)
    respect_laundry=st.toggle('Respect laundry limits when planning',value=True)
    st.html(f'<p class="rw-side">AI assistant</p><p>Runs {esc(MODEL)} locally through Ollama. Nothing leaves this computer.</p>')
    mode=st.radio('Planning method',['Structured LLM + Python tools','Experimental native tool calling'],format_func=lambda x:'Reliable · structured LLM' if x.startswith('Structured') else 'Research · native tool calling')
    st.html('<p class="rw-side">Planner</p><p>CP-SAT plans all days together and optimises compatibility, rotation and your preferences. Backtracking is the original baseline.</p>')
    planner_name=st.radio('Planner',['cpsat','backtracking'],key='planner',format_func=lambda x:'Optimised · CP-SAT' if x=='cpsat' else 'Baseline · backtracking',label_visibility='collapsed')
    use_llm_compat=st.toggle('Use LLM compatibility scores',value=True,help='Garment pairs rated by the local LLM (Wardrobe tab). Pairs not rated yet use colour-harmony rules.')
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

# The whole room takes today's tone; each day panel takes its own.
today_tone=tone(week_fc[0]['feels_like'] if week_fc else None)
day_css=''.join(f'.st-key-panel_day_{f["date"]}{{background:{tone(f["feels_like"])[2]};}}' for f in (week_fc or []))
st.html(f'<style>:root{{--field:{today_tone[1]};--floor:{today_tone[2]};}}{day_css}</style>')

st.html(f'<header class="rw-top"><b>REWEAR</b><span>Your wardrobe, dressed by AI{" · "+esc(place["name"]) if place else ""}</span>'
        f'<span class="ai">Local LLM · CP-SAT solver · verified</span></header>')


def items_of(o):
    """{category: garment} for a planned outfit."""
    return {c:index.get(o[c]) for c in ORDER if o.get(c)}

def pieces_of(o):
    return [index[o[c]] for c in ORDER if o.get(c) and o[c] in index]


def outfit_html(o, d=None, size='sm'):
    """The day's look on the mannequin and its garments as rows."""
    need=f'<p class="rw-wx"><b>{esc(d["formality"].title())}</b> · {WARMTH[d["min_warmth"]]} warmth</p>' if d else ''
    return need+room(items_of(o),f'The {o["day"]} outfit on the mannequin',size)+piece_rows(pieces_of(o),no_jacket=not o.get('jacket'),compact=True)


def record_button(o, key, i):
    done=worn_today is not None
    if st.button('Recorded for today' if done else 'I wore this today',key=f'wore_{key}_{i}',disabled=done,type='secondary' if done else 'primary'):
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
    """Verified outfits, at most four per row, each day as one panel tinted by its forecast."""
    outfits=plan['outfits']; days={d['day']:d for d in request['days']}
    fc_by_date={f['date']:f for f in (week_fc or [])}
    cols_n=grid_columns(len(outfits))
    css=''
    for start in range(0,len(outfits),cols_n):
        for k,(col,o) in enumerate(zip(st.columns(cols_n),outfits[start:start+cols_n])):
            i=start+k; date=dates[i] if dates else None
            f=fc_by_date.get(date)
            if f: css+=f'.st-key-panel_{key}_{i}{{background:{tone(f["feels_like"])[2]};}}'
            with col, st.container(key=f'panel_{key}_{i}'):
                when=('<span class="today">Today</span>' if date==TODAY else f'<span>{short_date(date)}</span>') if date else ''
                feels=f'<p class="rw-daytemp num">{f["feels_like"]:.0f}°</p>' if f else ''
                st.html(f'<div class="rw-dayhead"><b>{esc(o["day"])}</b>{when}</div>'+feels+outfit_html(o,days.get(o['day'])))
                if allow_record and date==TODAY: record_button(o,key,i)
                feedback_controls(o,f'{key}_{i}')
    if css: st.html(f'<style>{css}</style>')


def stage(o, f, d):
    """Today's stage: the temperature, the mannequin wearing the first planned day, its pieces."""
    hour=dt.datetime.now().hour
    hello='Good morning' if hour<12 else 'Good afternoon' if hour<18 else 'Good evening'
    now=dt.date.today(); today_line=f'{now:%A} {now.day} {now:%B}'
    left,mid,right=st.columns([4,4,4],gap='large',vertical_alignment='center')
    if f:
        is_today=f['date']==TODAY
        need={1:'no outerwear needed',2:'a light layer will do',3:'a warm layer is needed'}[f['min_warmth']]
        rain=f', rain {f["rain_probability"]}%' if f['rain_probability'] is not None else ''
        umbrella=' Take an umbrella.' if (f['rain_probability'] or 0)>=50 else ''
        when='Today' if is_today else WEEKDAYS[dt.date.fromisoformat(f['date']).weekday()]
        title=f'{when}, {d["formality"]}.' if (o and d) else f'{when}.'
        left.html(f'<div class="rw-stage"><p class="rw-eyebrow">{hello} · {today_line}</p>'
                  f'<p class="rw-temp num" aria-label="Feels like {f["feels_like"]:.0f} degrees">{f["feels_like"]:.0f}°</p>'
                  f'<h1>{esc(title)}</h1>'
                  f'<p class="rw-lede">It feels like {f["feels_like"]:.0f} °C in {esc(place["name"])}. '
                  f'<b class="num">{f["t_min"]:.0f}–{f["t_max"]:.0f} °C{rain}</b> — {need}.{umbrella}</p></div>')
    else:
        left.html(f'<div class="rw-stage"><p class="rw-eyebrow">{today_line}</p><p class="rw-temp">—</p><h1>{hello}.</h1>'
                  f'<p class="rw-lede">No forecast right now ({esc(fc_error or "no city set")}). Outfits are planned for mild weather until it loads.</p></div>')
    with left:
        if o and f and f['date']==TODAY: record_button(o,'stage',0)
    if o:
        mid.html(room(items_of(o),'Today’s outfit on the mannequin'))
        right.html(piece_rows(pieces_of(o),no_jacket=not o.get('jacket'))+
                   '<p class="rw-check"><i></i>Chosen by the solver, checked by the validator: dress code, warmth, laundry, repetition.</p>')
    else:
        mid.html(room({},'An undressed mannequin'))
        right.html('<p class="rw-check bad"><i></i>No verified outfit to show yet.</p><p class="rw-quiet" style="margin-top:8px">'
                   +('See below what would make a plan possible.' if f else 'Retry the forecast below, or change the city.')+'</p>')


week_tab, ai_tab, closet_tab, history_tab, about_tab=st.tabs(['Today','Ask the AI','Wardrobe','Worn','How the AI works'])

with week_tab:
    stage_box=st.container()
    plan=verification=None; dates=[]
    if not week_fc:
        with st.container(key='panel_fc_error'):
            st.html(f'<p class="rw-status bad"><span class="dot"></span>Could not load the forecast for {esc(settings["city"] or "your city")}: {esc(fc_error or "no city set")}.</p>')
            if st.button('Retry'): st.cache_data.clear(); st.rerun()
    else:
        fc=week_fc[:st.session_state.get('n_days',3)]
        dates=[f['date'] for f in fc]
        section('The days ahead',f'{place["name"]}, {place["country"]} · Open-Meteo, mean feels-like of the day. Change the dress code or warmth of any day: the solver re-plans at once.')
        if 'feedback_note' in st.session_state: status(st.session_state.pop('feedback_note'))
        pending_exclusions()
        if hard_excluded: st.caption('Always left out (your choice): '+', '.join(index[i]['name'] for i in hard_excluded)+'. Manage this in Wardrobe.')
        status_box=st.container()
        days=[]; fig_slots=[]; fb_slots=[]; cols_n=grid_columns(len(fc))
        for start in range(0,len(fc),cols_n):
            for col,f in zip(st.columns(cols_n),fc[start:start+cols_n]):
                day_name=WEEKDAYS[dt.date.fromisoformat(f['date']).weekday()]
                with col, st.container(key='panel_day_'+f['date']):
                    when='<span class="today">Today</span>' if f['date']==TODAY else f'<span>{short_date(f["date"])}</span>'
                    rain=f['rain_probability']
                    rain_pill=f' <span class="pill rain">Rain {rain}%</span>' if rain is not None and rain>=50 else ''
                    st.html(f'<div class="rw-dayhead"><b>{day_name}</b>{when}</div>'
                            f'<p class="rw-daytemp num">{f["feels_like"]:.0f}°</p>'
                            f'<p class="rw-wx">{f["t_min"]:.0f}–{f["t_max"]:.0f} °C{rain_pill}</p>')
                    fig_slots.append(st.container())
                    c1,c2=st.columns(2)
                    formality=c1.selectbox('Dress code',['casual','formal'],key='fm_'+f['date'],format_func=str.title)
                    warmth=c2.selectbox('Warmth',[1,2,3],index=f['min_warmth']-1,key='wm_'+f['date'],format_func=lambda w:WARMTH[w])
                    days.append(dict(day=day_name,formality=formality,min_warmth=warmth))
                    fb_slots.append(st.container())

    with st.container(key='panel_settings'):
        a,b,c,d=st.columns([3,3,4,3],vertical_alignment='bottom')
        city=a.text_input('City',settings['city'].title(),placeholder='Paris',key='city')
        b.slider('Days to dress, from today',1,7,3,key='n_days')
        excluded=c.multiselect('Keep in the closet',list(index),format_func=lambda i:index[i]['name'],placeholder='Garments to skip this time')
        avoid=d.checkbox('No trousers two days running',value=True)
    if city.strip() and city.strip().lower()!=settings['city'].strip().lower():
        try:
            geocode_cached(city.strip())
            settings=store.save_settings(city=city.strip()); st.rerun()
        except ValueError as e:
            st.error(f'{e}. Still showing {settings["city"].title()}.')

    if week_fc:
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
        ok=plan['status']=='success' and verification['valid']
        with status_box:
            if ok:
                status('Every outfit passed independent verification: dress code, warmth, laundry and repetition.')
            elif plan['status']=='success':
                status('The plan failed independent verification: '+'; '.join(verification['violations']),ok=False)
            else:
                status(plan['message'],ok=False)
        if ok:
            for i,o in enumerate(plan['outfits']):
                fig_slots[i].html(room(items_of(o),f'The {o["day"]} outfit on the mannequin','xs')+piece_rows(pieces_of(o),no_jacket=not o.get('jacket'),compact=True))
                with fb_slots[i]: feedback_controls(o,f'week_{dates[i]}')
            if dates[0]!=TODAY: st.caption('The forecast does not start today in your timezone; recording is only offered for today.')
        elif plan['status']!='success':
            with status_box, st.container(key='panel_infeasible'):
                options=list(plan['diagnosis']['relaxations']) if plan.get('diagnosis') else repair_options(wardrobe,request)
                if respect_laundry and laundry: options.append('do the laundry (mark garments as washed in Wardrobe)')
                st.write('What would make it work (nothing is changed for you): '+('; '.join(options) or 'nothing found.'))
        with stage_box:
            stage(plan['outfits'][0] if ok else None,week_fc[0],days[0] if days else None)
    else:
        with stage_box: stage(None,None,None)

    section('How the AI dressed you',f'{len(clean)} of {len(wardrobe)} pieces ready · {len(due_wash)} due for the wash · {len(never_worn)} never worn, rotated in first.')
    solver='CP-SAT' if planner_name=='cpsat' else 'Backtracking'
    pair_line=(f'{compat_coverage:.0%} of your garment pairs rated by the LLM' if use_llm_compat and compat_coverage>0
               else 'Colour-harmony rules (no LLM ratings used yet)')
    verdict_line=('All outfits verified' if (plan and verification and verification['valid']) else 'No verified plan yet')
    st.html('<div class="rw-ai">'
            f'<article><span class="n">01 · READ</span><h3>A local LLM understands you.</h3><p>{esc(MODEL)} turns plain words (“interview Tuesday, cold Wednesday”) into typed constraints. It never picks the clothes itself, so it cannot invent a garment.</p><span class="live">Ask the AI tab</span></article>'
            f'<article><span class="n">02 · CHOOSE</span><h3>A solver plans every day at once.</h3><p>{solver} picks the outfits for the whole period, scoring how well garments go together with ratings the LLM gave each pair, and rotating rarely worn pieces.</p><span class="live num">{esc(pair_line)}</span></article>'
            f'<article><span class="n">03 · PROVE</span><h3>A validator checks the result.</h3><p>A separate program re-checks dress code, warmth, laundry and repetition on the finished plan. Only a plan that passes is shown as verified.</p><span class="live">{verdict_line}</span></article>'
            '</div>')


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
    page_title('Tell me about your days.',f'Describe one to seven days in your own words, in English or French. {esc(MODEL)}, running on this computer, turns them into rules; the solver dresses each day from your real wardrobe and the validator checks every rule.')
    with st.container(key='panel_ask'):
        a,b=st.columns([1,2])
        example=a.selectbox('Start from an example',list(EXAMPLES))
        a.caption(f"Weather: {place['name']}, {place['country']} · Open-Meteo, next 7 days." if week_fc else 'No forecast; days without a stated temperature are planned as mild.')
        query=b.text_area('Your request',EXAMPLES[example][0],key='request_'+example,height=130)
        go=b.button('Create my outfits',type='primary',disabled=not query.strip())
    if go:
        st.session_state.pop('result',None)
        try:
            with st.spinner('The LLM is reading your request; the solver will dress each day…'):
                if mode.startswith('Structured'): result=run_structured(query,wardrobe,today=dt.date.fromisoformat(TODAY),forecast_days=week_fc,planner=make_plan)
                else: result=run_agent(query,wardrobe,today=dt.date.fromisoformat(TODAY),forecast_days=week_fc)
            st.session_state['result']=(query,mode,result)
        except Exception as e:
            st.error(f'Could not complete the LLM session: {e}')
            st.caption('Check that Ollama is running and the model in .env is installed.')
    if 'result' in st.session_state:
        q,m,r=st.session_state['result']
        if (q,m)!=(query,mode):
            st.html('<div style="height:20px"></div>')
            status('Your request or method changed. Create the outfits again to update them.',ok=False)
        elif r.get('clarification'):
            section('Please clarify your request','nothing was planned')
            status(r['answer'],ok=False)
            st.caption('REWEAR asks instead of guessing when a request is ambiguous, unsupported or conflicting.')
        else:
            req=r['request']; p=r['plan']; v=r['verification']
            section('What the model understood','Check it against your words.')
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
            section('The line-up','Dressed by the solver from what the model understood.')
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
            section('What the model said','Unverified text: only the line-up above is checked.')
            with st.container(key='panel_said'):
                st.write(r['answer'])
            with st.expander('Research details · constraints, trace, verification'):
                st.metric('Execution time',f"{r['seconds']:.2f} s")
                st.json({'request':req,'trace':r['trace'],'verification':v})


def tryon_verdict(o):
    xs=[x for x in o.values() if x]
    if not xs: return 'An empty mannequin','Pick pieces on the right to dress it.',''
    forms={x['formality'] for x in xs}
    if len(forms)>1: return 'Mixed dress codes','REWEAR never pairs casual and formal pieces, so the solver would not choose this.',''
    missing=[LABELS[c].lower() for c in ('top','bottom','shoes') if not o.get(c)]
    scores=[]; rated=0
    for ca,cb in PAIR_TYPES:
        if o.get(ca) and o.get(cb):
            s=compat_matrix.score(o[ca],o[cb])
            if s is not None: rated+=1
            scores.append(s if s is not None else rule_score(o[ca],o[cb]))
    ai=''
    if scores:
        mean=1+4*sum(scores)/len(scores)
        ai=(f'AI pair score {mean:.1f} / 5 · {rated} of {len(scores)} pairs rated by the LLM' if rated
            else f'Colour-rule score {mean:.1f} / 5 · these pairs are not rated by the LLM yet')
    if missing: return 'Almost there','Add '+' and '.join(missing)+'.',ai
    w=max(x['warmth'] for x in xs)
    return f'{xs[0]["formality"].title()} · {WARMTH[w].lower()} warmth level',f'Fine for {"cold" if w==3 else "mild" if w==2 else "warm"} days.',ai


with closet_tab:
    page_title('Try it on.',f'{len(wardrobe)} pieces · {len(clean)} ready to wear. Dress the mannequin yourself and see how the AI rates the combination.')
    today_outfit=plan['outfits'][0] if (plan and plan['status']=='success') else {}
    left,right=st.columns([4,8],gap='large')
    with right, st.container(key='panel_tryon'):
        picks={}
        cols=st.columns(2)
        for k,cat in enumerate(ORDER):
            ids=[None]+[x['id'] for x in wardrobe if x['category']==cat]
            default=today_outfit.get(cat) if today_outfit.get(cat) in ids else None
            picks[cat]=cols[k%2].selectbox(LABELS[cat],ids,index=ids.index(default),key='try_'+cat,format_func=lambda i:'Nothing' if i is None else index[i]['name'])
        chosen={c:index[i] for c,i in picks.items() if i}
        title,line,ai=tryon_verdict(chosen)
        ai_html=f'<span class="ai">{esc(ai)}</span>' if ai else ''
        st.html(f'<div class="rw-verdict" aria-live="polite"><b>{esc(title)}</b><span>{esc(line)}</span>{ai_html}</div>')
    with left:
        st.html(room(chosen,'Your try-on','sm'))

    section('The closet',f'{len(clean)} ready · {len(due_wash)} in the wash · {len(never_worn)} never worn')
    a,b,c=st.columns([2,1,1],vertical_alignment='center')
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
                left_txt='' if item['remaining_wears'] is None else f"{item['remaining_wears']} wear{'s' if item['remaining_wears']!=1 else ''} left · "
                st.html(f'<div class="rw-item"><img alt="{esc(item["name"])}" src="{garment_svg(item)}"><b>{esc(item["name"])}</b>'
                        f'<small>{esc(LABELS[item["category"]])} · {esc(item["formality"].title())} · {WARMTH[item["warmth"]]}</small>'
                        f'<div class="meta">{pill}<span>{left_txt}worn {item["wear_count"]}×</span></div></div>')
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

    section('What the AI knows about your clothes')
    a,b=st.columns(2,gap='small')
    with a, st.container(key='panel_card_compat'):
        need=compat_matrix.calls_needed(wardrobe)
        st.html(f'<div class="rw-card"><h3>Pairs the AI rated</h3><p class="rw-big num">{compat_coverage:.0%}</p>'
                f'<div class="rw-meter"><i style="width:{compat_coverage*100:.0f}%"></i></div>'
                '<p>The local LLM rates how well two garments go together (1 to 5), in both orders to reduce position bias. '
                'Scores are cached and reused by every plan; pairs not rated use colour-harmony rules. Garments of different dress codes are never worn together, so they are not rated.</p></div>')
        if need and st.button(f'Rate {need} groups of pairs with the LLM (about {need*10//60+1} min on CPU)',key='rate_pairs'):
            bar=st.progress(0.0,text='Rating garment pairs…')
            try:
                compat_matrix.build(wardrobe,progress=lambda i,n:bar.progress(i/n,text=f'Rating garment pairs… {i}/{n}'))
                st.rerun()
            except Exception as e: st.error(f'The LLM could not rate the pairs: {e}. Ratings done so far are kept.')
        elif not need: st.html('<p class="rw-quiet">Every pair of your current wardrobe is rated.</p>')
    with b, st.container(key='panel_card_prefs'):
        st.html(f'<div class="rw-card"><h3>What it learned from you</h3><p class="num">Feedback received: {len(prefs.feedback)}. Soft preferences: they change which outfits are chosen, never which rules are respected.</p></div>')
        learned=prefs.describe(wardrobe)
        if not learned and not hard_excluded:
            st.html('<p class="rw-quiet">Nothing yet. Use <b>Feedback</b> under an outfit in Today: accept it, or say what you do not like.</p>')
        for k,d in enumerate(learned[:12]):
            x,y=st.columns([5,1],vertical_alignment='center')
            x.html(f'<p class="rw-status{"" if d["weight"]>0 else " bad"}"><span class="dot"></span>{esc(d["text"].capitalize())} <span class="rw-quiet">· weight {d["weight"]:+.1f} (soft)</span></p>')
            if y.button('Forget',key=f'forget_{k}'):
                prefs.forget(d['feature']); store.save_preferences(prefs); st.rerun()
        for i in hard_excluded:
            x,y=st.columns([5,1],vertical_alignment='center')
            x.html(f'<p class="rw-status bad"><span class="dot"></span>{esc(index[i]["name"])} is always left out <span class="rw-quiet">· hard, you confirmed it</span></p>')
            if y.button('Allow again',key='unexclude_'+i):
                prefs.remove_exclusion(i); store.save_preferences(prefs); st.rerun()

with history_tab:
    page_title('What you wore.',f'{len(history)} day{"s" if len(history)!=1 else ""} recorded · {len(never_worn)} of {len(wardrobe)} pieces never worn. The planner rotates the forgotten ones in first.')
    if not history:
        with st.container(key='panel_history_empty'):
            st.html('<p class="rw-quiet">Nothing recorded yet. Press <b>I wore this today</b> on today’s outfit.</p>')
    else:
        last=history[-1]
        worn={index[i]['category']:index[i] for i in last['items'] if i in index}
        a,b=st.columns([4,8],gap='large')
        with a, st.container(key='panel_card_last'):
            st.html(f'<div class="rw-card"><h3>{long_date(last["date"])}</h3><p>The last outfit you recorded.</p></div>'+room(worn,'Outfit worn on '+last['date'],'sm'))
        with b:
            st.dataframe([{'Date':h['date'],**{LABELS[index[i]['category']]:index[i]['name'] for i in h['items'] if i in index}} for h in reversed(history)],width='stretch',hide_index=True)
    a,b=st.columns(2)
    with a, st.container(key='panel_card_most'):
        top=[x for x in sorted(wardrobe,key=lambda x:-x['wear_count']) if x['wear_count']][:5]
        st.html('<div class="rw-card"><h3>Most worn</h3></div>')
        if top:
            peak=top[0]['wear_count']
            st.html('<ul class="rw-bars">'+''.join(f'<li><span>{esc(x["name"])}</span><b>{x["wear_count"]}×</b><i style="width:{x["wear_count"]/peak*100:.0f}%"></i></li>' for x in top)+'</ul>')
        else:
            st.html('<p class="rw-quiet">No wears recorded yet.</p>')
    with b, st.container(key='panel_card_never'):
        st.html(f'<div class="rw-card"><h3>Never worn</h3><p class="num">{len(never_worn)} of {len(wardrobe)} · waiting for a first outing.</p></div>')
        if never_worn:
            st.html('<ul class="rw-chips">'+''.join(f'<li>{esc(x["name"])}</li>' for x in never_worn)+'</ul>')
        else:
            st.html('<p class="rw-quiet">Everything has been worn at least once.</p>')

with about_tab:
    page_title('How a day gets dressed.','A language model reads, a solver chooses, a validator checks. The AI is used where it is strong (understanding words, judging which clothes go together) and kept away from what it does badly (keeping track of many rules at once).')
    steps=[('Read','The LLM compiles your words.','Your request becomes typed constraints: dress code per day, warmth, rain, garments to wear or skip, colours to avoid.'),
           ('Choose','CP-SAT plans the whole period.','Hard rules are never broken; LLM pair ratings, rotation and your learned preferences are optimised.'),
           ('Check','An independent validator.','Every rule is re-checked on the finished plan. If nothing fits, the solver names the conflict and the single changes that would fix it.')]
    st.html('<div class="rw-steps">'+''.join(f'<article style="background:{TONES[i+1][2]}"><h2>{a}</h2><h3>{b}</h3><p>{c}</p></article>' for i,(a,b,c) in enumerate(steps))+'</div>')

    section('Why the LLM does not pick the clothes','Measured on our WARDROBE-PLAN v2 benchmark.')
    bench=[('The LLM plans alone','Qwen2.5-7B picks every outfit · 33% of plans invent a garment',0,'0/21'),
           ('LLM plans + validator feedback','Two repair rounds · 19% of plans invent a garment',3,'3/21'),
           ('Hand-written rules on reworded requests','No LLM · perfect on template wording (21/21), brittle once the words change',8,'8/21'),
           ('REWEAR: LLM compiles, CP-SAT plans','One LLM call · no invented garment',15,'15/21'),
           ('REWEAR on reworded requests','Same requests, different wording',14,'14/21')]
    st.html('<div class="rw-bench">'+''.join(f'<div class="row{" us" if t.startswith("REWEAR") else ""}"><span><b>{esc(t)}</b><small>{esc(s)}</small></span>'
                                             f'<div class="bar"><i style="width:{n/21*100:.0f}%"></i></div><em>{n/21:.0%}</em></div>' for t,s,n,_ in bench)
            +'<p class="src">Share of requests with a correct outcome (every constraint satisfied, or infeasibility reported), on the 21 requests run by every system. '
             'Qwen2.5-7B through Ollama on a laptop CPU, 15 December 2026. Full tables in benchmark/results/comparison.md.</p></div>')

    section('How REWEAR plans an outfit')
    how=[('Sense','The forecast sets the warmth.','Real forecasts from Open-Meteo set the warmth needed each day, from the mean feels-like temperature. You can override it per day.'),
         ('Plan','A solver optimises the whole period.','Google OR-Tools CP-SAT chooses every day at once. Dress code, warmth, laundry limits, exclusions and repetition are hard constraints; garment compatibility, rotation of rarely worn pieces and your learned preferences are optimised. If no plan exists, it names the conflicting requirements and the single changes that would fix them.'),
         ('Learn','Your feedback shapes the next plans.','Accept or reject an outfit and say why. Preferences are soft: they change which outfits are chosen, never which rules are respected. Excluding a garment for good needs your explicit confirmation.'),
         ('Verify','A separate check reads the result.','An independent validator re-checks every rule on the finished plan. Only a plan that passes is shown as verified.'),
         ('Understand','Optional: plain language in.','In the Ask the AI tab a local LLM translates your words into the same constraints. Its free text is never treated as verified.'),
         ('Limits','What it does not promise.','Warmth is a simplified three-level scale, not a physical model. The plan assumes no laundry during the planned days. Verification covers the compiled rules, not whether the LLM understood every word.')]
    st.html('<div class="rw-how">'+''.join(f'<div><h3>{a}</h3><p class="d">{b}</p></div><div class="panel"><p>{c}</p></div>' for a,b,c in how)+'</div>')
    st.caption('REWEAR V6 · data stored locally in data/user/')
