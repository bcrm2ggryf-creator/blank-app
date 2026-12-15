"""SERTS LCOS model — first transparent analytical version."""
from copy import deepcopy
import math

# 1. SOURCES AND BASELINE INPUTS
FRIEDEL = 'https://doi.org/10.1016/j.est.2026.120679'
JUELCH = 'https://doi.org/10.1016/j.apenergy.2016.08.165'
ADUAMA = 'https://doi.org/10.1016/j.est.2026.122230'
PYPSA = 'https://github.com/PyPSA/technology-data/blob/master/outputs/costs_2025.csv'
SMARD = 'https://www.bundesnetzagentur.de/1087156'
ECB = 'https://data.ecb.europa.eu/data/concepts/united-states-dollar'
GRID = 'https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/EN/2026/20260527_agnes.html'
FX = 1.13  # USD per EUR, ECB 2025 annual average
NAMES = ['Lithium-ion', 'Pumped Hydro', 'Hydrogen (cavern)']
# Aduama Table 13: nominal energy capacity treated here as discharge-equivalent.
# Hydrogen: PyPSA costs_2025, Hydrogen-charger/discharger/store rows.
# Mapping assumption: charge and discharge power costs on electrical nameplate;
# cavern cost converted from internal H2 kWh to nominal output-equivalent kWh.
BASE = {
    NAMES[0]: dict(rte=86., dod=80., life=15, build=12, power=245/FX,
                   energy=179/FX, fixed=8/FX, fixed_energy=0., variable=.3/FX,
                   replace=100., residual=0.),
    NAMES[1]: dict(rte=80., dod=90., life=40, build=60, power=1706/FX,
                   energy=169/FX, fixed=15.9/FX, fixed_energy=0., variable=0.,
                   replace=100., residual=0.),
    NAMES[2]: dict(rte=100*.6963*.4869, dod=95., life=30, build=36,
                   power=(1038257.3947+1034058.8665)/1000,
                   energy=6.01/.4869,
                   fixed=(1038257.3947*.005473+1034058.8665*.005307)/1000,
                   fixed_energy=6.01/.4869*.0043, variable=0.,
                   replace=100., residual=0.)
}
GENERAL = dict(power=100., duration=8., cycles=250., years=30, wacc=8.,
               inflation=2., price=89.32, grid=0., grid_growth=2.)
TECH_FIELDS = [
    ('rte','Round-trip efficiency','%',.01,100.,.1, 'Electrical output divided by charging input; determines charging energy.'),
    ('dod','Depth of discharge','%',.01,100.,.1, 'Usable share of nominal discharge-equivalent capacity.'),
    ('life','Technical lifetime / replacement interval','years',1,100,1,'Simplified interval between replacements; not the common project horizon.'),
    ('build','Construction period','months',0,240,1,'Initial capital is compounded to the commercial operation date.')]
COST_FIELDS = [
    ('power','Power CAPEX','EUR/kW',0.,100000.,1.,'Combined charge/discharge equipment per kW of discharge rating, with equal electrical power ratings.'),
    ('energy','Energy CAPEX','EUR/kWh',0.,100000.,.1,'Per nominal discharge-equivalent kWh before DoD; not per usable kWh.'),
    ('fixed','Power-related fixed OPEX','EUR/kW/year',0.,10000.,.1,'Annual fixed costs proportional to rated electrical discharge power.'),
    ('fixed_energy','Capacity-related fixed OPEX','EUR/kWh/year',0.,10000.,.01,'Annual fixed costs proportional to nominal discharge-equivalent capacity.'),
    ('variable','Variable OPEX','EUR/MWh discharged',0.,10000.,.1,'Operating costs per MWh of electrical output, excluding electricity and grid fees.'),
    ('replace','Replacement cost share','%',0.,100.,1.,'Percentage of initial CAPEX repeated at each lifetime interval, before the final year.'),
    ('residual','Terminal residual value share','%',0.,100.,1.,'User-assumed terminal recovery value as percentage of original CAPEX; not a market valuation.')]
