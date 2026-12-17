import pandas as pd
import plotly.express as px
import streamlit as st

PRICE_SOURCE='https://www.bundesnetzagentur.de/1087156'
GRID_LAW='https://www.gesetze-im-internet.de/enwg_2005/__118.html'
GRID_SOURCE='https://www.transnetbw.de/de/newsroom/news/vorlaeufige-netzentgelte-fuer-2027'
CYCLE_SOURCE='https://mediatum.ub.tum.de/doc/1280982/1280982.pdf'
EXEMPT_YEARS=20
DEFAULT_FX=1.13
FX_KEY='exchange_rate'

NAMES=['Lithium-Ion','Pumped Hydro','Hydrogen (compressed gas)']
SOURCE='https://doi.org/10.1016/j.est.2026.122230'
FIELDS=[('P','P','System power','MW',100.,'Table 14'),('tau',r'\tau','Storage duration','h',4.,'Table 14'),('DoD','DoD','Depth of discharge','fraction',0.,'Table 13'),('eta',r'\eta_{RTE}','Round-trip efficiency','fraction',0.,'Table 13'),('N','N_{cycles}','Annual cycles','cycles/year',365.,'Aduama Table 14; Kühne (2016), pp. 180–182 for PHS'),('d','d','Annual degradation','fraction',0.,'Table 10; Eq. 5–6'),('T','T','Project lifetime','years',20,'Table 13'),('cE','c_E','Energy CAPEX','USD/kWh',0.,'Table 13'),('cP','c_P','Power CAPEX','USD/kW',0.,'Table 13'),('f','f','Fixed O&M','USD/kW/year',0.,'Table 13'),('v','v','Variable O&M','USD/MWh',0.,'Table 13'),('price','p_{elec}','Charging price','EUR/MWh charged',89.32,'Bundesnetzagentur: 2025 mean'),('grid','p_{grid}','Grid fee after year 20','EUR/MWh charged',28.60,'2026 transmission reference; § 118(6) EnWG'),('r','r','Real discount rate','fraction',.06,'Section 4.3; Table 14')]
BASE={n:{k:default for k,_,_,_,default,_ in FIELDS} for n in NAMES}
for n,values in zip(NAMES,[(.8,.86,.0296,15,179.,245.,8.,.3),(.9,.8,.001,40,169.,1706.,15.9,0.),(.95,.35,.0175,20,294.,1883.,20.,2.)]):
    BASE[n].update(zip(['DoD','eta','d','T','cE','cP','f','v'],values))
# 100 DoD cycles = 90 nominal capacity turnovers in the adopted simplified convention.
# This is a scenario selection, not an observed project value.
BASE['Pumped Hydro']['N']=100.0
EQ=[r'E_0=P\tau',r'C_{capex}=1000(c_P P+c_E E_0)/FX',r'E_{d,t}=E_0 DoD\eta_{RTE}N_{cycles}(1-d)^{t-1}',r'C_{O\&M,t}=(1000 fP+v E_{d,t})/FX',r'E_{charge,t}=E_{d,t}/\eta_{RTE}',r'C_{charge,t}=E_{charge,t}p_{elec}',r'C_{grid,t}=E_{charge,t}p_{grid,t}',r'p_{grid,t}=\begin{cases}0 & t\leq 20\\p_{grid} & t>20\end{cases}']
MAIN=r'LCOS=\frac{C_{capex}+\sum_{t=1}^{T}\frac{C_{O\&M,t}+C_{charge,t}+C_{grid,t}}{(1+r)^t}}{\sum_{t=1}^{T}\frac{E_{d,t}}{(1+r)^t}}'

# Colours distinguish equation provenance, not individual technology costs.
BLUE='#397DD4'
GREEN='#168B58'
ORANGE='#B86B19'
def coloured(tex, colour):
    return r'\textcolor{'+colour+'}{'+tex+'}'
MAIN_COLOURED=(coloured('LCOS=',BLUE)+r'\frac{'+coloured(r'C_{capex}+\sum_{t=1}^{T}',BLUE)
    +r'\frac{'+coloured(r'C_{O\&M,t}+C_{charge,t}',BLUE)+coloured(r'+C_{grid,t}',GREEN)
    +r'}{'+coloured(r'(1+r)^t',BLUE)+r'}}{'+coloured(r'\sum_{t=1}^{T}\frac{E_{d,t}}{(1+r)^t}',BLUE)+r'}')
EQ_COLOURED=[
    coloured(EQ[0],BLUE),
    coloured(EQ[1],BLUE),
    coloured(r'E_{d,t}=E_0 DoD\eta_{RTE}',BLUE)+coloured(r'N_{cycles}',ORANGE)+coloured(r'(1-d)^{t-1}',BLUE),
    coloured(EQ[3],BLUE),
    coloured(EQ[4],BLUE),
    coloured(r'C_{charge,t}=E_{charge,t}',BLUE)+coloured(r'p_{elec}',ORANGE),
    coloured(EQ[6],GREEN),
    coloured(EQ[7],GREEN),
]

def reset_inputs():
    """Restore the existing German reference scenario, including FX."""
    st.session_state[FX_KEY]=DEFAULT_FX
    for n in NAMES:
        for k,_,_,_,_,_ in FIELDS:
            st.session_state[n+k]=BASE[n][k]

def texnum(value, decimals=None):
    if decimals is None:
        return f'{value:g}'
    return f'{value:,.{decimals}f}'.replace(',',r'\,')

def show_calculation(label, symbolic, substituted):
    st.markdown('**'+label+'**')
    st.latex(symbolic)
    st.latex(substituted)

def calculate(p,fx):
    E=p['P']*p['tau']; cap=1000*(p['cP']*p['P']+p['cE']*E)/fx; rows=[]
    for t in range(1,int(p['T'])+1):
        energy=E*p['DoD']*p['eta']*p['N']*(1-p['d'])**(t-1)
        energy_in=energy/p['eta']; om=(1000*p['f']*p['P']+p['v']*energy)/fx
        charge=energy_in*p['price']; grid_rate=0.0 if t<=EXEMPT_YEARS else p['grid']; grid=energy_in*grid_rate; df=(1+p['r'])**t
        rows.append(dict(Year=t,Delivered_MWh=energy,Charged_MWh=energy_in,OM_EUR=om,Charging_EUR=charge,Grid_fee_EUR_per_MWh=grid_rate,Grid_EUR=grid,Discount_divisor=df,PV_energy_MWh=energy/df,PV_OM_EUR=om/df,PV_charging_EUR=charge/df,PV_grid_EUR=grid/df))
    pvE=sum(x['PV_energy_MWh'] for x in rows)
    costs={'CAPEX':cap,'O&M':sum(x['PV_OM_EUR'] for x in rows),'Charging electricity':sum(x['PV_charging_EUR'] for x in rows),'Grid fees':sum(x['PV_grid_EUR'] for x in rows)}
    parts={k:v/pvE for k,v in costs.items()}; return E,rows,costs,pvE,parts

# Hourly extension: independent renewable-residual-load dispatch scenario.
import numpy as np
import requests
from pathlib import Path
from plotly import graph_objects as go

DATA_API='https://api.energy-charts.info/'
CHART_DATA_URL='https://www.energy-charts.info/charts/power/data/de/year_{year}.json'
HOURLY_COLUMNS=['timestamp','demand_mw','renewables_mw','price_eur_mwh']
TECH_COLOURS=dict(zip(NAMES,['#3978B9','#24958C','#8C73C0']))


def year_bounds(year):
    return (pd.Timestamp(f'{year}-01-01',tz='Europe/Berlin').tz_convert('UTC'),
            pd.Timestamp(f'{year+1}-01-01',tz='Europe/Berlin').tz_convert('UTC'))


