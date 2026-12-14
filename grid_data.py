"""Public Fraunhofer Energy-Charts data and strict CSV validation."""
import io
import numpy as np
import pandas as pd
import requests

API='https://api.energy-charts.info/'
COLS=['timestamp','demand_mw','renewables_mw']


def validate_hourly(df):
    if not set(COLS).issubset(df.columns): raise ValueError('CSV requires timestamp,demand_mw,renewables_mw.')
    df=df[COLS].copy()
    df['timestamp']=pd.to_datetime(df.timestamp,utc=True,errors='raise')
    for c in COLS[1:]: df[c]=pd.to_numeric(df[c],errors='raise')
    df=df.sort_values('timestamp').reset_index(drop=True)
    if len(df) not in [8760,8784]: raise ValueError('Supply one complete year of hourly data (8760 or 8784 rows).')
    if df.timestamp.duplicated().any() or not (df.timestamp.diff().dropna()==pd.Timedelta(hours=1)).all():
        raise ValueError('Timestamps must be unique and consecutive hourly intervals (UTC or offset-aware).')
    if not np.isfinite(df[COLS[1:]].to_numpy()).all() or (df[COLS[1:]]<0).any().any():
        raise ValueError('Demand and renewables must be finite non-negative MW values.')
    return df


def parse_csv(content):
    return validate_hourly(pd.read_csv(io.BytesIO(content),sep=None,engine='python'))


def demo(year=2025):
    t=pd.date_range(f'{year}-01-01',f'{year+1}-01-01',freq='h',inclusive='left',tz='UTC')
    h=np.arange(len(t)); rng=np.random.default_rng(42)
    demand=56000+7000*np.cos(2*np.pi*(h%24-18)/24)+6500*np.cos(2*np.pi*h/len(t))
    solar=np.maximum(0,np.sin(np.pi*(h%24-6)/12))*(22000-8500*np.cos(2*np.pi*h/len(t)))
    wind=np.maximum(0,20000+11000*np.sin(2*np.pi*h/(24*6))+5000*rng.normal(size=len(t)))
    return validate_hourly(pd.DataFrame(dict(timestamp=t,demand_mw=demand,renewables_mw=solar+wind+5500)))


def fetch_year(year):
    start=pd.Timestamp(f'{year}-01-01',tz='Europe/Berlin').tz_convert('UTC')
    end=pd.Timestamp(f'{year+1}-01-01',tz='Europe/Berlin').tz_convert('UTC')
    expected=pd.date_range(start,end,freq='15min',inclusive='left')
    params={'country':'de','start':int(start.timestamp()),'end':int((end-pd.Timedelta(seconds=1)).timestamp())}
    # v2 documented records; legacy fallback for compatibility.
    try:
        response=requests.get(API+'v2/public_power',params=params,timeout=60); response.raise_for_status(); j=response.json()
        if j.get('interval_minutes')!=15 or j.get('unit')!='MW': raise ValueError('Unexpected API units or interval.')
        raw=pd.DataFrame([r['values'] for r in j['data']],index=pd.to_datetime([r['timestamp'] for r in j['data']],utc=True))
        raw=raw.rename(columns={s['id']:s['name'] for s in j['series']})
        endpoint='v2/public_power'
    except (requests.RequestException, KeyError, ValueError):
        response=requests.get(API+'public_power',params=params,timeout=60); response.raise_for_status(); j=response.json()
        raw=pd.DataFrame({s['name']:s['data'] for s in j['production_types']},index=pd.to_datetime(j['unix_seconds'],unit='s',utc=True))
        endpoint='public_power (legacy)'
    raw=raw.loc[(raw.index>=start)&(raw.index<end)]
    if raw.index.duplicated().any(): raise ValueError('Duplicate API timestamps.')
    raw=raw.reindex(expected)
    def norm(s): return ' '.join(s.lower().replace('_',' ').replace('-',' ').split())
    lookup={norm(c):c for c in raw.columns}
    def find(*aliases): return next((lookup[norm(a)] for a in aliases if norm(a) in lookup),None)
    load=find('Load','Total load','Grid load')
    required=[find('Solar','Solar power'),find('Wind onshore','Onshore wind'),find('Wind offshore','Offshore wind'),find('Biomass'),find('Hydro Run-of-River','Hydro run of river','Run of river')]
    optional=[find('Hydro water reservoir','Hydro reservoir'),find('Geothermal')]
    if load is None or any(c is None for c in required): raise ValueError('Required generation/load series missing. Available: '+', '.join(raw.columns))
    sources=required+[c for c in optional if c is not None]
    selected=raw[[load]+sources].apply(pd.to_numeric,errors='coerce')
    if selected.isna().any().any(): raise ValueError('Missing quarter-hour values; no silent interpolation. Use a validated CSV instead.')
    hourly=pd.DataFrame({'demand_mw':selected[load],'renewables_mw':selected[sources].sum(axis=1)}).resample('h').mean()
    hourly.index.name='timestamp'
    return validate_hourly(hourly.reset_index()), f'Fraunhofer ISE / Energy-Charts, {year}; {endpoint}; renewable series: '+', '.join(sources)+'; hourly means (UTC). CC BY 4.0.'