GEN_FIELDS = [
    ('power','Discharge power','MW',.01,100000.,1.,'Equal charging and discharging electrical nameplate power; common to all technologies.'),
    ('duration','Usable discharge duration','h',.01,8760.,.5,'Time at rated output; usable energy equals power times duration.'),
    ('cycles','Equivalent full discharge cycles','cycles/year',0.,8760.,1.,'Requested annual throughput divided by usable electrical output capacity.'),
    ('years','Common analysis period','years',1,100,1,'Common economic horizon, independent of technology lifetime.'),
    ('wacc','Nominal discount rate (WACC)','%',0.,50.,.25,'Discounts future cost and energy flows; nominal rate for nominal cash flows.'),
    ('inflation','OPEX / replacement cost escalation','%/year',-10.,30.,.1,'Inflation proxy applied to operating costs, replacement and terminal recovery.'),
    ('price','Charging electricity price','EUR/MWh input',-500.,5000.,1.,'Fixed nominal charging price. Default is market-wide 2025 average, not actual storage purchase price.'),
    ('grid','Charging grid fee','EUR/MWh input',0.,5000.,1.,'Effective volumetric fee scenario, not an automatic statutory tariff.'),
    ('grid_growth','Grid fee escalation','%/year',-10.,30.,.1,'Annual nominal change of the volumetric grid fee.')]

# 2. CALCULATION — no Streamlit dependency

def calculate(p, g):
    """All costs in EUR, energy in MWh; t=0 is commercial operation date."""
    eta = p['rte']/100
    dod = p['dod']/100
    r, pi, esc = (g[k]/100 for k in ('wacc','inflation','grid_growth'))
    P, d, N, T = g['power'], g['duration'], g['cycles'], g['years']
    # Same requested service, no hidden clipping of cycles.
    max_cycles = 8760/(d*(1+1/eta))
    usable = P*d
    nominal = usable/dod
    initial = 1000*(P*p['power']+nominal*p['energy'])
    fv = initial*(1+r)**(p['build']/12)
    if N > max_cycles+1e-9 or N <= 0:
        return dict(lcos=None, max_cycles=max_cycles, usable=usable, nominal=nominal,
                    initial=initial, reason='No energy output' if N<=0 else 'Infeasible annual cycle target')
    eout = usable*N
    ein = eout/eta
    annual_opex = 1000*(P*p['fixed']+nominal*p['fixed_energy']) + eout*p['variable']
    pv = dict(Initial_CAPEX=fv, OPEX=0., Charging=0., Grid_fees=0., Replacement=0., Residual=0.)
    discounted_energy = 0.
    rows = []
    for t in range(1,T+1):
        disc = (1+r)**t
        O = annual_opex*(1+pi)**t
        C = ein*g['price']
        G = ein*g['grid']*(1+esc)**t
        I = initial*p['replace']/100*(1+pi)**t if t<T and t%p['life']==0 else 0.
        R = initial*p['residual']/100*(1+pi)**t if t==T else 0.
        for k,v in [('OPEX',O),('Charging',C),('Grid_fees',G),('Replacement',I),('Residual',-R)]:
            pv[k]+=v/disc
        discounted_energy += eout/disc
        rows.append(dict(Year=t, OPEX=O, Charging=C, Grid_fees=G, Replacement=I,
                         Residual=R, Net_discounted_cost=(O+C+G+I-R)/disc,
                         Discharged_MWh=eout, Discounted_MWh=eout/disc))
    return dict(lcos=sum(pv.values())/discounted_energy, max_cycles=max_cycles,
                usable=usable, nominal=nominal, initial=initial, compounded=fv,
                annual_output=eout, annual_input=ein, annual_opex=annual_opex,
                discounted_energy=discounted_energy, pv=pv, rows=rows,
                utilization=100*N*d/8760)

# 3. USER INTERFACE