def validate_hourly(frame,year):
    if not set(HOURLY_COLUMNS).issubset(frame):
        raise ValueError('CSV requires '+', '.join(HOURLY_COLUMNS))
    f=frame[HOURLY_COLUMNS].copy()
    # Require explicit timezone; naive local timestamps are ambiguous at DST.
    if not f.timestamp.astype(str).str.contains(r'(?:Z|[+-]\d\d:?\d\d)$',regex=True).all():
        raise ValueError('Every timestamp needs a UTC offset or Z (ISO 8601).')
    f['timestamp']=pd.to_datetime(f.timestamp,utc=True,format='mixed',errors='raise')
    f=f.sort_values('timestamp').reset_index(drop=True)
    start,end=year_bounds(year)
    expected=pd.date_range(start,end,freq='h',inclusive='left')
    if not pd.DatetimeIndex(f.timestamp).equals(expected):
        raise ValueError(f'Expected {len(expected)} unique consecutive hours of German calendar year {year}; missing/duplicate/out-of-year hours are not accepted.')
    for c in HOURLY_COLUMNS[1:]: f[c]=pd.to_numeric(f[c],errors='raise')
    if not np.isfinite(f[HOURLY_COLUMNS[1:]].to_numpy()).all(): raise ValueError('Missing or non-finite numeric data.')
    if (f[['demand_mw','renewables_mw']]<0).any().any(): raise ValueError('Demand and renewables must be non-negative.')
    return f


def fetch_json(endpoint,params):
    r=requests.get(DATA_API+endpoint,params=params,timeout=50)
    r.raise_for_status()
    return r.json()


def fetch_hourly(year):
    start,end=year_bounds(year)
    params={'start':int(start.timestamp()),'end':int((end-pd.Timedelta(seconds=1)).timestamp())}
    try:
        j=fetch_json('v2/public_power',dict(params,country='de'))
        if j.get('interval_minutes')!=15 or j.get('unit')!='MW': raise ValueError('Unexpected public power interval or unit')
        raw=pd.DataFrame([x['values'] for x in j['data']],index=pd.to_datetime([x['timestamp'] for x in j['data']],utc=True,format='mixed'))
        raw=raw.rename(columns={x['id']:x['name'] for x in j['series']})
        endpoint='v2/public_power'
    except (requests.RequestException,KeyError,ValueError):
        j=fetch_json('public_power',dict(params,country='de'))
        raw=pd.DataFrame({x['name']:x['data'] for x in j['production_types']},index=pd.to_datetime(j['unix_seconds'],unit='s',utc=True))
        endpoint='public_power'
    raw=raw.loc[(raw.index>=start)&(raw.index<end)].sort_index()
    expected=pd.date_range(start,end,freq='15min',inclusive='left')
    if not raw.index.equals(expected): raise ValueError('Generation series has missing/duplicate 15-minute intervals.')
    def norm(s): return ' '.join(s.lower().replace('_',' ').replace('-',' ').split())
    lookup={norm(c):c for c in raw.columns}
    def find(*aliases):
        for a in aliases:
            if norm(a) in lookup:return lookup[norm(a)]
        raise ValueError('Required Energy-Charts series missing: '+aliases[0]+'. Available: '+', '.join(raw.columns))
    load=find('Load','Total load','Grid load')
    sources=[find('Solar','Solar power'),find('Wind onshore','Onshore wind'),find('Wind offshore','Offshore wind'),find('Biomass'),find('Hydro Run-of-River','Run of river'),find('Hydro water reservoir','Hydro reservoir')]
    if 'geothermal' in lookup:sources.append(lookup['geothermal'])
    raw=raw[[load]+sources].apply(pd.to_numeric,errors='coerce')
    if not np.isfinite(raw.to_numpy()).all(): raise ValueError('Missing generation/load values; no interpolation.')
    hourly=pd.DataFrame({'demand_mw':raw[load],'renewables_mw':raw[sources].sum(axis=1)}).resample('h').mean()
    # Legacy price endpoint is documented as EUR/MWh; preserve negative prices.
    j=fetch_json('price',dict(params,bzn='DE-LU'))
    price=pd.Series(j['price'],index=pd.to_datetime(j['unix_seconds'],unit='s',utc=True),dtype=float).sort_index()
    price=price.loc[(price.index>=start)&(price.index<end)]
    if price.index.has_duplicates or not np.isfinite(price.to_numpy()).all(): raise ValueError('Duplicate or missing price values.')
    # Before 1 Oct 2025 the day-ahead product was hourly; after it is quarter-hourly.
    # Some providers repeat historical hourly prices in quarter-hour format.
    cut=pd.Timestamp('2025-10-01',tz='Europe/Berlin').tz_convert('UTC')
    def price_hour(group):
        h=group.index[0].floor('h'); offsets=(group.index-h).total_seconds().tolist()
        if offsets==[0.,900.,1800.,2700.] or (h<cut and offsets==[0.]):return group.mean()
        raise ValueError(f'Incomplete or unsupported price intervals at {h}.')
    hourly_price=price.groupby(price.index.floor('h')).apply(price_hour)
    if not hourly_price.index.equals(hourly.index):raise ValueError('Price and generation hours do not match.')
    hourly['price_eur_mwh']=hourly_price
    hourly.index.name='timestamp'
    frame=hourly.reset_index(); frame['timestamp']=frame.timestamp.astype(str)
    return validate_hourly(frame,year), 'Energy-Charts.info / Fraunhofer ISE ('+endpoint+'); prices: Bundesnetzagentur | SMARD.de via Energy-Charts /price, DE-LU. CC BY 4.0. Renewable series: '+', '.join(sources)+'. Retrieved '+pd.Timestamp.now(tz='UTC').isoformat()


def parse_chart_hourly(payload, year):
    """Official Energy-Charts public-net-power chart, including DE-LU prices."""
    start,end=year_bounds(year)
    expected=pd.date_range(start,end,freq='15min',inclusive='left')
    header=payload[0]
    if header['y0AxisLabel'][0]['en']!='Power (MW)':
        raise ValueError('Unexpected Energy-Charts chart power unit.')
    idx=pd.to_datetime(header['xAxisValues'],unit='ms',utc=True)
    if not idx.equals(expected):
        raise ValueError('Chart data has missing/duplicate 15-minute intervals.')
    def name(item):
        label=item['name']
        return (label[0] if isinstance(label,list) else label)['en']
    series={name(item):item for item in payload}
    sources=['Solar','Wind onshore','Wind offshore','Biomass','Hydro Run-of-River','Hydro water reservoir','Geothermal']
    def values(label):
        item=series[label]
        if 'xAxisValues' in item and not pd.to_datetime(item['xAxisValues'],unit='ms',utc=True).equals(idx):
            raise ValueError(f'Timestamps differ for {label}.')
        a=np.asarray(item['data'],dtype=float)
        if a.shape!=(len(idx),) or not np.isfinite(a).all():
            raise ValueError(f'Missing or invalid data for {label}.')
        return a
    price_label='Day Ahead Auction (DE-LU)'
    if series[price_label]['unit']!='EUR/MWh':
        raise ValueError('Unexpected Energy-Charts chart price unit.')
    demand=values('Load'); renewable=np.asarray([values(n) for n in sources])
    if (demand<0).any() or (renewable<0).any():
        raise ValueError('Negative demand or renewable power in chart data.')
    prices=values(price_label)
    quarter=pd.DataFrame({'demand_mw':demand,'renewables_mw':renewable.sum(axis=0),'price_eur_mwh':prices},index=idx)
    # The chart repeats each hourly price four times before the market switched
    # to 15-minute products on 1 October 2025; the mean preserves those prices.
    if year==2025:
        cut=pd.Timestamp('2025-10-01',tz='Europe/Berlin').tz_convert('UTC')
        pre=quarter.loc[quarter.index<cut,'price_eur_mwh']
        if not (pre.groupby(pre.index.floor('h')).nunique()==1).all():
            raise ValueError('Unexpected pre-October 2025 price resolution.')
    hourly=quarter.resample('h').mean().rename_axis('timestamp').reset_index()
    provenance=(f'Energy-Charts.info / Fraunhofer ISE, public net electricity generation in Germany {year} '
                '(energetically corrected chart values; MW); Day Ahead Auction (DE-LU), '
                'Bundesnetzagentur | SMARD.de via Energy-Charts (EUR/MWh). '
                f'Official chart data: {CHART_DATA_URL.format(year=year)}. '
                'Renewable series: '+', '.join(sources)+'. '
                'Source update: '+pd.to_datetime(header['date'],unit='ms',utc=True).isoformat()+'. '
                'Retrieved: '+pd.Timestamp.now(tz='UTC').isoformat()+'. '
                '15-minute values averaged to hours; negative prices retained.')
    return validate_hourly(hourly,year),provenance


