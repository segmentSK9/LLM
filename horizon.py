"""Deterministic resolution of the planning horizon (number of days and first day) from the request text.

Small local models follow the day-count rules unreliably ("Plan three outfits: Tuesday interview" often
becomes Tuesday-Wednesday). When the text states a number of outfits/days, Python fixes the horizon:
  number of days  = the stated number ("three outfits", "5 days", "the whole week" = 7)
  first day       = the stated start ("starting tomorrow", "from Friday", "à partir de demain");
                    otherwise today, unless a weekday mentioned in the text would fall outside the plan,
                    in which case the first mentioned weekday.
The LLM's per-day constraints are kept for the days it planned; added days get the dress code the
LLM gave to days the text does not name (or casual) and warmth null (filled from the forecast).
Nothing changes when the text states no number, or when a day the text names would be dropped.
"""
import re
from schema import WEEKDAYS
from guard import COUNT, NUMBER_WORDS

FR=['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche']
DAY_WORD={**{d.lower():i for i,d in enumerate(WEEKDAYS)},**{d:i for i,d in enumerate(FR)}}
ROW=r"\s*(in a row|running|de suite|d'affil[ée]e|cons[ée]cutifs)"
START=r"\b(starting|from|beginning|à partir d[e']|a partir d[e']|des|dès|de)\s*(today|tomorrow|aujourd'hui|demain|"+'|'.join(DAY_WORD)+r")\b"


def stated_days(text):
    for m in re.finditer(COUNT,text,re.I):
        if re.match(ROW,text[m.end():],re.I): continue  # "two days in a row" is about repetition, not the horizon
        n=m.group(1).lower(); n=int(n) if n.isdigit() else NUMBER_WORDS[n]
        return n*7 if m.group(3).lower().startswith(('week','semaine')) else n
    if re.search(r"\b(whole|entire|full) week\b|\btoute la semaine\b",text,re.I): return 7
    return None


def _offset(word, today):
    w=word.lower()
    if w in ('today',"aujourd'hui"): return 0
    if w in ('tomorrow','demain'): return 1
    return (DAY_WORD[w]-today.weekday())%7


def mentioned(text, today):
    return [_offset(m.group(0),today) for m in re.finditer(r'\b('+'|'.join(DAY_WORD)+r')\b',text,re.I)]


def normalize_horizon(text, compiled, today):
    """Return (compiled, changed). `compiled` is the LLM output before forecast filling."""
    try: names=[d['day'] for d in compiled['days']]
    except (TypeError,KeyError): return compiled,False
    n=stated_days(text)
    if n is None or not 1<=n<=7: return compiled,False
    m=re.search(START,text,re.I); days=mentioned(text,today)
    if m: start=_offset(m.group(2),today)
    elif all(o<n for o in days): start=0
    else: start=min(days)
    target=[WEEKDAYS[(today.weekday()+start+i)%7] for i in range(n)]
    if target==names: return compiled,False
    named={WEEKDAYS[(today.weekday()+o)%7] for o in days}
    if any(d in named and d not in target for d in names): return compiled,False  # never drop a day the user named
    by_day={d['day']:d for d in compiled['days'] if isinstance(d,dict) and 'day' in d}
    generic=[d['formality'] for d in compiled['days'] if isinstance(d,dict) and d.get('day') not in named and d.get('formality') in ('casual','formal')]
    default=max(set(generic),key=generic.count) if generic else 'casual'
    out=dict(compiled); out['days']=[by_day.get(t,dict(day=t,formality=default,min_warmth=None)) for t in target]
    return out,True


EVENT=(r"\b(formal\w*|interview\w*|meeting\w*|wedding\w*|ceremon\w*|funeral\w*|conference\w*|presentation\w*|gala|"
       r"formel\w*|entretien\w*|r[ée]union\w*|mariage\w*|c[ée]r[ée]monie\w*|enterrement\w*|pr[ée]sentation\w*|soutenance\w*)\b")
NEG=r"\b(no|not|without|cancel\w*|pas|sans|annul\w*)\b"


def anchor_formality(text, compiled, today):
    """Return (compiled, changed_days). A clause that names exactly one day and a formal event ("I have a job
    interview on Wednesday") makes that day formal. Only casual -> formal, never the reverse, and only for
    days already in the plan; clauses with a negation are ignored."""
    try: days=compiled['days']
    except (TypeError,KeyError): return compiled,[]
    want=set()
    for clause in re.split(r"[.;!?\n]|,\s*(?:and|et|but|mais)\b",text):
        if not re.search(EVENT,clause,re.I) or re.search(NEG,clause,re.I): continue
        offs=set(mentioned(clause,today))
        if len(offs)==1: want.add(WEEKDAYS[(today.weekday()+offs.pop())%7])
    changed=[d['day'] for d in days if isinstance(d,dict) and d.get('day') in want and d.get('formality')=='casual']
    if not changed: return compiled,[]
    out=dict(compiled); out['days']=[dict(d,formality='formal') if isinstance(d,dict) and d.get('day') in changed else d for d in days]
    return out,changed
