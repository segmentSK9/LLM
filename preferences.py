"""Preference learning from outfit feedback (accept / reject, with an optional reason).

Feedback is stored, turned into preference updates and used as SOFT terms of the CP-SAT objective:
    item:<id>              liking of one garment
    colour:<colour>        liking of a colour
    class:neutral|colourful liking of neutral vs colourful garments
    colour_pair:<c1>|<c2>  liking of a colour combination (worn together)
    pair:<id1>|<id2>       liking of two garments together
Weights are clipped to [-3, 3]. Subjective feedback NEVER changes hard constraints by itself:
"I don't want to wear this jacket again" adds a soft penalty and a *pending* exclusion that becomes
a hard exclusion only when the user confirms it (confirm_exclusion).

Extraction: keyword rules (English and French) first; an optional LLM extractor (structured JSON,
validated against the wardrobe) is used only when the rules find nothing.
"""
import json, re
from itertools import combinations
from compatibility import NEUTRALS

CLIP=3.0
STEP=dict(item=1.5,colour=1.0,klass=1.0,colour_pair=1.0,verdict=0.2)
COLOURS={'white':'white','blanc':'white','blanche':'white','black':'black','noir':'black','noire':'black','grey':'grey','gray':'grey','gris':'grey','grise':'grey',
         'navy':'navy','marine':'navy','cream':'cream','crème':'cream','creme':'cream','blue':'blue','bleu':'blue','bleue':'blue','olive':'olive','kaki':'khaki','khaki':'khaki',
         'brown':'brown','marron':'brown','camel':'camel','beige':'beige','red':'red','rouge':'red','green':'green','vert':'green','verte':'green','pink':'pink','rose':'pink',
         'yellow':'yellow','jaune':'yellow','orange':'orange','purple':'purple','violet':'purple','violette':'purple','burgundy':'burgundy','bordeaux':'burgundy','charcoal':'charcoal'}
CATEGORY_WORDS={'jacket':r'jacket|coat|blazer|parka|veste|manteau|blouson|outerwear',
                'shoes':r'shoes?|sneakers?|trainers?|boots?|loafers?|chaussures?|baskets?|bottes?|mocassins?',
                'top':r'top|shirt|t-?shirt|tee|sweater|jumper|knit|pull|chemise|haut',
                'bottom':r'trousers|pants|jeans|chinos|skirt|shorts|pantalon|jean|jupe'}
NEGATIVE=r"\b(don'?t|do not|dislike|hate|ugly|not|never|no more|avoid|stop|too|n'aime|aime pas|d[ée]teste|moche|jamais|[ée]vite|ne veux plus)\b"
POSITIVE=r"\b(like|love|prefer|great|nice|good|more|j'aime|aime|adore|pr[ée]f[èe]re|bien|plus de)\b"
PERMANENT=r"\b(again|anymore|any more|ever|never|plus jamais|jamais plus|ne veux plus|d[ée]finitivement)\b"
COMBINATION=r"\b(combination|combo|together|match\w*|mix|association|ensemble|m[ée]lange|assortiment)\b"


def _has(p, t): return re.search(p,t,re.I) is not None


def _pair_key(a, b): return '|'.join(sorted((a,b)))


