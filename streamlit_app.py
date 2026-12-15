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
import io
from plotly import graph_objects as go
from plotly.subplots import make_subplots

DATA_API='https://api.energy-charts.info/'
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


def hourly_tab(p,fx,reference):
    st.header('Hourly Grid Balancing | Germany')
    st.markdown('**Purpose:** compare independent storage projects against the same historical renewable residual load. This is a rule-based energy-shifting scenario, not frequency regulation, market arbitrage or a prediction of outages.')
    st.markdown('**1 · Data → 2 · Residual load → 3 · Storage dispatch → 4 · Annual indicators → 5 · LCOS**')
    st.markdown('[Energy-Charts API / Fraunhofer ISE](https://api.energy-charts.info/) — German public net generation and grid load (MW); [Bundesnetzagentur | SMARD.de](https://www.smard.de/home/downloadcenter/download-marktdaten) — DE-LU day-ahead prices (EUR/MWh), via Energy-Charts. CC BY 4.0. The German calendar year is aligned in UTC; 15-minute powers and prices are averaged to one-hour intervals. Hourly prices before October 2025 are retained if already hourly. Missing or duplicate intervals are rejected.')
    year=int(st.selectbox('Historical calendar year',[2025,2024,2023],key='hourly_year'))
    mode=st.radio('Data input',['Download historical data','Upload prepared hourly CSV'],horizontal=True,key='hourly_mode')
    key=f'hourly_data_{year}'
    data=None; provenance=None
    if mode=='Download historical data':
        if st.button('Download data and prepare simulation',key='fetch_hourly'):
            try:
                with st.spinner('Downloading and validating historical data…'):
                    st.session_state[key]=fetch_hourly(year)
            except Exception as exc:st.error(f'Data retrieval failed: {exc}. Use the CSV option. No substitute data were generated.')
        if key in st.session_state:data,provenance=st.session_state[key]
    else:
        st.caption('CSV: timestamp (ISO 8601 with offset), demand_mw, renewables_mw, price_eur_mwh. Complete German calendar year; hourly averages, decimal points. Record the original dataset and preprocessing.')
        st.download_button('Download CSV column template',','.join(HOURLY_COLUMNS)+'\n','hourly_template.csv','text/csv')
        file=st.file_uploader('Prepared hourly CSV',type='csv',key='hourly_upload')
        source=st.text_input('Uploaded dataset source / preprocessing',key='hourly_csv_source')
        if file is not None:
            try:
                data=validate_hourly(pd.read_csv(io.BytesIO(file.getvalue())),year)
                provenance='User-supplied CSV: '+file.name+' | '+(source or 'Source not specified; not independently verified.')
            except Exception as exc:st.error(str(exc))
    with st.expander('Methodology and interpretation',expanded=data is None):
        st.markdown('**Literature basis:** [Bhattacharyya et al. (2024), Sections 3.1–3.2, p. 5](https://doi.org/10.1016/j.egycc.2024.100131) uses excess power and storage energy balances; [Irshad et al. (2026), Section 2.1, p. 3](https://doi.org/10.1016/j.est.2026.122862) compares technologies using hourly power, efficiency and SOC constraints. Our greedy rule is an adaptation, not their optimization or a replication. LCOS follows Aduama et al. (2026) and the existing grid-fee extension.')
        st.latex(r'R_h=L_h-G_{RE,h},\quad S_h=\max(-R_h,0),\quad D_h=\max(R_h,0)')
        st.latex(r'K_t=P\tau DoD(1-d)^{t-1},\quad \Delta h=1\,\mathrm{h}')
        st.latex(r'E_{ch,h}=\min(S_h\Delta h,P\Delta h,K_t-B_{h-1})')
        st.latex(r'E_{dis,h}=\min(D_h\Delta h,P\Delta h,\eta_{RTE}B_{h-1})')
        st.latex(r'B_h=B_{h-1}+E_{ch,h}-E_{dis,h}/\eta_{RTE},\quad 0\leq B_h\leq K_t')
        st.latex(r'R_h^{after}=R_h+(E_{ch,h}-E_{dis,h})/\Delta h')
        st.latex(r'E_{d,t}=\sum_h E_{dis,h},\quad C_{charge,t}=\sum_h E_{ch,h}p_h')
        st.latex(r'N_{cycles,t}=\frac{\sum_h E_{ch,h}}{K_t},\quad \bar p_{elec,t}=\frac{C_{charge,t}}{\sum_h E_{ch,h}}')
        st.latex(MAIN_COLOURED)
        st.markdown('**Conventions:** input-equivalent capacity and all round-trip losses on discharge preserve the Aduama annual energy convention. Rated charge and discharge power are both P (own assumption). A repeated-year warm-up sets initial SOC equal to final SOC. The historical year is repeated across project life with declining usable capacity; effective degradation stays fixed at the input value (not recalibrated from simulated cycles). Grid-fee and CAPEX/O&M conventions are unchanged. The manual cycles and charging price inputs are not used in hourly LCOS. Positive residual load is not unserved demand, and negative residual load is not measured curtailment: conventional generation, imports/exports, network constraints and other flexibility are not modelled. Existing storage and load are not removed from historical observations. Each project is simulated separately, not simultaneously. No construction/replacement costs, price feedback, self-discharge, ramps or market revenue.')
    if data is None:return
    st.caption(provenance)
    st.download_button('Download validated hourly input data',data.to_csv(index=False),'hourly_input.csv','text/csv')
    st.subheader('1. Historical market data and residual load')
    residual=data.demand_mw-data.renewables_mw
    a,b,c=st.columns(3); a.metric('Validated hours',len(data)); b.metric('Renewable surplus hours',int((residual<0).sum())); c.metric('Mean day-ahead price',f'{data.price_eur_mwh.mean():.2f} €/MWh')
    week=st.slider('Start hour of 7-day window',0,len(data)-168,0,step=24,key='hourly_week')
    w=data.iloc[week:week+168].copy(); w['residual_mw']=w.demand_mw-w.renewables_mw
    fig=make_subplots(rows=3,cols=1,shared_xaxes=True,subplot_titles=('Grid load and selected renewable production','Renewable residual load: negative = surplus','Day-ahead electricity price'),vertical_spacing=.09)
    for field,name,color in [('demand_mw','Load','#64748b'),('renewables_mw','Renewables','#24958C')]:fig.add_trace(go.Scatter(x=w.timestamp,y=w[field],name=name,line=dict(color=color)),row=1,col=1)
    fig.add_trace(go.Scatter(x=w.timestamp,y=w.residual_mw,name='Residual load',line=dict(color='#3978B9')),row=2,col=1);fig.add_hline(y=0,row=2,col=1)
    fig.add_trace(go.Scatter(x=w.timestamp,y=w.price_eur_mwh,name='Price',line=dict(color='#B86B19')),row=3,col=1)
    for row,unit in [(1,'MW'),(2,'MW'),(3,'EUR/MWh')]:fig.update_yaxes(title_text=unit,row=row,col=1)
    fig.update_layout(height=660,hovermode='x unified');st.plotly_chart(fig,use_container_width=True)
    st.caption('Window in UTC. Select a week to explore the time pattern; all 8,760/8,784 hours are used in the simulation. Residual load is a renewable-only accounting proxy.')
    st.subheader('2. Simulated operation and energy balance')
    try:
        out={n:hourly_lcos(data,p[n],fx) for n in NAMES}
    except ValueError as exc: st.error(str(exc));return
    tech=st.selectbox('Technology for hourly detail',NAMES,key='hourly_tech')
    x,s,annual,parts=out[tech]; v=x.iloc[week:week+168]
    fig=make_subplots(rows=3,cols=1,shared_xaxes=True,subplot_titles=('Charge (+) / discharge (−)','Stored energy (input-equivalent SOC)','Residual load before and after storage'),vertical_spacing=.09)
    fig.add_trace(go.Bar(x=v.timestamp,y=v.charge_mwh,name='Charging',marker_color='#3978B9'),row=1,col=1)
    fig.add_trace(go.Bar(x=v.timestamp,y=-v.discharge_mwh,name='Discharging',marker_color='#24958C'),row=1,col=1)
    fig.add_trace(go.Scatter(x=v.timestamp,y=v.soc_mwh,name='SOC',line=dict(color='#8C73C0')),row=2,col=1);fig.add_hline(y=s['Usable capacity MWh'],row=2,col=1,line_dash='dash')
    fig.add_trace(go.Scatter(x=v.timestamp,y=v.residual_mw,name='Before'),row=3,col=1);fig.add_trace(go.Scatter(x=v.timestamp,y=v.residual_after_mw,name='After'),row=3,col=1)
    for row,unit in [(1,'MWh/h'),(2,'MWh'),(3,'MW')]:fig.update_yaxes(title_text=unit,row=row,col=1)
    fig.update_layout(height=680,barmode='relative',hovermode='x unified');st.plotly_chart(fig,use_container_width=True)
    st.caption('SOC is limited by the dashed capacity line. The after-curve may nearly overlap the before-curve because a single project is small relative to national load.')
    monthly=x.assign(month=x.timestamp.dt.tz_convert('Europe/Berlin').dt.strftime('%Y-%m')).groupby('month')[['charge_mwh','discharge_mwh','loss_mwh']].sum().reset_index()
    st.plotly_chart(px.bar(monthly,x='month',y=['charge_mwh','discharge_mwh','loss_mwh'],barmode='group',labels={'value':'MWh','variable':'Energy flow'},title='Monthly energy flows — operating year 1'),use_container_width=True)
    st.subheader('3. Derived annual indicators (operating year 1)')
    summary=pd.DataFrame([{'Technology':n,**o[1]} for n,o in out.items()]);st.dataframe(summary,hide_index=True)
    c1,c2=st.columns(2)
    c1.plotly_chart(px.bar(summary,x='Technology',y='DoD cycles',color='Technology',color_discrete_map=TECH_COLOURS,title='Simulated annual DoD cycles'),use_container_width=True)
    fig=px.bar(summary,x='Technology',y='Charging price EUR/MWh',color='Technology',color_discrete_map=TECH_COLOURS,title='Energy-weighted charging price');fig.add_hline(y=data.price_eur_mwh.mean(),line_dash='dash',annotation_text='Market mean');c2.plotly_chart(fig,use_container_width=True)
    energy=summary.melt(id_vars='Technology',value_vars=['Charged MWh','Delivered MWh','Loss MWh'],var_name='Flow',value_name='MWh')
    st.plotly_chart(px.bar(energy,x='Technology',y='MWh',color='Flow',barmode='group',title='Annual electrical energy balance'),use_container_width=True)
    st.caption('DoD cycles are equivalent usable-capacity turnovers, not start counts. Price is weighted by actual charging MWh; a technology with no charging has no defined charging price. Surplus captured and deficit covered refer to the full national renewable-only residual quantities, not reliability.')
    st.subheader('4. LCOS: reference inputs vs simulated operation')
    compare=[]; components=[]
    for n,o in out.items():
        compare += [{'Technology':n,'Scenario':'Annual-input reference','EUR/MWh':sum(reference[n][4].values())},{'Technology':n,'Scenario':'Hourly simulation','EUR/MWh':sum(o[3].values())}]
        components += [{'Technology':n,'Component':k,'EUR/MWh':v} for k,v in o[3].items()]
        if not np.isfinite(sum(o[3].values())):st.warning(n+': no positive lifetime discharge; hourly LCOS is undefined.')
    st.plotly_chart(px.bar(pd.DataFrame(compare),x='Technology',y='EUR/MWh',color='Scenario',barmode='group',text_auto='.2f'),use_container_width=True)
    st.plotly_chart(px.bar(pd.DataFrame(components),x='Technology',y='EUR/MWh',color='Component',barmode='relative',title='Hourly LCOS cost components'),use_container_width=True)
    st.dataframe(pd.DataFrame(compare),hide_index=True)
    st.caption('Low utilization increases CAPEX and fixed O&M per delivered MWh. Negative wholesale prices may reduce purchase costs; LCOS is not profit or value of balancing. Each year repeats the historical profile with its own degraded capacity and cyclic SOC, then discounts its costs and delivered energy.')
    st.plotly_chart(px.line(annual,x='Year',y='Delivered MWh',markers=True,title='Lifetime annual discharge — '+tech),use_container_width=True)
    with st.expander('Annual cash flows and downloadable results'):
        st.dataframe(annual,hide_index=True)
        st.download_button('Download year-1 hourly dispatch',x.to_csv(index=False),'hourly_dispatch_'+tech.split()[0]+'.csv','text/csv')
        st.download_button('Download lifetime cash flows',annual.to_csv(index=False),'hourly_cashflows_'+tech.split()[0]+'.csv','text/csv')
        st.download_button('Download technology comparison',summary.to_csv(index=False),'hourly_comparison.csv','text/csv')
        st.download_button('Download LCOS comparison',pd.DataFrame(compare).to_csv(index=False),'hourly_lcos_comparison.csv','text/csv')