def fetch_chart_hourly(year):
    r=requests.get(CHART_DATA_URL.format(year=year),timeout=50)
    r.raise_for_status()
    return parse_chart_hourly(r.json(),year)


def save_snapshot(data,provenance):
    """Never write incomplete downloads; persist validated historical data."""
    data=validate_hourly(data,2025)
    tmp=SNAPSHOT.with_suffix('.csv.tmp')
    data.to_csv(tmp,index=False)
    tmp.replace(SNAPSHOT)
    SNAPSHOT.with_suffix('.txt').write_text(provenance,encoding='utf-8')


def dispatch(frame,p,age=0):
    """One independent, cyclic model year. SOC in input-equivalent MWh."""
    cap=p['P']*p['tau']*p['DoD']*(1-p['d'])**age
    eta=p['eta']; power=p['P']
    residual=(frame.demand_mw-frame.renewables_mw).to_numpy(float)
    surplus=np.maximum(-residual,0); deficit=np.maximum(residual,0)
    def run(start,record=False):
        soc=start
        if record: out=np.zeros((len(residual),3))
        for h,(s,b) in enumerate(zip(surplus,deficit)):
            c=min(s,power,max(cap-soc,0.0))
            q=min(b,power,max(soc,0.0)*eta)
            soc=min(cap,max(0.,soc+c-q/eta))
            if record:out[h]=c,q,soc
        return (soc,out) if record else soc
    # The annual storage map is monotone and non-expansive. Starting at zero
    # selects the minimum cyclic stock. Check rather than silently accepting drift.
    initial=0.
    for _ in range(100):
        ending=run(initial)
        if abs(ending-initial)<=1e-8*max(1.,cap):break
        initial=ending
    else: raise ValueError('Cyclic SOC did not converge.')
    ending,out=run(initial,True)
    if abs(ending-initial)>1e-8*max(1.,cap): raise ValueError('Cyclic SOC check failed.')
    x=frame.copy(); x['residual_mw']=residual; x['surplus_mwh']=surplus; x['deficit_mwh']=deficit
    x['charge_mwh'],x['discharge_mwh'],x['soc_mwh']=out.T
    x['residual_after_mw']=residual+x.charge_mwh-x.discharge_mwh
    x['charging_eur']=x.charge_mwh*x.price_eur_mwh
    x['unused_surplus_mwh']=surplus-x.charge_mwh
    x['remaining_deficit_mwh']=deficit-x.discharge_mwh
    x['loss_mwh']=x.discharge_mwh*(1/eta-1)
    ein=x.charge_mwh.sum(); eout=x.discharge_mwh.sum()
    stats={'Charged MWh':ein,'Delivered MWh':eout,'DoD cycles':ein/cap if cap>0 else 0.,'Charging price EUR/MWh':x.charging_eur.sum()/ein if ein>0 else np.nan,'Charging EUR':x.charging_eur.sum(),'Loss MWh':x.loss_mwh.sum(),'Usable capacity MWh':cap,'Initial SOC MWh':initial,'Final SOC MWh':ending,'Surplus captured %':100*ein/surplus.sum() if surplus.sum()>0 else np.nan,'Deficit covered %':100*eout/deficit.sum() if deficit.sum()>0 else np.nan}
    if not np.isclose(ein-eout/eta,ending-initial,atol=1e-5,rtol=1e-8): raise ValueError('Energy conservation check failed.')
    return x,stats


def hourly_lcos(frame,p,fx):
    capex=1000*(p['cP']*p['P']+p['cE']*p['P']*p['tau'])/fx
    annual=[]; first=None; firststats=None
    for age in range(int(p['T'])):
        x,s=dispatch(frame,p,age)
        if age==0:first,firststats=x,s
        t=age+1; df=(1+p['r'])**t
        om=(1000*p['f']*p['P']+p['v']*s['Delivered MWh'])/fx
        grid=s['Charged MWh']*(0 if t<=EXEMPT_YEARS else p['grid'])
        annual.append({'Year':t,**s,'O&M EUR':om,'Grid EUR':grid,'PV delivered MWh':s['Delivered MWh']/df,'PV O&M EUR':om/df,'PV charging EUR':s['Charging EUR']/df,'PV grid EUR':grid/df})
    a=pd.DataFrame(annual); denom=a['PV delivered MWh'].sum()
    costs={'CAPEX':capex,'O&M':a['PV O&M EUR'].sum(),'Charging electricity':a['PV charging EUR'].sum(),'Grid fees':a['PV grid EUR'].sum()}
    parts={k:v/denom if denom>1e-9 else np.nan for k,v in costs.items()}
    return first,firststats,a,parts


# Fixed reference year; use a checked local data snapshot whenever available.
SNAPSHOT = Path(__file__).resolve().with_name('hourly_2025.csv')

@st.cache_data(show_spinner=False, persist='disk')
def load_2025(snapshot_version):
    if SNAPSHOT.is_file():
        data = validate_hourly(pd.read_csv(SNAPSHOT), 2025)
        meta = SNAPSHOT.with_suffix('.txt')
        provenance = meta.read_text(encoding='utf-8').strip() if meta.exists() else 'Local hourly_2025.csv; source metadata not supplied. Verify provenance before citing.'
        return data, provenance + ' | Local 2025 snapshot.'
    # Same official provider, using the public chart export rather than the API.
    # This branch is normally not needed: the ZIP includes the fixed dataset.
    try:
        data, provenance = fetch_chart_hourly(2025)
    except (requests.RequestException,KeyError,ValueError,TypeError,IndexError) as chart_error:
        try:
            data, provenance = fetch_hourly(2025)
        except (requests.RequestException,KeyError,ValueError,TypeError) as api_error:
            raise ValueError(f'Both Energy-Charts sources unavailable. Chart: {chart_error}; API: {api_error}') from api_error
    try:
        save_snapshot(data,provenance)
    except OSError:
        # Read-only deployments may still use the validated Streamlit cache.
        pass
    return data,provenance

@st.cache_data(show_spinner=False)
def annual_results(data, params, fx):
    return {n: hourly_lcos(data, params[n], fx)[1:] for n in NAMES}


def comparison_tables(out, reference):
    summary=[]; energy=[]; lcos=[]
    for n in NAMES:
        s, annual, parts=out[n]
        ref=reference[n]; ref_first=ref[1][0]; ref_parts=ref[4]
        base=sum(ref_parts.values()); result=sum(parts.values()); delta=result-base
        summary.append({'Technology':n,
            'Reference discharge (GWh)':ref_first['Delivered_MWh']/1000,
            'Simulated charge (GWh)':s['Charged MWh']/1000,
            'Simulated discharge (GWh)':s['Delivered MWh']/1000,
            'Simulated loss (GWh)':s['Loss MWh']/1000,
            'Simulated cycles':s['DoD cycles'],
            'Simulated charging price (€/MWh)':s['Charging price EUR/MWh'],
            'Reference LCOS (€/MWh)':base,'Hourly LCOS (€/MWh)':result,'Change (€/MWh)':delta,
            'CAPEX + O&M change (€/MWh)':parts['CAPEX']+parts['O&M']-ref_parts['CAPEX']-ref_parts['O&M'],
            'Charging cost change (€/MWh)':parts['Charging electricity']-ref_parts['Charging electricity'],
            'Grid fee change (€/MWh)':parts['Grid fees']-ref_parts['Grid fees']})
        energy.extend({'Technology':n,'Flow':label,'GWh':s[key]/1000} for label,key in [('Charged','Charged MWh'),('Discharged','Delivered MWh'),('Losses','Loss MWh')])
        lcos.extend([{'Technology':n,'Scenario':'Annual-input reference','EUR/MWh':base},{'Technology':n,'Scenario':'Hourly simulation 2025','EUR/MWh':result}])
    return pd.DataFrame(summary),pd.DataFrame(energy),pd.DataFrame(lcos)


