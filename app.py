import copy
import html
import json
import base64
import streamlit as st
from agent import run_agent, run_structured, WARDROBE
from examples import EXAMPLES

st.set_page_config(page_title='REWEAR — The wardrobe studio', page_icon='🌿', layout='wide')
st.markdown('''<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@500;600&display=swap');
.stApp {background:#faf8f3;color:#263a32;font-family:'DM Sans',sans-serif;}
[data-testid="stHeader"] {background:transparent;}
[data-testid="stSidebar"] {background:#e9ede5;}
.block-container {max-width:1200px;padding-top:2rem;padding-bottom:3rem;}
h1,h2,h3 {color:#263a32 !important; font-family:'Playfair Display',Georgia,serif !important;}
[data-testid="stMarkdownContainer"] p {line-height:1.55;}
.hero {background:#244238;color:#fffaf0;border-radius:22px;padding:30px 35px;margin-bottom:20px;}
.hero h1 {font-size:3.4rem;color:#fffaf0 !important;margin:5px 0;line-height:1.1;letter-spacing:-2px;}
.kicker {font-size:11px;letter-spacing:3px;font-weight:700;text-transform:uppercase;}
.hero p {color:#e1e8dc;margin-bottom:0;}
.step {font-size:11px;letter-spacing:2px;color:#657b69;font-weight:700;margin-top:18px;}
.garment {background:#f0ede5;border-radius:12px;padding:10px;min-height:144px;text-align:center;margin-bottom:8px;}
.garment img {height:76px;width:100%;object-fit:contain;}
.garment strong {display:block;font-size:13px;color:#263a32;}
.garment small {color:#52645a;font-size:11px;}
.dayhead {border-bottom:1px solid #dddcd2;padding-bottom:10px;margin-bottom:12px;}
.dayhead b {font-family:Georgia,serif;font-size:23px;color:#263a32;}
.dayhead span {display:block;font-size:12px;color:#657b69;}
.stButton > button[kind="primary"] {background:#244238;color:white;border:0;border-radius:12px;min-height:48px;}
[data-testid="stMetric"] {background:#fffdf7;border:1px solid #e4e4d9;border-radius:12px;padding:12px;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#dedfd4;}
</style>''', unsafe_allow_html=True)

COLORS={'white':'#fffdf7','navy':'#34465b','cream':'#d8c6a2','blue':'#6886a1','black':'#343638','grey':'#929698','olive':'#777b4f','brown':'#855d45','camel':'#ba9367'}
LABELS={'top':'Top','bottom':'Trousers','shoes':'Shoes','jacket':'Outerwear'}
WARMTH={1:'Light',2:'Moderate',3:'Warm'}

def garment_svg(item):
    color=COLORS.get(item['color'],'#aaa')
    cat=item['category']; name=item['name'].lower()
    stroke='#6c746c'
    if cat=='bottom':
        shape=f'<path d="M30 10 H90 L98 91 H66 L60 43 L54 91 H22 Z" fill="{color}" stroke="{stroke}"/><path d="M30 21 H90 M60 21 V37 M34 23 L43 35 M86 23 L77 35" fill="none" stroke="{stroke}"/>'
    elif cat=='shoes':
        shape=''.join(f'<path d="M{x} 32 Q{x+12} 25 {x+24} 45 L{x+33} 60 Q{x+47} 63 {x+45} 77 H{x} Z" fill="{color}" stroke="{stroke}"/><path d="M{x} 77 H{x+45} V83 H{x} Z" fill="#d2c9b6" stroke="{stroke}"/>' for x in (10,64))
    else:
        short='tee' in name
        shape=f'<path d="M38 12 L51 7 Q60 20 69 7 L82 12 L111 33 L{94 if short else 103} {49 if short else 83} L83 40 V92 H37 V40 L{26 if short else 17} {49 if short else 83} L9 33 Z" fill="{color}" stroke="{stroke}"/>'
        if cat=='jacket' or 'shirt' in name:
            shape+=f'<path d="M51 7 L47 28 L60 20 L73 28 L69 7 M60 20 V92" fill="none" stroke="{stroke}"/>'
        if 'striped' in name:
            shape+=''.join(f'<path d="M38 {y} H82" stroke="#f8f5ea" stroke-width="3"/>' for y in range(32,90,10))
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 100">{shape}</svg>'
    return 'data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()

def garment_card(item):
    st.markdown(f'<div class="garment"><img alt="Illustration" src="{garment_svg(item)}"><strong>{html.escape(item["name"])}</strong><small>{html.escape(LABELS[item["category"]])} · {html.escape(item["formality"].title())} · {WARMTH[item["warmth"]]}</small></div>',unsafe_allow_html=True)

wardrobe=copy.deepcopy(WARDROBE)
index={x['id']:x for x in wardrobe}
with st.sidebar:
    st.markdown('### Your closet')
    st.caption('Choose items that are in the laundry or unavailable.')
    unavailable=st.multiselect('Unavailable garments',list(index),format_func=lambda i:index[i]['name'])
    for item in wardrobe:
        item['available']=item['available'] and item['id'] not in unavailable
    st.metric('Available pieces',f"{sum(x['available'] for x in wardrobe)} / {len(wardrobe)}")
    st.divider()
    st.markdown('### AI settings')
    mode=st.radio('Planning method',['Structured LLM + Python tools','Experimental native tool calling'],format_func=lambda x:'Reliable · Structured LLM' if x.startswith('Structured') else 'Research · Native tool calling')
    st.caption('Reliable mode uses a real LLM to compile constraints. Research mode lets the LLM select tools itself.')
    st.caption('Local LLM via Ollama · No simulated output')

