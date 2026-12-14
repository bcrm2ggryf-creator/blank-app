import math
from copy import deepcopy
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from lcos_model import (BASELINE, PARAMETERS, SOURCE, COLORS, COMPONENTS,
                        evaluate, compare, summary, sweep, crossings, dispatch)
from technology_inputs import initialize_parameters, show_technology_inputs
from grid_data import fetch_year, parse_csv, demo

st.set_page_config(page_title='LCOS Model | SERTS Assignment',page_icon='⚡',layout='wide',initial_sidebar_state='expanded')
initialize_parameters()
techs=st.session_state['technology_parameters']
g=st.session_state['general_parameters']
unit=g['currency']; cost_label=f'LCOS ({unit}/MWh)'


def plot(fig,key):
    fig.update_layout(legend_title_text=None,margin=dict(l=15,r=15,t=45,b=15))
    st.plotly_chart(fig,use_container_width=True,key=key)


def export(df,name):
    st.download_button('Download CSV',df.to_csv(index=False).encode(),file_name=name+'.csv',mime='text/csv',key='download_'+name)


def table(df):
    st.dataframe(df.round(3),use_container_width=True,hide_index=True)


def cost_summary(results,prefix):
    rows=summary(results).rename(columns={'LCOS':cost_label,'CAPEX':f'CAPEX ({unit})','PV lifetime costs':f'PV lifetime costs ({unit})'})
    cols=st.columns(3)
    for col,(name,r) in zip(cols,results.items()):
        with col:
            st.metric(name,f'{r["lcos"]:,.2f} {unit}/MWh' if math.isfinite(r['lcos']) else 'N/A')
            st.caption(f'{r["cycles"]:,.1f} full cycles/year · {r["utilization"]:.1f}% discharge utilization')
    valid={n:r['lcos'] for n,r in results.items() if math.isfinite(r['lcos'])}
    if valid:
        best=min(valid.values()); winners=[n for n,c in valid.items() if abs(c-best)<1e-8]
        st.write('**Lowest LCOS:** '+', '.join(winners))
    else: st.warning('No discharged energy. LCOS is undefined.')
    if any(r['capped'] for r in results.values()): st.warning('At least one technology cannot reach the requested cycles. Physical annual time limits are applied.')
    fig=px.bar(rows,x='Technology',y=cost_label,color='Technology',color_discrete_map=COLORS,text_auto='.2f')
    fig.update_layout(showlegend=False); plot(fig,prefix+'_lcos')
    parts=pd.DataFrame([{'Technology':n,'Component':k,cost_label:v} for n,r in results.items() for k,v in r['unit_parts'].items()])
    st.subheader('LCOS cost breakdown')
    plot(px.bar(parts,x='Technology',y=cost_label,color='Component',category_orders={'Component':COMPONENTS},barmode='relative'),prefix+'_parts')
    st.caption('Residual value is a cost credit. All components are discounted and divided by discounted discharge.')
    table(rows); export(rows,prefix+'_results')
    export(parts,prefix+'_cost_breakdown')


def overview():
    st.header('Overview')
    st.caption('Analytical comparison with a common target cycle count; actual cycles may be capped by the annual time budget.')
    st.write(f'**Scenario:** {g["power"]:g} MW · {g["duration"]:g} h · {g["cycles"]:g} target cycles/year · {g["discount"]:g}% discount rate · {g["years"]:g} years')
    cost_summary(compare(techs,g),'overview')


def duration_page():
    st.header('Storage Duration')
    st.caption('Vary usable discharge duration while holding power and target full cycles fixed. Capacity and feasible throughput change.')
    a,b=st.columns(2)
    low=a.number_input('Minimum duration (h)',.25,8759.,1.,.25,key='dur_low')
    high=b.number_input('Maximum duration (h)',.5,8760.,168.,1.,key='dur_high')
    if high<=low: st.error('Maximum must be greater than minimum.'); return
    x=np.geomspace(low,high,180); df=sweep(techs,g,x,'duration').rename(columns={'x':'Duration (h)','LCOS':cost_label})
    log=st.checkbox('Logarithmic duration axis',True)
    plot(px.line(df,x='Duration (h)',y=cost_label,color='Technology',color_discrete_map=COLORS,log_x=log,hover_data=['Actual cycles/year','Cycle limit applied']), 'duration_line')
    plot(px.line(df,x='Duration (h)',y='Actual cycles/year',color='Technology',color_discrete_map=COLORS,log_x=log),'duration_cycles')
    st.subheader('Pairwise break-even durations')
    if g['cycles']==0: st.info('No crossings can be evaluated at zero throughput.')
    else:
        roots=crossings(techs,g,x)
        if roots.empty: st.info('No pairwise crossing detected in this range.')
        else:
            roots=roots.rename(columns={'LCOS':cost_label}); table(roots); export(roots,'break_even_durations')
    st.caption('Crossings are located from sampled sign changes and refined numerically. A pairwise crossing need not be the globally cheapest option; tangencies may not be detected.')
    export(df,'duration_sweep')