REFERENCE_LABEL='Germany | Annual reference values'
HOURLY_LABEL='Germany | Hourly Grid Balancing 2025'


def get_simulation(p,fx):
    try:
        version=SNAPSHOT.stat().st_mtime_ns if SNAPSHOT.is_file() else None
        with st.spinner('Loading historical 2025 data and calculating annual results…'):
            data,provenance=load_2025(version)
            out=annual_results(data,p,fx)
        return data,provenance,out,None
    except (ValueError,OSError,requests.RequestException,KeyError,TypeError) as exc:
        return None,None,None,str(exc)


def overview_hourly_result(p,fx,result):
    """Use exactly the same annual flows and cost parts as the Hourly tab."""
    _,annual,parts=result
    E=p['P']*p['tau']
    cap=1000*(p['cP']*p['P']+p['cE']*E)/fx
    costs={'CAPEX':cap,'O&M':annual['PV O&M EUR'].sum(),
           'Charging electricity':annual['PV charging EUR'].sum(),'Grid fees':annual['PV grid EUR'].sum()}
    rows=[]
    for _,a in annual.iterrows():
        t=int(a['Year'])
        rows.append(dict(Year=t,Delivered_MWh=a['Delivered MWh'],Charged_MWh=a['Charged MWh'],
            OM_EUR=a['O&M EUR'],Charging_EUR=a['Charging EUR'],Grid_fee_EUR_per_MWh=0. if t<=EXEMPT_YEARS else p['grid'],
            Grid_EUR=a['Grid EUR'],Discount_divisor=(1+p['r'])**t,PV_energy_MWh=a['PV delivered MWh'],
            PV_OM_EUR=a['PV O&M EUR'],PV_charging_EUR=a['PV charging EUR'],PV_grid_EUR=a['PV grid EUR'],
            Simulated_cycles=a['DoD cycles'],Simulated_charging_price=a['Charging price EUR/MWh']))
    return E,rows,costs,annual['PV delivered MWh'].sum(),parts


def show_overview(p,fx,reference,simulation,use_hourly):
    if use_hourly:
        _,_,out,error=simulation
        st.caption('Germany 2025 | Historical renewable-surplus dispatch; simulated annual energy and charging prices replace the manual reference inputs. All other project assumptions remain the same.')
        if error is not None:
            st.error(f'Hourly results unavailable: {error}. Select the annual reference scenario to view reference results. No reference values are substituted for missing simulation results.')
            return
        results={n:overview_hourly_result(p[n],fx,out[n]) for n in NAMES}
    else:
        results=reference
        st.caption('Germany | Annual reference scenario: literature technology data, German market price and grid-fee assumptions, and assumed annual cycles (not measured German project operation). Values reflect current inputs; reset in Input Parameters to restore defaults.')

    for c,n in zip(st.columns(3),NAMES):
        total=sum(results[n][4].values())
        delta=total-sum(reference[n][4].values())
        c.metric(n,f'{total:.2f} €/MWh' if np.isfinite(total) else 'Undefined',
                 delta=f'{delta:+.2f} €/MWh vs. reference' if use_hourly and np.isfinite(delta) else None,
                 delta_color='inverse')
    chart,menu=st.columns([4,1]); selected=menu.multiselect('Cost components',['CAPEX','O&M','Charging electricity','Grid fees'],default=['CAPEX','O&M','Charging electricity','Grid fees'])
    frame=pd.DataFrame([{'Technology':n,'Component':k,'EUR/MWh':v} for n in NAMES for k,v in results[n][4].items() if k in selected and np.isfinite(v)],columns=['Technology','Component','EUR/MWh']);
    if selected and not frame.empty: chart.plotly_chart(px.bar(frame,x='Technology',y='EUR/MWh',color='Component',barmode='relative',text_auto='.2f',category_orders={'Technology':NAMES}),use_container_width=True)
    if any(not np.isfinite(sum(results[n][4].values())) for n in NAMES): st.warning('Undefined LCOS: no positive discounted lifetime discharge. Missing bars are not zero costs.')
    st.subheader('Detailed calculation')
    for n in NAMES:
        E,rows,costs,pvE,parts=results[n]; a=p[n]
        with st.expander(n):
            g=texnum
            eur=r'\;\mathrm{EUR}'
            mwh=r'\;\mathrm{MWh}'
            show_calculation('Nominal energy capacity', EQ[0],
                rf'E_0={g(a["P"])}\times {g(a["tau"])}={g(E,2)}'+mwh)
            show_calculation('Initial investment', EQ[1],
                rf'C_{{capex}}=\frac{{1000\left({g(a["cP"])}\times {g(a["P"])}+{g(a["cE"])}\times {g(E)}\right)}}{{{g(fx)}}}={g(costs["CAPEX"],2)}'+eur)
            t=st.selectbox('Operating year',range(1,int(a['T'])+1),key='year'+n+('hourly' if use_hourly else 'reference')); row=rows[t-1]
            if use_hourly:
                show_calculation('Annual delivered energy (hourly simulation)',r'E_{d,t}=\sum_{h=1}^{8760} E_{dis,t,h}',
                    rf'E_{{d,{t}}}={g(row["Delivered_MWh"],2)}'+mwh)
                show_calculation('Annual charged energy (hourly simulation)',r'E_{charge,t}=\sum_{h=1}^{8760}E_{ch,t,h}',
                    rf'E_{{charge,{t}}}={g(row["Charged_MWh"],2)}'+mwh)
                st.caption(f'Simulated DoD cycles: {row["Simulated_cycles"]:.2f}.')
            else:
                show_calculation('Annual delivered energy', EQ[2],
                    rf'E_{{d,{t}}}={g(E)}\times {g(a["DoD"])}\times {g(a["eta"])}\times {g(a["N"])}\times (1-{g(a["d"])})^{{{t-1}}}={g(row["Delivered_MWh"],2)}'+mwh)
                show_calculation('Annual charged energy', EQ[4],
                    rf'E_{{charge,{t}}}=\frac{{{g(row["Delivered_MWh"],2)}}}{{{g(a["eta"])}}}={g(row["Charged_MWh"],2)}'+mwh)
            show_calculation('Annual operation and maintenance costs', EQ[3],
                rf'C_{{O\&M,{t}}}=\frac{{1000\times {g(a["f"])}\times {g(a["P"])}+{g(a["v"])}\times {g(row["Delivered_MWh"],2)}}}{{{g(fx)}}}={g(row["OM_EUR"],2)}'+eur)
            if use_hourly:
                st.markdown('**Annual charging electricity costs (hourly simulation)**')
                st.latex(r'C_{charge,t}=\sum_{h=1}^{8760} E_{ch,t,h}p_h=E_{charge,t}\bar p_{elec,t}')
                if row['Charged_MWh']>0:
                    st.latex(rf'C_{{charge,{t}}}={g(row["Charged_MWh"],2)}\times ({g(row["Simulated_charging_price"],2)})={g(row["Charging_EUR"],2)}'+eur)
                else:
                    st.latex(rf'C_{{charge,{t}}}=0'+eur)
                    st.caption('No charging; weighted charging price is undefined.')
            else:
                show_calculation('Annual charging electricity costs', EQ[5],
                    rf'C_{{charge,{t}}}={g(row["Charged_MWh"],2)}\times {g(a["price"])}={g(row["Charging_EUR"],2)}'+eur)
            st.markdown('**Applicable grid fee**'); st.latex(EQ[7])
            st.latex(rf'p_{{grid,{t}}}={g(row["Grid_fee_EUR_per_MWh"],2)}\;\mathrm{{EUR/MWh}}')
            show_calculation('Annual grid fees', EQ[6],
                rf'C_{{grid,{t}}}={g(row["Charged_MWh"],2)}\times {g(row["Grid_fee_EUR_per_MWh"])}={g(row["Grid_EUR"],2)}'+eur)
            show_calculation('Discount divisor',r'DF_t=(1+r)^t',
                rf'DF_{{{t}}}=(1+{g(a["r"])})^{{{t}}}={g(row["Discount_divisor"],6)}')
            st.caption('Displayed intermediate values are rounded; the calculation uses full precision.')
            st.markdown('**Annual cash flows and energy**'); st.dataframe(pd.DataFrame(rows),hide_index=True)
            st.markdown('**Discounted lifetime energy and costs**')
            st.latex(rf'PV_E=\sum_{{t=1}}^{{T}}\frac{{E_{{d,t}}}}{{(1+r)^t}}={g(pvE,2)}'+mwh)
            st.latex(rf'PV_C=C_{{capex}}+\sum_{{t=1}}^{{T}}\frac{{C_{{O\&M,t}}+C_{{charge,t}}+C_{{grid,t}}}}{{(1+r)^t}}={g(sum(costs.values()),2)}'+eur)
            st.markdown('**Levelized cost of storage**'); st.latex(MAIN_COLOURED)
            if pvE>1e-9:
                st.latex(rf'LCOS=\frac{{{g(sum(costs.values()),2)}}}{{{g(pvE,2)}}}={g(sum(parts.values()),2)}\;\mathrm{{EUR/MWh}}')
            else:
                st.warning('LCOS undefined: no positive discounted lifetime discharge.')
            st.dataframe(pd.DataFrame([{'Component':k,'Discounted EUR':costs[k],'EUR/MWh':v} for k,v in parts.items()]),hide_index=True)

