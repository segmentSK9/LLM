"""Deterministic checks around the LLM (English and French keywords).

precheck(): refuse requests that are ambiguous or unsupported BEFORE calling the model, because
small local models tend to invent a plan instead of asking for clarification.
grounding_warnings(): flag compiled constraints that the request text does not support, so a
plan that is 'valid' against a misread request is not presented as what the user asked for.
Both are keyword heuristics: they catch the common cases, not every possible misreading.
"""
import re

def _has(pattern, text):
    return re.search(pattern, text, re.I) is not None

FAVOURITE=r"\b(favou?rite|usual|same (outfit )?as (last|before|yesterday)|pr[ée]f[ée]r[ée]e?s?|habituel(le)?s?|comme d'habitude)\b"
WEATHER_GEAR=r"\b(umbrella|snow\w*|parapluie|neige\w*)\b"  # rain is supported since schema v2 (waterproof jacket); snow and umbrellas are not
RAIN=r"\b(rain\w*|showers?|wet|waterproof|pluie|pluvieu\w*|pleu\w*|averses?|imperm[ée]able)\b"
AESTHETIC=r"\b(match(ing|es)?|colou?r[- ]coordinated|stylish|trendy|assortie?s?|styl[ée]e?s?|[àa] la mode)\b"
LONG=r"\b(month|mois|fortnight|quinzaine|two weeks|deux semaines|year|ann[ée]e)\b"
NUMBER_WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'fourteen':14,'thirty':30,
              'un':1,'une':1,'deux':2,'trois':3,'quatre':4,'cinq':5,'six':6,'sept':7,'huit':8,'neuf':9,'dix':10,'quinze':15,'trente':30}
COUNT=r"\b(\d+|"+'|'.join(NUMBER_WORDS)+r")\s+(\w+\s+)?(days?|outfits?|jours?|tenues?|weeks?|semaines?)\b"
BOTH=r"\b(both|at the same time|[àa] la fois|en m[êe]me temps)\b"
VAGUE=r"\b(appropriate(ly)?|suitabl[ey]|properly|appropri[ée]e?s?|adapt[ée]e?s?|comme il faut|correctement)\b"
FORMAL=r"\b(formal\w*|interview\w*|meeting\w*|wedding\w*|office|business|work(ing)?|job|suit|smart|chic|dress(y|ed up)|presentation\w*|ceremon\w*|funeral\w*|conference\w*|client\w*|gala|formel\w*|entretien\w*|r[ée]union\w*|mariage\w*|bureau|travail|boulot|costume|habillée?s?|[ée]l[ée]gant\w*|c[ée]r[ée]monie\w*|enterrement\w*|pr[ée]sentation\w*|soutenance\w*)\b"
CASUAL=r"\b(casual\w*|relax\w*|weekend|d[ée]contract[ée]e?s?|tranquille)\b"
TEMPERATURE=r"(-?\d+\s*(°|º|deg|degrees?|degr[ée]s?|c\b))|\b(cold\w*|cool|chilly|freezing|warm\w*|hot|mild|heat\w*|froid\w*|frais|fra[îi]che|gel\w*|chaud\w*|doux|douce|canicule|glacial\w*)\b"
DAYS=r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|today|tomorrow|tonight|week\w*|aujourd'hui|demain|semaine|week-end)\b"
EXCLUDE=r"\b(exclude\w*|without|except|not|no|don't|avoid\w*|skip|sans|pas|sauf|[ée]vite\w*|exclu\w*)\b"


def _count(text):
    m=re.search(COUNT, text, re.I)
    if not m: return None
    n=m.group(1).lower(); n=int(n) if n.isdigit() else NUMBER_WORDS[n]
    return n*7 if m.group(3).lower().startswith(('week','semaine')) else n


