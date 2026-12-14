"""Streamlit input screen with persistent scenario and scientific provenance."""
from copy import deepcopy
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from lcos_model import BASELINE, PARAMETERS, GENERAL, SOURCE, COLORS


def initialize_parameters():
    if 'technology_parameters' not in st.session_state:
        st.session_state['technology_parameters']=deepcopy(BASELINE)
    if 'general_parameters' not in st.session_state:
        st.session_state['general_parameters']=deepcopy(GENERAL)


def _store(group, key, technology=None):
    widget=f'_tech_{technology}_{key}' if technology else f'_general_{key}'
    if technology:
        st.session_state[group][technology][key]=st.session_state[widget]
    else:
        st.session_state[group][key]=st.session_state[widget]


def reset_parameters():
    st.session_state['technology_parameters']=deepcopy(BASELINE)
    for t,p in BASELINE.items():
        for k,v in p.items(): st.session_state[f'_tech_{t}_{k}']=v


def reset_general():
    st.session_state['general_parameters']=deepcopy(GENERAL)
    for k,v in GENERAL.items(): st.session_state[f'_general_{k}']=v


def _number(group,key,label,minimum,maximum,step,technology=None,hidden=False,help=None):
    widget=f'_tech_{technology}_{key}' if technology else f'_general_{key}'
    if widget not in st.session_state:
        st.session_state[widget]=st.session_state[group][technology][key] if technology else st.session_state[group][key]
    st.number_input(label,min_value=float(minimum),max_value=float(maximum),step=float(step),
                    format='%.0f' if key in ['years','lifetime'] else '%.2f',key=widget,
                    label_visibility='collapsed' if hidden else 'visible',help=help,
                    on_change=_store,args=(group,key,technology))


def show_technology_inputs():
    initialize_parameters()
    st.header('Input Parameters')
    st.subheader('Technology-specific parameters')
    st.caption(f'Reference: [Aduama et al. (2026), Journal of Energy Storage — Tables 12 and 13]({SOURCE}). Original USD values; projected 2025 costs. Hydrogen configuration and cost basis require validation.')
    st.button('Reset to literature values',on_click=reset_parameters)
    cols=st.columns([2.4,1.5,1.5,1.5])
    for c,t in zip(cols,['Parameter']+list(BASELINE)): c.markdown(f'**{t}**')
    for key,label in PARAMETERS.items():
        cols=st.columns([2.4,1.5,1.5,1.5]); cols[0].write(label)
        minimum=0.01 if key in ('efficiency','dod') else 1. if key=='lifetime' else 0.
        maximum=100. if key in ('efficiency','dod') else 150. if key=='lifetime' else 1000000.
        for col,t in zip(cols[1:],BASELINE):
            with col:
                _number('technology_parameters',key,f'{t}: {label}',minimum,maximum,1. if key=='lifetime' else .1,t,True,f'Literature baseline: {BASELINE[t][key]}')
    techs=st.session_state['technology_parameters']
    st.caption(f'{sum(techs[t][k]!=BASELINE[t][k] for t in BASELINE for k in PARAMETERS)} parameters modified from literature baseline.')
    st.divider()
    st.subheader('Visual technology comparison')
    selected=st.multiselect('Select parameters to compare',list(PARAMETERS),default=['capex_power','capex_energy'],format_func=PARAMETERS.get)
    if not selected: st.caption('Select at least one parameter.')
    for i in range(0,len(selected),2):
        cols=st.columns(2)
        for col,key in zip(cols,selected[i:i+2]):
            df=pd.DataFrame({'Technology':list(techs),'Value':[techs[t][key] for t in techs]})
            fig=px.bar(df,x='Technology',y='Value',color='Technology',color_discrete_map=COLORS,text_auto='.3~g',title=PARAMETERS[key])
            fig.update_layout(showlegend=False,xaxis_title=None,yaxis_title=PARAMETERS[key],height=330,margin=dict(l=10,r=10,t=55,b=10))
            with col: st.plotly_chart(fig,use_container_width=True,key=f'input_plot_{key}')
    st.caption('Separate axes are used because different parameters have different units.')
    st.divider()
    st.subheader('General model assumptions')
    st.caption('User-defined scenario settings, not literature-derived observations. Equal power CAPEX is assumed; changing the charge/discharge ratio does not reprice equipment.')
    st.button('Reset model assumptions',on_click=reset_general)
    g=st.session_state['general_parameters']
    if '_general_currency' not in st.session_state: st.session_state['_general_currency']=g['currency']
    st.radio('Output and charging price currency',['USD','EUR'],key='_general_currency',horizontal=True,on_change=_store,args=('general_parameters','currency'))
    g=st.session_state['general_parameters']
    if g['currency']=='EUR':
        _number('general_parameters','eur_per_usd','EUR per USD (scenario conversion, not a verified historical exchange rate)',.01,5.,.01)
        st.caption('USD technology costs are multiplied by this factor. Enter a documented exchange rate for publication. Re-enter the charging price in EUR; changing currency does not convert it automatically.')
    else: st.caption('All monetary calculations use USD. The charging price is entered in USD/MWh.')
    entries=[('power','Reference discharge power (MW)',.1,100000.,10.),('duration','Usable discharge duration (h)',.25,8760.,1.),('cycles','Target full cycles/year',0.,100000.,10.),('discount','Real discount rate (%)',0.,50.,.5),('price',f'Charging electricity price ({g["currency"]}/MWh)',0.,10000.,5.),('years','Analysis horizon (years)',1.,100.,1.),('charge_ratio','Charge/discharge power ratio',.05,10.,.1)]
    for i in range(0,len(entries),2):
        for col,entry in zip(st.columns(2),entries[i:i+2]):
            with col: _number('general_parameters',*entry)
    if g['charge_ratio']!=1: st.warning('Charge power ratio is varied without additional charger CAPEX; treat as an exploratory dispatch sensitivity only.')
    with st.expander('Data quality and limitations'):
        st.markdown('''- USD literature costs are not harmonized to a common real-euro price year.
- Pumped hydro variable O&M is set to zero as neglected in the reference.
- Hydrogen technology is generic; cavern-specific costs are not established here.
- CAPEX energy basis is interpreted as nominal discharge-equivalent capacity; verify against primary engineering sources.
- Calendar replacement is modeled; cycle degradation, self-discharge, and component-specific replacement are not yet modeled.
- Currency and all general settings are explicit assumptions.''')
    st.download_button('Download scenario (JSON)',json.dumps({'technology_parameters':techs,'general_parameters':g,'source':SOURCE},indent=2),file_name='lcos_scenario.json',mime='application/json')