st.markdown('<div class="hero"><div class="kicker">The wardrobe studio / 01</div><h1>re.wear.</h1><p>Wear what you own. Wear it differently.<br>Your AI-powered three-day outfit planner.</p></div>',unsafe_allow_html=True)
for col,(value,label) in zip(st.columns(3),[(len(wardrobe),'Wardrobe pieces'),(3,'Days to plan'),(2,'LLM approaches')]):
    col.metric(label,value)
planner_tab, closet_tab, about_tab=st.tabs(['Your planner','Explore wardrobe','How it works'])
with planner_tab:
    st.markdown('<div class="step">01 / YOUR REQUEST</div>',unsafe_allow_html=True)
    st.subheader('What does your week look like?')
    st.caption('Tell us your occasions, temperatures and any items you want to avoid.')
    example=st.selectbox('Start with an example',list(EXAMPLES))
    query=st.text_area('Describe your next three days',EXAMPLES[example][0],key='request_'+example,height=140)
    if st.button('Create my outfits',type='primary',use_container_width=True,disabled=not query.strip()):
        st.session_state.pop('result',None)
        try:
            with st.spinner('Your LLM is interpreting your request and planning outfits…'):
                result=(run_structured if mode.startswith('Structured') else run_agent)(query,wardrobe)
            st.session_state['result']=(query,tuple(unavailable),mode,result)
        except Exception as e:
            st.error(f'Could not complete the LLM session: {e}')
            st.caption('Check that Ollama is running and the model in .env is installed.')
    if 'result' in st.session_state:
        q,u,m,r=st.session_state['result']
        if (q,u,m)!=(query,tuple(unavailable),mode):
            st.info('Your request or settings changed. Create a new plan to see updated results.')
        else:
            st.markdown('<div class="step">02 / UNDERSTOOD REQUEST</div>',unsafe_allow_html=True)
            st.subheader('What your AI understood')
            req=r['request']; p=r['plan']; v=r['verification']
            if req:
                for col,d in zip(st.columns(3),req['days']):
                    with col:
                        with st.container(border=True):
                            st.markdown('**'+d['day']+'**')
                            st.write(d['formality'].title()+' · '+WARMTH[d['min_warmth']])
                st.caption(('No consecutive trouser repeats' if req['avoid_same_bottom_consecutive_days'] else 'Trouser repeats allowed')+' · Excluded: '+(', '.join(index.get(i,{'name':i})['name'] for i in req['forbidden_item_ids']) or 'None'))
                st.info('Check that these interpreted constraints match your original request.')
            else:
                st.warning('The LLM did not compile a valid request. Try rephrasing it.')
            st.markdown('<div class="step">03 / YOUR OUTFIT EDIT</div>',unsafe_allow_html=True)
            st.subheader('Three days, your own clothes')
            if p and p['status']=='infeasible':
                st.error(p['message'])
            elif p and v and v['valid']:
                st.success('All compiled constraints passed independent verification.')
                for col,o in zip(st.columns(3),p['outfits']):
                    with col:
                        with st.container(border=True):
                            d=next((d for d in req['days'] if d['day']==o['day']),{}) if req else {}
                            st.markdown(f'<div class="dayhead"><b>{html.escape(o["day"])}</b><span>{html.escape(d.get("formality", "").title())} · {WARMTH.get(d.get("min_warmth"), "")}</span></div>',unsafe_allow_html=True)
                            for cat in LABELS:
                                if o.get(cat):
                                    garment_card(index[o[cat]])
                            if not o.get('jacket'):
                                st.caption('No outerwear required by the plan.')
                st.caption('Garment illustrations are schematic, not actual photos.')
                st.download_button('Download verified plan (JSON)',json.dumps(p,indent=2),'plan.json',mime='application/json')
            else:
                st.warning('No independently verified outfit plan is available.')
            st.markdown('**Session feedback**')
            st.write(r['answer'])
            st.caption('Session feedback may contain unverified LLM text. Only the verified plan above is authoritative.')
            st.markdown('<div class="step">04 / RESEARCH DETAILS</div>',unsafe_allow_html=True)
            a,b=st.columns(2)
            a.metric('Execution time',f"{r['seconds']:.2f} s")
            b.metric('Recorded tool steps',len(r['trace']))
            with st.expander('Compiled constraints · JSON'):
                if req is not None:
                    st.json(req)
                else:
                    st.info('No valid constraints compiled.')
            with st.expander('Execution trace · LLM and Python tools'):
                st.json(r['trace'])
            with st.expander('Independent verification · raw result'):
                if v is not None:
                    st.json(v)
                else:
                    st.info('No verification result.')
with closet_tab:
    st.subheader('The capsule collection')
    st.caption('18 synthetic wardrobe items. Availability is controlled in the sidebar.')
    category=st.selectbox('Filter by category',['All']+list(LABELS),format_func=lambda x:LABELS.get(x,x))
    items=[x for x in wardrobe if category=='All' or x['category']==category]
    for start in range(0,len(items),4):
        for col,item in zip(st.columns(4),items[start:start+4]):
            with col:
                garment_card(item)
                st.caption(('Available' if item['available'] else 'Unavailable')+' · '+item['id'])
    with st.expander('Wardrobe data · technical view'):
        st.dataframe(wardrobe,use_container_width=True)
with about_tab:
    st.subheader('Language meets verified planning')
    st.markdown('**01 — Understand:** A real LLM translates natural language into structured constraints.\n\n**02 — Plan:** Python searches combinations of owned garments.\n\n**03 — Verify:** An independent validator checks the compiled rules.\n\n**04 — Explain:** The interface shows the result or a failure, without silently relaxing constraints.')
    st.info('Verification guarantees only the compiled rules, not that the LLM understood every original requirement. Native tool calling is an experimental comparison mode.')
    st.caption('REWEAR · CC3 · Theory and Practical Applications of Large Language Models')