def hourly_tab(p,fx,reference,simulation):
    st.header('Hourly Grid Balancing | Germany 2025')
    st.caption('Full calendar year (8,760 hours), simulated separately for each storage technology. Annual energy flows refer to operating year 1; LCOS includes the full project lifetime.')
    data,provenance,out,error=simulation
    if error is not None:
        st.error(f'2025 simulation unavailable: {error}')
        st.caption('Keep the included hourly_2025.csv and hourly_2025.txt next to streamlit_app.py. Without the snapshot, the app attempts the official Energy-Charts chart data and then the API. No estimated or synthetic results are used.')
        return
    summary,energy,lcos=comparison_tables(out,reference)
    summary['Reference cycles']=[p[n]['N'] for n in NAMES]
    summary['Reference charging price (€/MWh)']=[p[n]['price'] for n in NAMES]
    st.subheader('1. Annual energy balance')
    fig=px.bar(energy,x='Technology',y='GWh',color='Flow',barmode='group',text_auto='.1f',category_orders={'Technology':NAMES,'Flow':['Charged','Discharged','Losses']},color_discrete_map={'Charged':'#3978B9','Discharged':'#24958C','Losses':'#A0A7B3'})
    fig.update_layout(height=370,legend_title_text='',yaxis_title='Energy in 2025 (GWh)',xaxis_title=None)
    st.plotly_chart(fig,use_container_width=True)
    st.caption('Charged = electricity taken from the grid in the simulated renewable-surplus hours. Discharged = electricity returned to the grid. Losses = charged minus discharged (cyclic state of charge). These are simulated project flows, not measured operation of existing plants.')
    st.dataframe(summary[['Technology','Reference discharge (GWh)','Simulated discharge (GWh)','Reference cycles','Simulated cycles','Reference charging price (€/MWh)','Simulated charging price (€/MWh)']].round(2),hide_index=True,use_container_width=True)
    st.caption('Fewer equivalent DoD cycles and less annual discharge usually raise the fixed cost per MWh. The charging price is weighted by the actual charging energy; it can be negative.')
    st.subheader('2. Impact on LCOS')
    fig=px.bar(lcos,x='Technology',y='EUR/MWh',color='Scenario',barmode='group',text_auto='.1f',category_orders={'Technology':NAMES,'Scenario':['Annual-input reference','Hourly simulation 2025']},color_discrete_map={'Annual-input reference':'#A0A7B3','Hourly simulation 2025':'#3978B9'})
    fig.update_layout(height=390,legend_title_text='',yaxis_title='LCOS (€/MWh discharged)',xaxis_title=None)
    st.plotly_chart(fig,use_container_width=True)
    cols=['Technology','Reference LCOS (€/MWh)','Hourly LCOS (€/MWh)','Change (€/MWh)','CAPEX + O&M change (€/MWh)','Charging cost change (€/MWh)','Grid fee change (€/MWh)']
    st.dataframe(summary[cols].round(2),hide_index=True,use_container_width=True)
    st.caption('The three component changes sum to the total LCOS change before rounding. Positive values increase LCOS; negative values reduce it. O&M includes fixed and variable costs.')
    for n in NAMES:
        row=summary.loc[summary.Technology==n].iloc[0]
        if not np.isfinite(row['Hourly LCOS (€/MWh)']):
            st.warning(f'{n}: no positive lifetime discharge; hourly LCOS is undefined (not zero).')
    st.markdown('**Interpretation:** Charging is restricted to hours when selected renewable generation exceeds national grid load. The same assets, investment costs and efficiencies are used in both models. Lower throughput can raise capital and fixed O&M per discharged MWh, even if charging electricity becomes cheaper. This is a conservative renewable-surplus dispatch scenario, not an optimized market operation or a profitability assessment. A higher LCOS does not establish that storage is uneconomic in Germany.')
    with st.expander('Data and method',expanded=False):
        st.markdown('[Energy-Charts / Fraunhofer ISE](https://www.energy-charts.info/charts/power/chart.htm?c=DE&l=en&interval=year&year=2025) — German public net generation and grid load (MW); [Bundesnetzagentur | SMARD.de](https://www.smard.de/home/downloadcenter/download-marktdaten) — DE-LU day-ahead prices (EUR/MWh), via Energy-Charts. See the dataset provenance below.')
        st.caption(provenance)
        st.caption(f'{len(data):,} validated hourly intervals. Mean market price: {data.price_eur_mwh.mean():.2f} €/MWh. Renewable-surplus hours: {int((data.renewables_mw>data.demand_mw).sum()):,}.')
        st.markdown('The calendar year is aligned to German local time and stored in UTC. Quarter-hourly power and prices are averaged to hours; missing and duplicate timestamps are rejected. Residual load excludes conventional generation, imports, exports and network constraints. All round-trip losses are represented on discharge (input-equivalent SOC). Charging and discharging are limited by power and capacity; cyclic SOC avoids net stock changes. The historical year is repeated across project life with declining usable capacity; the effective degradation input, fixed and variable costs, grid-fee scenario and discount rate remain unchanged. The manual cycles and charging price inputs apply only to the annual-input reference. Positive residual load does not imply actual unserved demand, and negative residual load does not imply measured curtailment.')
        st.latex(r'R_h=L_h-G_{RE,h},\quad K_t=P\tau DoD(1-d)^{t-1}')
        st.latex(r'E_{ch,h}=\min(\max(-R_h,0)\Delta h,P\Delta h,K_t-B_{h-1})')
        st.latex(r'E_{dis,h}=\min(\max(R_h,0)\Delta h,P\Delta h,\eta_{RTE}B_{h-1})')
        st.latex(r'B_h=B_{h-1}+E_{ch,h}-E_{dis,h}/\eta_{RTE}')
        st.latex(r'E_{d,t}=\sum_h E_{dis,h},\quad C_{charge,t}=\sum_h E_{ch,h}p_h')
        st.latex(r'N_{cycles,t}=\frac{\sum_h E_{ch,h}}{K_t},\quad \bar p_{elec,t}=\frac{C_{charge,t}}{\sum_h E_{ch,h}}')
        st.markdown('Rule-based adaptation of [Bhattacharyya et al. (2024)](https://doi.org/10.1016/j.egycc.2024.100131) and [Irshad et al. (2026)](https://doi.org/10.1016/j.est.2026.122862); LCOS follows the existing Aduama-based model.')
        st.download_button('Export annual comparison (CSV)',summary.to_csv(index=False),'annual_comparison_2025.csv','text/csv')
        st.download_button('Export validated 2025 input (CSV)',data.to_csv(index=False),'hourly_2025.csv','text/csv')