def main():
    import streamlit as st
    import pandas as pd
    import plotly.express as px
    st.set_page_config(page_title='SERTS Assignment | LCOS', layout='wide')
    st.title('SERTS Assignment')
    st.markdown('### A Techno-Economic Comparison for the Levelized Cost of Storage of Lithium-Ion Batteries, Pumped Hydro, and Hydrogen Storage for Grid Balancing')
    st.caption('Analytical model • Version 1 • Preliminary reference data • Base cost year: 2025')
    st.divider()
    def key(name,k): return 'restart_'+name+'_'+k
    for name,p in BASE.items():
        for k,v in p.items(): st.session_state.setdefault(key(name,k),v)
    for k,v in GENERAL.items(): st.session_state.setdefault(key('common',k),v)
    def reset():
        for name,p in BASE.items():
            for k,v in p.items(): st.session_state[key(name,k)]=v
        for k,v in GENERAL.items(): st.session_state[key('common',k)]=v
    # All tabs share the same state; no widget state is lost when switching tabs.
    overview, method, inputs = st.tabs(['Overview','Methodology','Input Parameters'])
    with inputs:
        st.header('Input Parameters')
        st.caption('Edit any value. All monetary inputs are in EUR at the base cost date unless stated otherwise.')
        st.button('Reset all inputs to reference values', on_click=reset)
        st.markdown(f'**Reference dataset:** [Aduama et al. (2026), Table 13]({ADUAMA}) for Li-ion and pumped hydro; [PyPSA technology-data, costs_2025.csv]({PYPSA}) for the hydrogen cavern system (Hydrogen-charger, Hydrogen-discharger, Hydrogen-store; based on Viswanathan et al., 2022). [ECB 2025 exchange rate]({ECB}): 1 EUR = 1.13 USD.')
        st.info('Literature estimates are not German project quotations. Hydrogen is a separate cavern-specific scenario. Construction periods, replacement shares and residual values are provisional assumptions.')
        def matrix(fields):
            cols=st.columns([2,1,1,1])
            for c,label in zip(cols,['Parameter',*NAMES]): c.markdown('**'+label+'**')
            for k,label,unit,low,high,step,helptext in fields:
                cols=st.columns([2,1,1,1])
                cols[0].write(f'{label} ({unit})')
                for c,name in zip(cols[1:],NAMES):
                    c.number_input(f'{name}: {label}', min_value=low,max_value=high,step=step,
                                   key=key(name,k),label_visibility='collapsed',help=helptext,
                                   format='%d' if isinstance(step,int) else '%.3f')
        st.subheader('1. Technical parameters')
        matrix(TECH_FIELDS)
        st.caption('RTE, DoD and lifetime: Aduama Table 13 (Li-ion, PSH); hydrogen RTE = 0.6963 × 0.4869, lifetime = 30 years (PyPSA); hydrogen DoD = 95% borrowed as a provisional assumption from Aduama. Construction durations 12 / 60 / 36 months are own illustrative assumptions; not verified site-specific figures.')
        st.subheader('2. Technology-specific economic parameters')
        matrix(COST_FIELDS)
        st.caption('Aduama Table 13 costs converted from constant 2025 USD to EUR using 1.13 USD/EUR; PSH variable OPEX is neglected in that source. Energy-related fixed OPEX = 0 for Li-ion/PSH because only power-related fixed OPEX is used. Hydrogen: power cost = sum of charger/discharger entries (assumed equal electrical rating), energy cost = 6.01 / 0.4869 EUR per nominal electrical output-equivalent kWh, fixed OPEX calculated from component FOM. Hydrogen variable OPEX = 0 is an unverified placeholder; compression/auxiliary costs and exact nameplate cost basis require validation. Replacement 100% and residual 0% are own scenario settings, not measured values.')
        p={name:{k:st.session_state[key(name,k)] for k in BASE[name]} for name in NAMES}
        st.subheader('3. Visual comparison of technology inputs')
        fields={f[1]:f for f in TECH_FIELDS+COST_FIELDS}
        selected=st.multiselect('Select parameters to compare', list(fields),default=['Round-trip efficiency','Energy CAPEX'])
        for label in selected:
            k,_,unit,*_=fields[label]
            data=pd.DataFrame({'Technology':NAMES, 'Value':[p[n][k] for n in NAMES]})
            fig=px.bar(data,x='Technology',y='Value',color='Technology',text_auto='.3~g',title=label,labels={'Value':unit})
            fig.update_layout(showlegend=False); st.plotly_chart(fig,width='stretch',key='input_chart_'+k)
        st.divider()
        st.subheader('4. Common operational and financial assumptions')
        for k,label,unit,low,high,step,helptext in GEN_FIELDS:
            st.number_input(f'{label} ({unit})', min_value=low,max_value=high,step=step,key=key('common',k),help=helptext,format='%d' if isinstance(step,int) else '%.2f')
        st.markdown(f'**Sources:** [Friedel et al. (2026), Table 1 and Eqs. 2–6]({FRIEDEL}) motivate the common financial inputs; 8% WACC, 2% inflation, 2% grid fee escalation follow their assumptions (not independently estimated German WACC). [Bundesnetzagentur: 2025 electricity market]({SMARD}) reports 89.32 EUR/MWh average day-ahead price. [Aduama, Table 14]({ADUAMA}) provides application-specific power, duration and cycling ranges. The 100 MW, 8 h, 250 cycles and 30-year common horizon are selected analytical scenario settings, not a measured operating profile.')
        st.markdown(f'**Grid fees:** 0 EUR/MWh is a zero-fee scenario, not a legal eligibility determination. Friedel Table 3 gives 57 EUR/MWh for Germany using older data; this can be tested manually. [Bundesnetzagentur: grid tariff reform, May 2026]({GRID}). Confirm site, commissioning date and storage-specific treatment before selecting an applicable tariff.')
        g={k:st.session_state[key('common',k)] for k in GENERAL}
        export=pd.DataFrame([{'Technology':n,**p[n]} for n in NAMES])
        st.download_button('Download technology inputs (CSV)',export.to_csv(index=False),'technology_inputs.csv','text/csv')
        st.download_button('Download common assumptions (CSV)',pd.DataFrame([g]).to_csv(index=False),'common_assumptions.csv','text/csv')
    with method:
        st.header('Methodology')
        st.markdown(f'**Main source:** [Friedel et al. (2026), A comparison of long duration energy storage technologies based on levelized cost of storage]({FRIEDEL}), pp. 5–6, Eqs. (2)–(6). **Extension:** [Jülch (2016), Comparison of electricity storage options using levelized cost of storage (LCOS) method]({JUELCH}), pp. 1596–1597, Eqs. (1)–(7).')
        st.write('Our own adaptation combines both approaches. LCOS is the discounted cost per MWh of discharged electricity. The commercial operation date is t = 0; annual cash and energy flows are booked at year-end from year 1 to T.')
        st.latex(r'LCOS=\frac{FV(CAPEX)+\sum_{t=1}^{T}\frac{O_t+C_t+G_t+I_{rep,t}-R_t}{(1+r)^t}}{\sum_{t=1}^{T}\frac{E_{out,t}}{(1+r)^t}}')
        st.table(pd.DataFrame([
            ['LCOS','EUR/MWh','Discounted lifetime cost per MWh discharged'],['CAPEX','EUR','Initial investment, before construction financing'],['FV(CAPEX)','EUR','Investment compounded to start of operation'],['O_t','EUR/year','Operating and maintenance cost'],['C_t','EUR/year','Cost of charging electricity'],['G_t','EUR/year','Volumetric charging grid fees'],['I_rep,t','EUR','Replacement investment at year t'],['R_t','EUR','Terminal residual value (zero before T)'],['E_out,t','MWh/year','Electrical energy discharged'],['r','fraction/year','Nominal WACC'],['t, T','years','Year index and common analysis period']],columns=['Symbol','Unit','Meaning']))
        st.subheader('Supporting equations')
        st.latex(r'FV(CAPEX)=CAPEX(1+r)^{CP/12}')
        st.caption('Friedel Eq. (3): CP = construction period in months; all initial investment assumed paid at construction start.')
        st.latex(r'E_u=P d,\qquad E_n=E_u/DoD,\qquad CAPEX=1000(c_P P+c_E E_n)')
        st.caption('Friedel Eqs. (4)–(6); Jülch Eq. (3) and cost separation. P [MW], d [h], E_u usable and E_n nominal discharge-equivalent capacity [MWh]; DoD fraction, c_P [EUR/kW], c_E [EUR/kWh]. Factor 1000 converts MW/MWh to kW/kWh.')
        st.latex(r'E_{out,t}=E_u N,\quad E_{in,t}=E_{out,t}/\eta,\quad N_{max}=8760/[d(1+1/\eta)]')
        st.caption('Friedel Eqs. (4)–(5) and RTE in Eq. (2). N = equivalent cycles/year; eta = round-trip efficiency. Own time-limit derivation assumes equal charge/discharge power, no simultaneous operation or downtime. Infeasible targets are not silently capped.')
        st.latex(r'O_t=[1000(Pf_P+E_nf_E)+v E_{out,t}](1+\pi)^t')
        st.caption('Friedel Eq. (2), extended with fixed and variable OPEX: f_P [EUR/kW/year], f_E [EUR/kWh/year], v [EUR/MWh output], pi = nominal annual escalation fraction.')
        st.latex(r'C_t=E_{in,t}c_{el},\qquad G_t=E_{in,t}g_0(1+e_g)^t')
        st.caption('Friedel Eq. (2): fixed nominal charging price c_el, initial grid fee g_0 [EUR/MWh input], constant annual grid fee escalation e_g.')
        st.latex(r'I_{rep,t}=\begin{cases}q\,CAPEX(1+\pi)^t & t<T,\ t\ \mathrm{multiple\ of}\ L\\0 & \mathrm{otherwise}\end{cases}')
        st.latex(r'R_t=\begin{cases}s\,CAPEX(1+\pi)^T & t=T\\0 & t<T\end{cases}')
        st.caption('Jülch Eqs. (1)–(2) motivate replacement and recovery values; the specific scheduling, shares and escalation are our simplifying assumptions. L = technical lifetime in integer years; q = replacement share; s = terminal residual share (both fractions of original CAPEX). Percentages entered in the UI are divided by 100.')
        st.subheader('Scope and limitations')
        st.write('Electricity-to-electricity comparison at equal usable discharge power and duration. All amounts use a 2025 starting cost basis with nominal escalation; the result is a discounted levelized nominal cost, not a constant-real-price tariff. Energy output is constant per operating year. Component-specific replacement, cycle aging, self-discharge, downtime, site-specific cost scaling, taxes, and decommissioning are not yet modeled. The data sources and capacity mappings are preliminary. This is not a reproduction of either original paper.')
        st.write('Grid balancing in this study means hourly energy shifting between renewable generation and demand, not frequency regulation or reserve-market participation. This version does not yet simulate German hourly data: cycles and charging price are scenario inputs. The later dispatch model will provide actual annual input/output and charging costs.')
    with overview:
        st.header('Overview')
        st.write('Compare three electricity storage technologies under the same analytical service assumptions. Use Methodology to inspect the equations and Input Parameters to change assumptions.')
        st.warning('Preliminary analytical scenario only — not yet a validated German grid-balancing result.')
        results={n:calculate(p[n],g) for n in NAMES}
        cols=st.columns(3)
        for c,n in zip(cols,NAMES):
            result=results[n]
            c.metric(n,'N/A' if result['lcos'] is None else f"{result['lcos']:,.2f} EUR/MWh")
            if result['lcos'] is None: c.caption(result['reason']+f"; max {result['max_cycles']:.1f} cycles/year")
        st.caption(f"Common scenario: {g['power']:g} MW · {g['duration']:g} h · {g['cycles']:g} cycles/year · {g['years']} years · WACC {g['wacc']:g}%")
        valid=[{'Technology':n,'LCOS (EUR/MWh)':v['lcos']} for n,v in results.items() if v['lcos'] is not None]
        if valid:
            fig=px.bar(pd.DataFrame(valid),x='Technology',y='LCOS (EUR/MWh)',color='Technology',text_auto='.2f')
            fig.update_layout(showlegend=False); st.plotly_chart(fig,width='stretch')
        if len(valid)!=len(NAMES): st.info('A full like-for-like comparison requires a feasible positive cycle target for all technologies.')
        summary=pd.DataFrame([{'Technology':n,'Usable capacity (MWh)':v['usable'],'Nominal equivalent (MWh)':v['nominal'],'Initial CAPEX (EUR)':v['initial'],'Max cycles/year':v['max_cycles'],'Annual output (MWh)':v.get('annual_output'),'Annual charging (MWh)':v.get('annual_input'),'LCOS (EUR/MWh)':v['lcos']} for n,v in results.items()])
        st.dataframe(summary.round(2),width='stretch',hide_index=True)
        with st.expander('Calculation details: discounted cost components'):
            for n,v in results.items():
                if v['lcos'] is not None:
                    st.markdown('**'+n+'**')
                    st.dataframe(pd.DataFrame([{'Component':k,'Discounted EUR':x,'EUR/MWh output':x/v['discounted_energy']} for k,x in v['pv'].items()]).round(2),width='stretch',hide_index=True)
                    st.caption(f"Discounted discharged energy: {v['discounted_energy']:,.2f} MWh")
        st.download_button('Download results (CSV)',summary.to_csv(index=False),'lcos_results.csv','text/csv')

if __name__ == '__main__':
    main()