def extract_rules(text, outfit_items, wardrobe):
    """Preference updates from a feedback sentence: list of (feature, delta), plus garment IDs the user may want excluded for good."""
    t=(text or '').lower().strip(); ops=[]; permanent=[]
    if not t: return ops,permanent
    # Each clause carries its own sentiment: in "Too bright for me, I prefer neutral colours" the negative "too" belongs
    # to "bright", not to "neutral" (found by the persona experiment: the whole sentence used to penalise neutrals).
    clauses=[c for c in re.split(r"[.,;!?]+|\bbut\b|\bmais\b",t) if c.strip()]
    if len(clauses)>1:
        for c in clauses:
            o,pm=extract_rules(c,outfit_items,wardrobe); ops+=o; permanent+=[i for i in pm if i not in permanent]
        if _has(PERMANENT,t):  # "I don't like these shoes, never again": permanence applies to the garments rejected in the sentence
            permanent+=[f[5:] for f,d in ops if f.startswith('item:') and d<0 and f[5:] not in permanent]
        return ops,permanent
    negative=_has(NEGATIVE,t) and not _has(r"\b(i like|i love|j'aime bien|j'adore)\b",t)
    sign=-1 if negative else 1 if _has(POSITIVE,t) else -1  # feedback without clear sentiment is a complaint
    if _has(r'\bneutr',t):
        ops.append(('class:neutral',STEP['klass']*sign)); ops.append(('class:colourful',-STEP['klass']*sign))
        return ops,permanent
    if _has(r'\b(colou?rful|bright|flashy|vives?|color[ée]e?s?|flashy)\b',t):
        ops.append(('class:colourful',STEP['klass']*sign)); return ops,permanent
    named=[x for x in wardrobe if x['name'].lower() in t]
    refs=[x for x in outfit_items for cat,p in CATEGORY_WORDS.items() if x['category']==cat and _has(r'\b('+p+r')\b',t)]
    items={x['id']:x for x in named+refs}
    colours=sorted({c for w,c in COLOURS.items() if re.search(r'\b'+w+r'\b',t)})
    if _has(COMBINATION,t) or (_has(r'\b(colou?rs?|couleurs?)\b',t) and not colours and not items):
        cols=colours if len(colours)>=2 else sorted({x['color'].lower() for x in outfit_items})
        ops+=[('colour_pair:'+_pair_key(a,b),STEP['colour_pair']*sign) for a,b in combinations(cols,2)]
        return ops,permanent
    for x in items.values():
        ops.append(('item:'+x['id'],STEP['item']*sign))
        if sign<0 and _has(PERMANENT,t): permanent.append(x['id'])
    if not items:
        ops+=[('colour:'+c,STEP['colour']*sign) for c in colours]
    return ops,permanent


LLM_SCHEMA={'type':'object','properties':{'preferences':{'type':'array','items':{'type':'object','properties':{
    'kind':{'type':'string','enum':['garment','colour','neutral_colours','colour_combination']},
    'target':{'type':'string'},'sentiment':{'type':'string','enum':['like','dislike']},'permanent':{'type':'boolean'}},
    'required':['kind','target','sentiment','permanent'],'additionalProperties':False}}},'required':['preferences'],'additionalProperties':False}


def extract_llm(text, outfit_items, wardrobe, client=None):
    """LLM extraction, validated: unknown garments or colours are discarded, never invented."""
    import llm
    client=client or llm.chat_json
    system=('Extract clothing preferences from user feedback on an outfit. kind garment: target is the garment ID from the outfit or wardrobe; '
            'colour: target is a colour name; neutral_colours: target "neutral"; colour_combination: target "c1+c2". '
            'permanent is true only if the user says never/again about a garment. Return an empty list if there is no preference.')
    user='Outfit: '+json.dumps([{k:x[k] for k in ('id','name','category','color')} for x in outfit_items])+'\nWardrobe IDs: '+', '.join(x['id'] for x in wardrobe)+'\nFeedback: '+text
    data=json.loads(client([{'role':'system','content':system},{'role':'user','content':user}],LLM_SCHEMA))
    ids={x['id'] for x in wardrobe}; ops=[]; permanent=[]
    for p in data.get('preferences',[]):
        sign=1 if p.get('sentiment')=='like' else -1; target=str(p.get('target','')).strip().lower()
        if p.get('kind')=='garment':
            match=next((i for i in ids if i.lower()==target),None)
            if match:
                ops.append(('item:'+match,STEP['item']*sign))
                if sign<0 and p.get('permanent'): permanent.append(match)
        elif p.get('kind')=='colour' and COLOURS.get(target,target) in set(COLOURS.values()):
            ops.append(('colour:'+COLOURS.get(target,target),STEP['colour']*sign))
        elif p.get('kind')=='neutral_colours':
            ops+=[('class:neutral',STEP['klass']*sign),('class:colourful',-STEP['klass']*sign)]
        elif p.get('kind')=='colour_combination':
            cols=[COLOURS.get(c.strip(),c.strip()) for c in re.split(r'[+&,/]| and | et ',target)]
            cols=[c for c in cols if c in set(COLOURS.values())]
            if len(cols)>=2: ops+=[('colour_pair:'+_pair_key(a,b),STEP['colour_pair']*sign) for a,b in combinations(sorted(set(cols)),2)]
    return ops,permanent