# Additional analyses: use copies of the input parameters; never mutate the reference.

def feasible_annual(p):
    # Input-equivalent capacity and equal charge/discharge ratings as in hourly dispatch.
    return p['N']*p['tau']*p['DoD']*(1+p['eta']) <= 8760+1e-8


def annual_value(p,fx):
    return sum(calculate(p,fx)[4].values()) if feasible_annual(p) else np.nan


def hourly_values_fast(frame, cases, fx):
    """Vectorised annual dispatch for multiple designs/ages; same cyclic rule as dispatch()."""
    ps=[p for p in cases for _ in range(int(p['T']))]
    ages=np.array([a for p in cases for a in range(int(p['T']))])
    get=lambda key:np.array([p[key] for p in ps],dtype=float)
    power=get('P'); eta=get('eta'); cap=power*get('tau')*get('DoD')*(1-get('d'))**ages
    residual=(frame.demand_mw-frame.renewables_mw).to_numpy(float)
    prices=frame.price_eur_mwh.to_numpy(float)
    # The annual map is a composition of clipped translations. For a positive
    # net translation its smallest fixed point is the upper endpoint image;
    # otherwise the lower endpoint image is a fixed point (and minimal).
    lo=np.zeros_like(cap); hi=cap.copy(); shift=np.zeros_like(cap)
    for r in residual:
        inc=np.minimum(-r,power) if r<0 else -np.minimum(r,power)/eta
        lo=np.clip(lo+inc,0,cap); hi=np.clip(hi+inc,0,cap); shift+=inc
    initial=np.where(shift>1e-10,hi,lo); soc=initial.copy()
    ein=np.zeros_like(cap); eout=np.zeros_like(cap); cost=np.zeros_like(cap)
    for r,price in zip(residual,prices):
        if r<0:
            ch=np.minimum(np.minimum(-r,power),np.maximum(cap-soc,0)); soc+=ch; ein+=ch; cost+=ch*price
        else:
            dis=np.minimum(np.minimum(r,power),np.maximum(soc,0)*eta); soc-=dis/eta; eout+=dis
    if not np.allclose(soc,initial,atol=1e-5,rtol=1e-8) or not np.allclose(ein-eout/eta,soc-initial,atol=1e-5,rtol=1e-8):
        raise ValueError('Analysis dispatch energy balance failed.')
    df=(1+get('r'))**(ages+1)
    om=(1000*get('f')*power+get('v')*eout)/fx
    grid=ein*get('grid')*(ages+1>EXEMPT_YEARS)
    out=[]; pos=0
    for p in cases:
        stop=pos+int(p['T']); sl=slice(pos,stop)
        den=np.sum((eout/df)[sl]); capex=1000*p['P']*(p['cP']+p['cE']*p['tau'])/fx
        out.append((capex+np.sum(((om+cost+grid)/df)[sl]))/den if den>1e-9 else np.nan); pos=stop
    return out

@st.cache_data(show_spinner=False)
def hourly_analysis_values(data,cases,fx):
    return hourly_values_fast(data,cases,fx)


def sweep(p,fx,field,values,data=None):
    cases=[dict(p[n],**{field:float(x)}) for n in NAMES for x in values]
    ys=hourly_analysis_values(data,cases,fx) if data is not None else [annual_value(c,fx) for c in cases]
    return pd.DataFrame([{'Technology':n,'Input':float(x),'LCOS (€/MWh)':y} for (n,x),y in zip(((n,x) for n in NAMES for x in values),ys)])


def crossing_rows(frame):
    # Only adjacent finite samples; no extrapolation across infeasible intervals.
    from itertools import combinations
    wide=frame.pivot(index='Input',columns='Technology',values='LCOS (€/MWh)').sort_index()
    rows=[]
    for a,b in combinations(NAMES,2):
        x=wide.index.to_numpy(float); diff=(wide[a]-wide[b]).to_numpy(float)
        roots=[]
        for j in range(len(x)):
            if np.isfinite(diff[j]) and abs(diff[j])<1e-8: roots.append(x[j])
            if j and np.isfinite(diff[j-1:j+1]).all() and diff[j-1]*diff[j]<0:
                roots.append(x[j-1]-diff[j-1]*(x[j]-x[j-1])/(diff[j]-diff[j-1]))
        if np.isfinite(diff).any() and np.all(np.abs(diff[np.isfinite(diff)])<1e-8):
            rows.append({'Technology A':a,'Technology B':b,'Estimated crossing (h)':'Coincident at all comparable samples'}); continue
        rows.append({'Technology A':a,'Technology B':b,'Estimated crossing (h)':', '.join(f'{v:.2f}' for v in roots) if roots else ('None in comparable sampled range' if np.isfinite(diff).any() else 'No comparable feasible samples')})
    return pd.DataFrame(rows)


def line_sweep(frame,xlabel):
    fig=px.line(frame,x='Input',y='LCOS (€/MWh)',color='Technology',color_discrete_map=TECH_COLOURS,markers=True,labels={'Input':xlabel})
    fig.update_traces(connectgaps=False); fig.update_layout(height=440,legend_title_text='')
    st.plotly_chart(fig,use_container_width=True)


def duration_tab(p,fx,simulation):
    st.header('Storage Duration & Break-even'); st.caption('Germany | One-factor design comparison; current Input Parameters form the starting point. Power remains fixed; nominal energy capacity and energy CAPEX change with duration.')
    mode=st.radio('Scenario',[REFERENCE_LABEL,HOURLY_LABEL],horizontal=True,key='duration_mode')
    lo,hi=st.slider('Nominal capacity-to-power ratio (h)',1,168,(1,48),key='duration_range')
    if lo==hi: st.info('Choose a non-zero duration range.'); return
    data=None
    if mode==HOURLY_LABEL:
        data=simulation[0]
        if data is None: st.warning('Historical data unavailable. Select annual reference or restore the 2025 dataset.'); return
    samples=np.linspace(lo,hi,25)
    with st.spinner('Calculating duration scenarios…'):
        frame=sweep(p,fx,'tau',samples,data)
    line_sweep(frame,'Nominal capacity / power (h)')
    st.dataframe(crossing_rows(frame),hide_index=True,use_container_width=True)
    st.caption('Pairwise equal-LCOS crossings are linearly interpolated between 25 samples; they need not be the cheapest option overall. No crossing is assumed beyond the plotted range. A missing line indicates undefined or infeasible LCOS. Nominal duration is not delivered full-power duration: initially the latter is τ × DoD × RTE in this model. Linear cost extrapolation is exploratory, especially at long durations for compressed gas and batteries.')
    if data is None: st.caption('Annual reference: cycles, price and degradation fixed at current inputs. Points exceeding 8,760 hours of sequential charging plus discharging are excluded.')
    else: st.caption('Hourly: dispatch is repeated for each duration and operating year; cycles and charging costs are recomputed. Historical 2025 profile is held fixed.')
    st.download_button('Export duration results (CSV)',frame.to_csv(index=False),'duration_analysis.csv','text/csv')