def precheck(text, max_days=7):
    """Return a clarification message if the request cannot be planned as written, else None."""
    t=text.strip()
    if not t: return 'Please describe the days you want outfits for.'
    if _has(FAVOURITE, t):
        return "Ambiguous reference: REWEAR does not know which outfit you mean (it has no 'favourite' or 'usual' outfit). Name the garments or describe the days, the occasion and the temperature."
    if _has(WEATHER_GEAR, t):
        return 'Unsupported constraint: garments have a warmth level, a dress code and a waterproof flag for rain, but snow protection or an umbrella cannot be guaranteed. Remove that requirement or state the temperature instead.'
    if _has(AESTHETIC, t):
        return 'Unsupported constraint: REWEAR does not score colours or style, so it cannot guarantee matching or stylish outfits. You can exclude specific garments instead.'
    n=_count(t)
    if _has(LONG, t) or (n is not None and n>max_days):
        return f'Too many days: REWEAR plans 1 to {max_days} consecutive days. Ask for a week or less.'
    if n==0: return 'Please ask for at least one day.'
    if _has(BOTH, t) and _has(FORMAL, t) and _has(CASUAL, t):
        return 'Conflicting constraints: one day cannot be both casual and formal. Choose one dress code per day.'
    if _has(VAGUE, t) and not (_has(FORMAL, t) or _has(CASUAL, t) or _has(TEMPERATURE, t) or _has(DAYS, t) or n):
        return "Too vague: 'appropriate' for what? Say which days, the occasion (casual or formal, e.g. an interview) or the temperature."
    return None


def grounding_warnings(text, request, sources, wardrobe):
    """Constraints in the compiled request that the user's words do not support (empty list = all grounded)."""
    warnings=[]
    formal=[d['day'] for d in request['days'] if d['formality']=='formal']
    if formal and not _has(FORMAL, text):
        warnings.append(f"{', '.join(formal)} set to formal, but your request mentions no formal occasion.")
    stated=[d['day'] for d,s in zip(request['days'],sources) if s=='user']
    if stated and not _has(TEMPERATURE, text):
        warnings.append(f"A warmth level was set for {', '.join(stated)}, but your request gives no temperature.")
    items={x['id']:x for x in wardrobe}
    low=text.lower()
    for i in request['forbidden_item_ids']:
        x=items.get(i,{})
        words=[w for w in re.findall(r'\w+',(x.get('name','')+' '+x.get('color','')+' '+x.get('category','')).lower()) if len(w)>2]
        if not (i.lower() in low or (_has(EXCLUDE, text) and any(w in low for w in words))):
            warnings.append(f"{x.get('name',i)} ({i}) is left out, but your request does not seem to exclude it.")
    if not request['avoid_same_bottom_consecutive_days'] and not _has(r'\b(repeat\w*|same|again|r[ée]p[ée]t\w*|m[êe]me|encore)\b', text):
        warnings.append('Repeated trousers on consecutive days are allowed, but your request does not ask for that.')
    rainy=[d['day'] for d in request['days'] if d.get('rain')]
    if rainy and not _has(RAIN, text):
        warnings.append(f"{', '.join(rainy)} set to rainy, but your request does not mention rain.")
    for c in request.get('forbidden_colours',[]):
        if not re.search(r'\b'+re.escape(c.lower()),low) and not _has(r'\b(colou?r|couleur)',text):
            warnings.append(f"{c} garments are left out, but your request does not name that colour.")
    for q in request.get('required_items',[]):
        x=items.get(q['item_id'],{})
        words=[w for w in re.findall(r'\w+',(x.get('name','')+' '+x.get('category','')).lower()) if len(w)>2]
        if not any(w in low for w in words):
            warnings.append(f"{x.get('name',q['item_id'])} is required, but your request does not seem to mention it.")
    if request.get('include_least_worn') and not _has(r'\b(least|rarely|less|seldom|moins|rarement)\b',text):
        warnings.append('Least-worn garments are required, but your request does not ask for them.')
    if not (_has(DAYS, text) or _count(text)) and len(request['days'])!=3:
        warnings.append(f"{len(request['days'])} days planned, but your request names no days or number (default is 3).")
    return warnings