class Preferences:
    def __init__(self, data=None):
        data=data or {}
        self.weights=dict(data.get('weights',{})); self.feedback=list(data.get('feedback',[]))
        self.pending=list(data.get('pending_exclusions',[])); self.hard_exclusions=list(data.get('hard_exclusions',[]))

    def to_dict(self):
        return dict(weights=self.weights,feedback=self.feedback,pending_exclusions=self.pending,hard_exclusions=self.hard_exclusions)

    # ---------- used by the planner (soft terms) ----------
    def item_score(self, x):
        c=x['color'].lower(); w=self.weights
        return w.get('item:'+x['id'],0)+w.get('colour:'+c,0)+w.get('class:neutral' if c in NEUTRALS else 'class:colourful',0)

    def pair_score(self, a, b):
        w=self.weights
        return w.get('colour_pair:'+_pair_key(a['color'].lower(),b['color'].lower()),0)+w.get('pair:'+_pair_key(a['id'],b['id']),0)

    def __bool__(self): return bool(self.weights)

    # ---------- learning ----------
    def update(self, ops):
        for feature,delta in ops:
            v=max(-CLIP,min(CLIP,self.weights.get(feature,0)+delta))
            if abs(v)<1e-9: self.weights.pop(feature,None)
            else: self.weights[feature]=round(v,3)

    def add_feedback(self, outfit, verdict, text, wardrobe, date=None, llm_extractor=None):
        """Record feedback on an outfit and learn from it. Returns the applied updates and pending exclusions."""
        if verdict not in ('accept','reject'): raise ValueError('verdict must be accept or reject')
        index={x['id']:x for x in wardrobe}
        items=[index[outfit[c]] for c in ('top','bottom','shoes','jacket') if outfit.get(c) in index]
        sign=1 if verdict=='accept' else -1
        ops=[('pair:'+_pair_key(a['id'],b['id']),STEP['verdict']*sign) for a,b in combinations(items,2)]
        extracted,permanent=extract_rules(text,items,wardrobe)
        source='rules'
        if text and text.strip() and not extracted and llm_extractor:
            try: extracted,permanent=llm_extractor(text,items,wardrobe); source='llm'
            except Exception: extracted,permanent=[],[]; source='none (LLM failed)'
        ops+=extracted
        self.update(ops)
        for i in permanent:
            if i not in self.pending and i not in self.hard_exclusions: self.pending.append(i)
        self.feedback.append(dict(date=date,verdict=verdict,text=text or '',outfit={k:outfit.get(k) for k in ('day','top','bottom','shoes','jacket')},
                                  updates=[list(o) for o in ops],extraction=source,pending=permanent))
        return dict(updates=ops,pending=permanent,extraction=source)

    def confirm_exclusion(self, item_id):
        """Explicit user confirmation: turn a pending request into a hard exclusion."""
        if item_id in self.pending: self.pending.remove(item_id)
        if item_id not in self.hard_exclusions: self.hard_exclusions.append(item_id)

    def dismiss_exclusion(self, item_id):
        if item_id in self.pending: self.pending.remove(item_id)

    def remove_exclusion(self, item_id):
        if item_id in self.hard_exclusions: self.hard_exclusions.remove(item_id)

    def forget(self, feature):
        self.weights.pop(feature,None)

    def describe(self, wardrobe):
        """Human-readable learned preferences, strongest first."""
        name={x['id']:x['name'] for x in wardrobe}; out=[]
        for f,v in sorted(self.weights.items(),key=lambda kv:-abs(kv[1])):
            kind,_,key=f.partition(':')
            if kind=='item': what=name.get(key,key)
            elif kind=='colour': what=key+' garments'
            elif kind=='class': what=key+' colours'
            elif kind=='colour_pair': what=key.replace('|',' with ')
            else: what=' with '.join(name.get(i,i) for i in key.split('|'))
            out.append(dict(feature=f,text=('likes ' if v>0 else 'avoids ')+what,weight=v))
        return out