def utilization_tab(p,fx,simulation):
    st.header('Utilization Rate'); st.caption('Germany | Annual-input controlled experiment; all other current parameters, including effective annual degradation, remain fixed.')
    lo,hi=st.slider('Annual DoD cycles',1,730,(25,365),key='util_range')
    if lo==hi: st.info('Choose a non-zero cycle range.'); return
    frame=sweep(p,fx,'N',np.linspace(lo,hi,41))
    fig=px.line(frame,x='Input',y='LCOS (€/MWh)',color='Technology',color_discrete_map=TECH_COLOURS,markers=False,labels={'Input':'Annual DoD cycles'})
    fig.update_traces(connectgaps=False)
    data,_,out,_=simulation
    for n in NAMES:
        base=annual_value(p[n],fx)
        if np.isfinite(base): fig.add_scatter(x=[p[n]['N']],y=[base],mode='markers',name=n+' reference',marker=dict(color=TECH_COLOURS[n],symbol='circle',size=10))
        if out is not None:
            s,_,parts=out[n]; v=sum(parts.values())
            if np.isfinite(v): fig.add_scatter(x=[s['DoD cycles']],y=[v],mode='markers',name=n+' hourly 2025',marker=dict(color=TECH_COLOURS[n],symbol='diamond',size=11))
    fig.update_layout(height=460,legend_title_text=''); st.plotly_chart(fig,use_container_width=True)
    st.caption('Circles = current annual reference; diamonds = first-year simulated cycles with lifetime hourly LCOS. Hourly points need not lie on the curves because charging prices and later-year utilization differ. Points can extend beyond the selected sweep. Infeasible annual cycles are omitted. Fixed degradation isolates utilization; battery cycle-ageing feedback is not modelled in this experiment.')
    st.download_button('Export utilization results (CSV)',frame.to_csv(index=False),'utilization_analysis.csv','text/csv')


def sensitivity_cases(p,pct,price_delta,eta_delta,rate_delta,grid_delta,hourly=False):
    options=[('Power CAPEX','cP',pct,'relative'),('Energy CAPEX','cE',pct,'relative'),('Fixed O&M','f',pct,'relative'),('Variable O&M','v',pct,'relative'),('Round-trip efficiency','eta',eta_delta,'absolute'),('Real discount rate','r',rate_delta,'absolute'),('Grid fee after year 20','grid',grid_delta,'absolute')]
    if not hourly: options.append(('Charging electricity price','price',price_delta,'absolute'))
    out=[]
    for label,key,delta,kind in options:
        lo=p[key]*(1-delta) if kind=='relative' else p[key]-delta
        hi=p[key]*(1+delta) if kind=='relative' else p[key]+delta
        if key!='price':lo=max(.0001 if key=='eta' else 0.,lo)
        if key in ('eta','r'):hi=min(1.,hi)
        out.append((label,key,lo,hi))
    return out


def adjusted_sensitivity_case(base, changes, hourly=False):
    """Apply signed live adjustments to a copy; historical price shift is separate."""
    q=dict(base)
    for key in ('cP','cE','f','v'):
        q[key]=max(0.,base[key]*(1+changes[key]/100))
    q['eta']=min(1.,max(.0001,base['eta']+changes['eta']/100))
    q['r']=min(1.,max(0.,base['r']+changes['r']/100))
    q['grid']=max(0.,base['grid']+changes['grid'])
    if not hourly:
        q['price']=base['price']+changes['price']
    return q, changes['price'] if hourly else 0.


def live_sensitivity(base,fx,hourly,data,baseline):
    st.subheader('Live LCOS — adjusted scenario')
    st.caption('Move any slider left or right to reduce or increase that input. All live adjustments are applied together to the selected technology. Zero restores the current Input Parameters; those inputs are not overwritten.')
    metrics=st.container()
    cols=st.columns(2)
    changes={}
    specs=[('cP','Power CAPEX (%)',50),('cE','Energy CAPEX (%)',50),
           ('f','Fixed O&M (%)',50),('v','Variable O&M (%)',50),
           ('eta','Round-trip efficiency (percentage points)',20),('r','Discount rate (percentage points)',10),
           ('price','Hourly electricity price shift (€/MWh)' if hourly else 'Charging electricity price change (€/MWh)',100),
           ('grid','Post-exemption grid fee change (€/MWh)',60)]
    for j,(key,label,limit) in enumerate(specs):
        changes[key]=cols[j%2].slider(label,-limit,limit,0,key='live_sens_'+key)
    q,shift=adjusted_sensitivity_case(base,changes,hourly)
    if hourly:
        if q==base and shift==0:
            adjusted=baseline
        else:
            shifted=data if shift==0 else data.assign(price_eur_mwh=data.price_eur_mwh+shift)
            adjusted=hourly_analysis_values(shifted,[q],fx)[0]
    else:
        adjusted=annual_value(q,fx)
    with metrics:
        a,b,c=st.columns(3)
        a.metric('Baseline LCOS',f'{baseline:,.2f} €/MWh' if np.isfinite(baseline) else 'Undefined')
        b.metric('Adjusted LCOS',f'{adjusted:,.2f} €/MWh' if np.isfinite(adjusted) else 'Undefined',
                 delta=f'{adjusted-baseline:+,.2f} €/MWh' if np.isfinite(adjusted) and np.isfinite(baseline) else None,
                 delta_color='inverse')
        c.metric('Relative LCOS change',f'{100*(adjusted-baseline)/abs(baseline):+.2f}%' if np.isfinite(adjusted) and np.isfinite(baseline) and abs(baseline)>1e-12 else '—')
    if not np.isfinite(adjusted):
        st.warning('Adjusted scenario has no defined feasible LCOS (infeasible annual utilization or no delivered energy).')
    st.caption('Efficiency, discount rate and grid fees are bounded to valid model ranges. Degradation is held fixed. Grid fee changes apply only after year 20.' + (' Hourly dispatch is recalculated when efficiency changes; the price shift does not alter the surplus-based dispatch rule.' if hourly else ''))


def sensitivity_tab(p,fx,simulation):
    st.header('Sensitivity Analysis'); st.caption('Germany | One-at-a-time sensitivity around the current inputs. Ranges are analyst-defined stress tests, not statistical confidence intervals.')
    n=st.selectbox('Technology',NAMES,key='sensitivity_tech')
    mode=st.radio('Scenario',[REFERENCE_LABEL,HOURLY_LABEL],horizontal=True,key='sensitivity_mode')
    hourly=mode==HOURLY_LABEL; data=simulation[0] if hourly else None
    if hourly and data is None: st.warning('Historical data unavailable. Select annual reference.'); return
    base=p[n]
    baseline=hourly_analysis_values(data,[base],fx)[0] if hourly else annual_value(base,fx)
    live_sensitivity(base,fx,hourly,data,baseline)
    st.divider()
    st.subheader('One-at-a-time sensitivity ranges')
    st.caption('These sliders set symmetric test ranges for the existing tornado chart; they do not change the live scenario above.')
    a,b,c=st.columns(3)
    pct=a.slider('CAPEX / O&M variation (%)',0,50,20,key='sens_pct')/100
    eta=b.slider('Efficiency variation (percentage points)',0,20,5,key='sens_eta')/100
    rate=c.slider('Discount-rate variation (percentage points)',0,10,2,key='sens_r')/100
    a,b=st.columns(2)
    price=a.slider('Charging price variation (€/MWh)',0,100,20,key='sens_price')
    grid=b.slider('Post-exemption grid fee variation (€/MWh)',0,60,29,key='sens_grid')
    base=p[n]; opts=sensitivity_cases(base,pct,price,eta,rate,grid,hourly)
    cases=[base]+[dict(base,**{key:x}) for _,key,lo,hi in opts for x in (lo,hi)]
    vals=hourly_analysis_values(data,cases,fx) if hourly else [annual_value(q,fx) for q in cases]
    baseline=vals[0]; rows=[]
    for j,(label,key,lo,hi) in enumerate(opts): rows.append({'Parameter':label,'Low input':lo,'High input':hi,'LCOS low input':vals[1+2*j],'LCOS high input':vals[2+2*j]})
    if hourly:
        # Dispatch is independent of price. Uniform shifts therefore preserve all flows.
        values=[hourly_analysis_values(data.assign(price_eur_mwh=data.price_eur_mwh+shift),[base],fx)[0] for shift in (-price,price)]
        rows.append({'Parameter':'Hourly electricity price shift (€/MWh)','Low input':-price,'High input':price,'LCOS low input':values[0],'LCOS high input':values[1]})
    f=pd.DataFrame(rows); f['Low input Δ']=f['LCOS low input']-baseline; f['High input Δ']=f['LCOS high input']-baseline
    f['Impact']=f[['Low input Δ','High input Δ']].abs().max(axis=1); f=f.sort_values('Impact',ascending=True)
    if not np.isfinite(baseline): st.warning('Current baseline has no defined feasible LCOS. Adjust Input Parameters.'); return
    fig=go.Figure()
    for k,color in [('Low input Δ','#24958C'),('High input Δ','#D97757')]:fig.add_bar(y=f.Parameter,x=f[k],orientation='h',name=k,marker_color=color)
    fig.update_layout(barmode='group',height=480,xaxis_title='Change from baseline (€/MWh)',legend_title_text=''); st.plotly_chart(fig,use_container_width=True)
    st.dataframe(f.drop(columns='Impact').round(4),hide_index=True,use_container_width=True)
    st.caption('Low/high refer to input values, not resulting LCOS. Efficiency and discount rate are fractions in the table. Non-negative cost and rate bounds and physical efficiency bounds are enforced. Missing outcomes indicate infeasibility or no discharge. Hourly price sensitivity shifts all historical prices without changing the surplus-based dispatch rule. Grid fee changes affect only operating years after year 20.')
    st.download_button('Export sensitivity results (CSV)',f.drop(columns='Impact').to_csv(index=False),'sensitivity_analysis.csv','text/csv')