def utilization_page():
    st.header('Utilization Rate')
    st.caption('Fixed storage duration; actual full cycles are capped by charging and discharging time. Discharge utilization = annual discharged MWh / (MW × 8760 h).')
    upper=st.number_input('Maximum target full cycles/year',1.,100000.,365.,10.)
    df=sweep(techs,g,np.linspace(1.,upper,180),'cycles').rename(columns={'x':'Target cycles/year','LCOS':cost_label})
    df['Discharge utilization (%)']=df['Actual cycles/year']*g['duration']/8760*100
    axis=st.radio('Horizontal axis',['Target cycles/year','Actual cycles/year','Discharge utilization (%)'],horizontal=True)
    plot(px.line(df,x=axis,y=cost_label,color='Technology',color_discrete_map=COLORS,hover_data=['Cycle limit applied']),'util_line')
    plot(px.line(df,x='Target cycles/year',y='Actual cycles/year',color='Technology',color_discrete_map=COLORS),'util_actual')
    export(df,'utilization_sweep')


def sensitivity_page():
    st.header('Sensitivity Analysis')
    name=st.selectbox('Technology',list(techs)); p=techs[name]
    change=st.slider('One-at-a-time parameter variation (%)',5,50,20,5)/100
    base=evaluate(p,g)['lcos']
    if not math.isfinite(base): st.warning('Set a positive target cycle count first.'); return
    rows=[]
    variables=[('technology',k,v) for k,v in PARAMETERS.items()]+[('general','discount','Discount rate'),('general','price','Charging electricity price'),('general','cycles','Target cycles'),('general','duration','Storage duration')]
    for group,key,label in variables:
        outcomes=[]; actual_values=[]
        for f in [1-change,1+change]:
            pp,gg=deepcopy(p),deepcopy(g); target=pp if group=='technology' else gg
            v=target[key]*f
            if key in ('efficiency','dod'): v=min(100,max(.01,v))
            if key=='lifetime': v=max(1,round(v))
            target[key]=v; actual_values.append(v); outcomes.append(evaluate(pp,gg)['lcos'])
        rows.append({'Parameter':label,'Low input':actual_values[0],'High input':actual_values[1],'Low input LCOS':outcomes[0],'High input LCOS':outcomes[1],'Low delta':outcomes[0]-base,'High delta':outcomes[1]-base})
    df=pd.DataFrame(rows); df['Magnitude']=df[['Low delta','High delta']].abs().max(axis=1); df=df.sort_values('Magnitude')
    fig=go.Figure()
    fig.add_bar(y=df.Parameter,x=df['Low delta'],orientation='h',name='Lower input')
    fig.add_bar(y=df.Parameter,x=df['High delta'],orientation='h',name='Higher input')
    fig.update_layout(barmode='group',xaxis_title=f'Change from baseline ({unit}/MWh)',height=550)
    fig.add_vline(x=0,line_color='gray'); plot(fig,'tornado')
    st.caption(f'Baseline: {base:.2f} {unit}/MWh. Percent changes are relative; efficiencies are bounded at 100%, lifetime rounded to whole years. A zero baseline parameter remains zero.')
    table(df.drop(columns='Magnitude')); export(df,'sensitivity_tornado')
    st.subheader('Competitiveness map')
    c1,c2=st.columns(2)
    max_d=c1.number_input('Maximum map duration (h)',2.,8760.,168.,1.)
    max_c=c2.number_input('Maximum map target cycles/year',2.,100000.,365.,10.)
    ds=np.geomspace(1,max_d,45); cs=np.linspace(1,max_c,40); names=list(techs)
    winners=[]; labels=[]; data=[]
    for c in cs:
        zrow=[]; lrow=[]
        for d in ds:
            res=compare(techs,g,duration=d,cycles=c); best=min(v['lcos'] for v in res.values()); tied=[n for n in names if abs(res[n]['lcos']-best)<1e-8]
            zrow.append(names.index(tied[0]) if len(tied)==1 else 3); lrow.append(' / '.join(tied)+f': {best:.2f} {unit}/MWh'); data.append({'Duration (h)':d,'Target cycles/year':c,'Lowest technology':' / '.join(tied),cost_label:best})
        winners.append(zrow); labels.append(lrow)
    palette=[COLORS[n] for n in names]+['#888888']; scale=[]
    for i,color in enumerate(palette): scale.extend([[i/4,color],[(i+1)/4,color]])
    fig=go.Figure(go.Heatmap(x=ds,y=cs,z=winners,text=labels,hovertemplate='Duration: %{x:.2f} h<br>Target cycles: %{y:.1f}<br>%{text}<extra></extra>',zmin=-.5,zmax=3.5,colorscale=scale,colorbar=dict(tickvals=[0,1,2,3],ticktext=names+['Tie'])))
    fig.update_xaxes(type='log',title='Duration (h)'); fig.update_yaxes(title='Target cycles/year'); plot(fig,'competitiveness_map')
    st.caption('Lowest analytical LCOS at each combination; technology-specific feasibility caps are applied, so delivered throughput can differ.')
    export(pd.DataFrame(data),'competitiveness_map')