def main():
    st.set_page_config(page_title='SERTS | LCOS',layout='wide'); st.title('SERTS Assignment'); st.markdown('### Techno-economic comparison of electricity storage technologies')
    overview,method,inputs,hourly=st.tabs(['Overview','Methodology','Input Parameters','Hourly Grid Balancing'])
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
        st.header('Overview'); st.caption('German market scenario with literature technology data and assumed eligible 20-year grid-fee exemption; no hourly dispatch.'); results={n:calculate(p[n],fx) for n in NAMES}
        for c,n in zip(st.columns(3),NAMES): c.metric(n,f'{sum(results[n][4].values()):.2f} €/MWh')
        chart,menu=st.columns([4,1]); selected=menu.multiselect('Cost components',['CAPEX','O&M','Charging electricity','Grid fees'],default=['CAPEX','O&M','Charging electricity','Grid fees'])
        frame=pd.DataFrame([{'Technology':n,'Component':k,'EUR/MWh':v} for n in NAMES for k,v in results[n][4].items() if k in selected]);
        if selected: chart.plotly_chart(px.bar(frame,x='Technology',y='EUR/MWh',color='Component',barmode='relative',text_auto='.2f'),use_container_width=True)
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
                t=st.selectbox('Operating year',range(1,int(a['T'])+1),key='year'+n); row=rows[t-1]
                show_calculation('Annual delivered energy', EQ[2],
                    rf'E_{{d,{t}}}={g(E)}\times {g(a["DoD"])}\times {g(a["eta"])}\times {g(a["N"])}\times (1-{g(a["d"])})^{{{t-1}}}={g(row["Delivered_MWh"],2)}'+mwh)
                show_calculation('Annual charged energy', EQ[4],
                    rf'E_{{charge,{t}}}=\frac{{{g(row["Delivered_MWh"],2)}}}{{{g(a["eta"])}}}={g(row["Charged_MWh"],2)}'+mwh)
                show_calculation('Annual operation and maintenance costs', EQ[3],
                    rf'C_{{O\&M,{t}}}=\frac{{1000\times {g(a["f"])}\times {g(a["P"])}+{g(a["v"])}\times {g(row["Delivered_MWh"],2)}}}{{{g(fx)}}}={g(row["OM_EUR"],2)}'+eur)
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
                st.latex(rf'LCOS=\frac{{{g(sum(costs.values()),2)}}}{{{g(pvE,2)}}}={g(sum(parts.values()),2)}\;\mathrm{{EUR/MWh}}')
                st.dataframe(pd.DataFrame([{'Component':k,'Discounted EUR':costs[k],'EUR/MWh':v} for k,v in parts.items()]),hide_index=True)
    with hourly:
        hourly_tab(p,fx,results)
if __name__=='__main__': main()