def main():
    st.set_page_config(page_title='SERTS | LCOS',layout='wide'); st.title('SERTS Assignment'); st.markdown('### Techno-economic comparison of electricity storage technologies')
    overview,method,inputs,hourly,duration,utilization,sensitivity=st.tabs(['Overview','Methodology','Input Parameters','Hourly Grid Balancing','Storage Duration & Break-even','Utilization Rate','Sensitivity Analysis'])
    with inputs:
        st.header('Input Parameters'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}) — technology and daily load shifting reference data, Tables 10, 13–14. German market scenario; not a project-specific validation.')
        st.button('Reset all parameters to reference values',on_click=reset_inputs,key='reset_all_parameters')
        st.caption('Restores the original German reference scenario for all three technologies and the exchange rate, including documented scenario assumptions.')
        fx=st.number_input('Exchange rate (USD per EUR)',min_value=.01,value=DEFAULT_FX,step=.01,format='%.4f',key=FX_KEY); st.caption('USD-denominated investment and O&M inputs are converted to EUR; charging and grid fees are already in EUR. FX = 1.13 is a rounded conversion assumption.')
        p={n:{} for n in NAMES}
        cols=st.columns([2,1]+[1.4]*3)
        for c,label in zip(cols,['Parameter','Unit']+NAMES): c.write(label)
        for k,sym,label,unit,_,source in FIELDS:
            cols=st.columns([2,1]+[1.4]*3); cols[0].markdown(f'${sym}$ — {label}'); cols[1].write(unit)
            for c,n in zip(cols[2:],NAMES):
                default=BASE[n][k]; lo=1 if k=='T' else .0001 if k in ('P','tau','DoD','eta','N') else -1000. if k=='price' else 0.; hi=1. if k in ('DoD','eta','r') else .9999 if k=='d' else None
                p[n][k]=c.number_input(f'{n}: {label}',min_value=lo,max_value=hi,value=default,step=1 if k=='T' else .0001 if unit=='fraction' else .01 if k in ('price','grid') else 1.,key=n+k,label_visibility='collapsed',format='%d' if k=='T' else '%.4f')
        st.caption('Li-ion degradation: 0.015 + 0.00005 × 365 × 0.8 = 0.0296 (Eq. 5–6). It is an independent effective rate here; if Li-ion cycles or DoD change, update d consistently with Eq. 5–6. Hydrogen lifetime: 20 years (Tables 13 and 16; Table 14 note differs). PHS variable O&M is neglected in the source.')
        st.markdown(f'[German day-ahead mean 2025]({PRICE_SOURCE}): 89.32 EUR/MWh; not a measured storage charging price. [Kühne (2016), pp. 180–182]({CYCLE_SOURCE}): 50–125 equivalent full cycles for new pumped storage in a German system model. We select 100 DoD cycles (90 nominal turnovers under our convention), an approximate scenario transfer. Li-ion and compressed hydrogen retain 365 literature cycles; no German project-specific evidence is claimed.')
        st.markdown(f'[§ 118(6) EnWG]({GRID_LAW}): this scenario assumes eligible new installations returning electricity to the same grid, with zero fees for years 1–20. Thereafter the editable fee applies. The default 28.60 EUR/MWh is a [2026 average transmission reference]({GRID_SOURCE}), not a storage tariff or future forecast. Capacity charges and other levies are excluded.')
        st.subheader('Parameter comparison'); label=st.selectbox('Parameter',[f[2] for f in FIELDS]); field=next(f for f in FIELDS if f[2]==label); st.plotly_chart(px.bar(x=NAMES,y=[p[n][field[0]] for n in NAMES],labels={'x':'Technology','y':field[3]},title=label),use_container_width=True)
    with method:
        st.header('Methodology'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}), pp. 14–17. Replacement term omitted as in the source for these three technologies. Grid fees added following the cost category in Friedel et al. (2026), DOI 10.1016/j.est.2026.120679. All equations apply independently to each technology.')
        st.latex(MAIN_COLOURED)
        st.markdown('**Formula development**')
        st.markdown(f'<span style="color:{BLUE};font-weight:600">Blue</span> — Aduama et al. (2026): base LCOS structure and annual energy and cost equations.<br><span style="color:{GREEN};font-weight:600">Green</span> — grid-fee cost extension, following Friedel et al. (2026); the volumetric fee and exemption schedule are our German scenario implementation.<br><span style="color:{ORANGE};font-weight:600">Orange</span> — existing Aduama inputs adapted to the German scenario (annual cycles and charging price; not new LCOS terms).',unsafe_allow_html=True)
        st.markdown('**Supporting equations**')
        for eq in EQ_COLOURED: st.latex(eq)
        st.caption('All calculated costs in EUR, energy in MWh; FX converts only USD technology cost inputs. Constant real scenario values (2025 price and 2026 fee proxy, no escalation). Rates entered as fractions. Hydrogen uses compressed gas, not a cavern. In the annual-input reference, cycles and charging prices are independent inputs. See Hourly Grid Balancing for the alternative time-resolved scenario.')
        st.subheader('Input parameter definitions')
        widths=[1.15,2.1,1.5,2.8]
        for col,label in zip(st.columns(widths),['Symbol','Parameter','Unit','Source']): col.markdown('**'+label+'**')
        for _,sym,label,unit,_,source in FIELDS:
            cols=st.columns(widths,vertical_alignment='center')
            cols[0].latex(sym)
            cols[1].write(label)
            cols[2].write(unit)
            cols[3].write(source)
    with overview:
        st.header('Overview')
        scenario=st.radio('LCOS scenario | Germany', [REFERENCE_LABEL,HOURLY_LABEL],horizontal=True,key='overview_scenario')
        use_hourly=scenario==HOURLY_LABEL
        reference={n:calculate(p[n],fx) for n in NAMES}
        # Streamlit tabs execute together. Fetch and simulate once per input set;
        # both displays share the identical cached results.
        simulation=get_simulation(p,fx)
        show_overview(p,fx,reference,simulation,use_hourly)
    with hourly:
        hourly_tab(p,fx,reference,simulation)
    with duration:
        duration_tab(p,fx,simulation)
    with utilization:
        utilization_tab(p,fx,simulation)
    with sensitivity:
        sensitivity_tab(p,fx,simulation)
if __name__=='__main__':
    import sys
    if '--prepare-2025' in sys.argv:
        data, provenance = fetch_chart_hourly(2025)
        save_snapshot(data, provenance)
        print(f'Saved {len(data)} validated hours to {SNAPSHOT}')
    else:
        main()
