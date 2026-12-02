"""Daily forecast from Open-Meteo (free, no API key) mapped to REWEAR warmth levels."""
import json, urllib.parse, urllib.request

GEOCODE_URL='https://geocoding-api.open-meteo.com/v1/search'
FORECAST_URL='https://api.open-meteo.com/v1/forecast'
HEADERS={'User-Agent':'rewear-prototype/0.2'}


def _get(url, params, opener=urllib.request.urlopen):
    req=urllib.request.Request(url+'?'+urllib.parse.urlencode(params),headers=HEADERS)
    try:
        with opener(req,timeout=15) as res: return json.load(res)
    except Exception as e: raise ValueError(f'Weather service unavailable: {e}') from e


def warmth_level(temperature):
    """Same scale as the planner: 1 mild >=18 C, 2 cool 10-17 C, 3 cold <10 C."""
    return 1 if temperature>=18 else 2 if temperature>=10 else 3


def geocode(city, opener=urllib.request.urlopen):
    if not city or not city.strip(): raise ValueError('Enter a city')
    data=_get(GEOCODE_URL,{'name':city.strip(),'count':1,'format':'json'},opener)
    if not data.get('results'): raise ValueError(f'City not found: {city}')
    r=data['results'][0]
    return dict(name=r['name'],country=r.get('country',''),latitude=r['latitude'],longitude=r['longitude'])


def forecast(latitude, longitude, days, opener=urllib.request.urlopen):
    """Return `days` daily entries starting today (local time of the location).

    The planning temperature is the mean of the daily feels-like min and max:
    a simple daytime estimate, not a clothing-physics model.
    """
    if not 1<=days<=7: raise ValueError('Forecast horizon must be 1-7 days')
    data=_get(FORECAST_URL,{'latitude':latitude,'longitude':longitude,'timezone':'auto','forecast_days':days,
        'daily':'temperature_2m_min,temperature_2m_max,apparent_temperature_min,apparent_temperature_max,precipitation_probability_max'},opener)
    d=data['daily']; out=[]
    for i,date in enumerate(d['time']):
        feels=(d['apparent_temperature_min'][i]+d['apparent_temperature_max'][i])/2
        out.append(dict(date=date,t_min=d['temperature_2m_min'][i],t_max=d['temperature_2m_max'][i],feels_like=round(feels,1),
            rain_probability=(d.get('precipitation_probability_max') or [None]*len(d['time']))[i],min_warmth=warmth_level(feels)))
    return out


def day_dates(day_names, today):
    """Dates of consecutive weekday names; the first day is its next occurrence from `today` (today included)."""
    import datetime as dt
    from schema import WEEKDAYS
    first=(WEEKDAYS.index(day_names[0])-today.weekday())%7
    return [today+dt.timedelta(days=first+i) for i in range(len(day_names))]


def apply_forecast(compiled, forecast_days, today):
    """Fill `min_warmth: null` (no temperature stated by the user) from the forecast.

    Returns (request, sources) where sources[i] is 'user', 'forecast' or 'default'.
    Days outside the forecast fall back to warmth 1 (mild), the documented default.
    Malformed input is returned unchanged so that schema.check_request reports it.
    """
    import copy
    try:
        days=compiled['days']; dates=day_dates([d['day'] for d in days],today)
    except (TypeError,KeyError,ValueError,IndexError):
        return compiled,[]
    by_date={f['date']:f for f in forecast_days or []}
    r=copy.deepcopy(compiled); sources=[]
    for d,date in zip(r['days'],dates):
        if d.get('min_warmth') is not None: sources.append('user'); continue
        f=by_date.get(date.isoformat())
        d['min_warmth']=f['min_warmth'] if f else 1
        sources.append('forecast' if f else 'default')
    return r,sources