@st.cache_data(ttl=86400,show_spinner=False)
def cached_year(year): return fetch_year(year)


def grid_page():
    st.header('Grid Simulation')
    st.caption('Hourly renewable-only residual load scenario, not an optimized market dispatch or a full German system model.')
    st.markdown('[Fraunhofer ISE Energy-Charts API](https://api.energy-charts.info/) · [Bundesnetzagentur SMARD download center](https://www.smard.de/home/downloadcenter/download-marktdaten)')
    mode=st.radio('Data source',['Germany — Energy-Charts','Upload hourly CSV','Synthetic demonstration (not real data)'])
    if mode=='Germany — Energy-Charts':
        year=st.number_input('Reference year',2019,2025,2025,1)
        if st.button('Load historical data'):
            try:
                with st.spinner('Requesting public historical data...'):
                    frame,provenance=cached_year(int(year))
                st.session_state['grid_data']=(mode,frame,provenance,int(year))
            except Exception as e:
                st.session_state.pop('grid_data',None); st.error(f'Data retrieval failed: {e}. Use the CSV import or explicitly select the synthetic demonstration.')
        saved=st.session_state.get('grid_data')
        if not saved or saved[0]!=mode or saved[3]!=year: st.info('Load the selected historical year to run the simulation.'); return
        frame,provenance=saved[1:3]
    elif mode=='Upload hourly CSV':
        st.caption('Required columns: timestamp (UTC or offset-aware ISO 8601), demand_mw, renewables_mw. One complete year, one row per hour, average MW.')
        upload=st.file_uploader('Hourly dataset',type=['csv'])
        source=st.text_input('Dataset source / citation',placeholder='Author, year, URL, preprocessing')
        if upload is None: return
        if not source.strip(): st.info('Enter the data source before simulation.'); return
        try: frame=parse_csv(upload.getvalue()); provenance='User-provided: '+source
        except Exception as e: st.error(str(e)); return
    else:
        frame=demo(); provenance='Synthetic demonstration — deterministic artificial profiles, not German measurements.'
        st.warning(provenance)
    st.caption(provenance)
    export(frame,'hourly_input_data')
    scale=st.slider('Renewable generation multiplier (scenario assumption)',.25,4.,1.,.05)
    residual=frame.demand_mw.to_numpy()-frame.renewables_mw.to_numpy()*scale
    st.caption('Positive residual = deficit; negative residual = surplus. Only surplus charges the store. Initial and final state of charge are balanced for a repeated year. Target cycles are not imposed on dispatch.')
    results={}; traces={}; rows=[]
    for name,p in techs.items():
        flow,start,end=dispatch(residual,p,g)
        flow.insert(0,'timestamp',frame.timestamp)
        discharge=flow['Discharge (MWh)'].sum(); charge=flow['Charge (MWh)'].sum()
        results[name]=evaluate(p,g,annual=(discharge,charge))
        results[name]['utilization']=discharge/(g['power']*len(frame))*100
        traces[name]=flow
        rows.append({'Technology':name,'Charged MWh':charge,'Discharged MWh':discharge,'Initial SOC MWh':start,'Final SOC MWh':end,'Remaining system deficit MWh':flow['Remaining deficit (MWh)'].sum(),'Unused system surplus MWh':flow['Unused surplus (MWh)'].sum()})
    st.subheader('Dispatch results'); table(pd.DataFrame(rows)); export(pd.DataFrame(rows),'grid_dispatch_summary')
    cost_summary(results,'grid')
    st.subheader('Hourly dispatch explorer')
    name=st.selectbox('Technology to display',list(techs),key='grid_tech')
    day=st.slider('Starting day of dataset',1,len(frame)//24,1); length=st.select_slider('Displayed days',[1,3,7,14,30],7)
    start=(day-1)*24; stop=min(len(frame),start+length*24)
    subset=traces[name].iloc[start:stop]
    system=pd.DataFrame({'timestamp':frame.timestamp,'Demand MW':frame.demand_mw,'Renewables MW':frame.renewables_mw*scale,'Residual MW':residual}).iloc[start:stop]
    plot(px.line(system,x='timestamp',y=['Demand MW','Renewables MW','Residual MW']),'grid_system')
    plot(px.line(subset,x='timestamp',y=['Charge (MWh)','Discharge (MWh)']),'grid_flows')
    plot(px.line(subset,x='timestamp',y='SOC (MWh)',title='State of charge (discharge-equivalent MWh)'),'grid_soc')
    export(traces[name],'hourly_dispatch_'+name.replace(' ','_'))
    st.caption('Fixed charging energy price from General Model Assumptions; this is not day-ahead price optimization. The selected year repeats over the economic horizon.')


def methodology():
    st.header('Methodology & Sources')
    st.subheader('Discounted cash flow')
    st.latex(r'LCOS=\frac{I_0+\sum_{t=1}^{T}(O_t+C_t+R_t)/(1+r)^t-S_T/(1+r)^T}{\sum_{t=1}^{T}E_{out,t}/(1+r)^t}')
    st.latex(r'E_{usable}=P_{out}D,\qquad E_{nominal}=E_{usable}/DoD')
    st.latex(r'I_0=1000(P_{out}c_P+E_{nominal}c_E)')
    st.latex(r'N_{actual}=\min\left(N_{target},\frac{8760}{D(1+1/(\eta q))}\right)')
    st.latex(r'E_{out}=N_{actual}E_{usable},\qquad E_{in}=E_{out}/\eta')
    st.markdown('''**Definitions:** Power is in MW, duration in hours, energy in MWh, cost coefficients in USD/kW and USD/kWh, `q` is charge/discharge power ratio and `η` is round-trip efficiency. Currency conversion is applied only to literature monetary inputs when EUR is selected.

Annual fixed O&M is discharge MW × 1000 × fixed unit cost; variable O&M is discharged energy × variable cost. Charging cost is charged MWh × scenario electricity price. Operating cash flows occur at year end. Full initial CAPEX is reinvested at calendar-life boundaries strictly before the horizon; a straight-line residual value for the last installation is credited at the horizon. Real constant costs and throughput are assumed. In the hourly model all round-trip losses are assigned to charging and SOC is expressed in deliverable electrical MWh.''')
    st.subheader('References')
    st.markdown(f'''- [Aduama et al. (2026), A multi-perspective review of grid-scale energy storage technologies, Journal of Energy Storage 166, 122230, Tables 12–13]({SOURCE}) — preliminary technology inputs.
- [PNNL, LCOS estimates](https://www.pnnl.gov/projects/esgc-cost-performance/lcos-estimates) — methodological context.
- [Agora Energiewende (2026), Everything you always wanted to know about battery storage](https://www.agora-energiewende.org/publications/everything-you-always-wanted-to-know-about-battery-storage) — independent comparison, not used as numerical inputs.
- [Fraunhofer ISE Energy-Charts API](https://api.energy-charts.info/) — historical public net generation and grid load, CC BY 4.0 unless stated otherwise.
- [Bundesnetzagentur SMARD](https://www.smard.de/home/downloadcenter/download-marktdaten) — alternative market-data source.''')
    st.subheader('Scientific limitations')
    st.markdown('''This is a research prototype, not a validated investment-grade model. The literature is a secondary review and technology configurations, original cost years, nominal energy definitions and hydrogen cavern costs need primary-source validation. Linear cost scaling is assumed and charge power ratio does not reprice CAPEX. Replacing an entire pumped hydro plant or hydrogen system at one calendar lifetime and linear residual value are simplifications; civil works and equipment should eventually be separated. Cycle aging, degradation, self-discharge, availability, construction time, taxes, geography, network constraints, ancillary services, and market revenues are excluded. The renewable-only grid scenario excludes conventional generation, imports, exports and other flexibility; it is not a forecast of actual system shortages. Synthetic data are clearly labeled and must not be used as evidence for Germany. Sensitivity results are conditional scenarios, not probability distributions.''')
    st.caption('Model version 0.2 — preliminary research prototype')


st.title('SERTS Assignment')
st.subheader('A techno-economic comparison of lithium-ion batteries, pumped hydro and hydrogen storage based on the Levelized Cost of Storage.')
st.divider()
st.sidebar.title('LCOS Model')
page=st.sidebar.radio('Navigation',['Overview','Input Parameters','Storage Duration','Utilization Rate','Sensitivity Analysis','Grid Simulation','Methodology & Sources'])
st.sidebar.divider()
st.sidebar.caption(f'{g["power"]:g} MW · {g["duration"]:g} h · {g["cycles"]:g} target cycles/year · {unit}')
st.sidebar.caption('Preliminary research prototype · v0.2')
{'Overview':overview,'Input Parameters':show_technology_inputs,'Storage Duration':duration_page,'Utilization Rate':utilization_page,'Sensitivity Analysis':sensitivity_page,'Grid Simulation':grid_page,'Methodology & Sources':methodology}[page]()
