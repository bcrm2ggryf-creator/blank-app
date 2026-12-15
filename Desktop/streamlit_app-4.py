import pandas as pd
import plotly.express as px
import streamlit as st

PRICE_SOURCE='https://www.bundesnetzagentur.de/1087156'
GRID_LAW='https://www.gesetze-im-internet.de/enwg_2005/__118.html'
GRID_SOURCE='https://www.transnetbw.de/de/newsroom/news/vorlaeufige-netzentgelte-fuer-2027'
CYCLE_SOURCE='https://mediatum.ub.tum.de/doc/1280982/1280982.pdf'
EXEMPT_YEARS=20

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

def main():
    st.set_page_config(page_title='SERTS | LCOS',layout='wide'); st.title('SERTS Assignment'); st.markdown('### Techno-economic comparison of electricity storage technologies')
    overview,method,inputs=st.tabs(['Overview','Methodology','Input Parameters'])
    with inputs:
        st.header('Input Parameters'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}) — technology and daily load shifting reference data, Tables 10, 13–14. German market scenario; not a project-specific validation.')
        fx=st.number_input('Exchange rate (USD per EUR)',min_value=.01,value=1.13,step=.01,format='%.4f'); st.caption('USD-denominated investment and O&M inputs are converted to EUR; charging and grid fees are already in EUR. FX = 1.13 is a rounded conversion assumption.')
        p={n:{} for n in NAMES}
        cols=st.columns([2,1]+[1.4]*3)
        for c,label in zip(cols,['Parameter','Unit']+NAMES): c.write(label)
        for k,sym,label,unit,_,source in FIELDS:
            cols=st.columns([2,1]+[1.4]*3); cols[0].markdown(f'${sym}$ — {label}'); cols[0].caption(source); cols[1].write(unit)
            for c,n in zip(cols[2:],NAMES):
                default=BASE[n][k]; lo=1 if k=='T' else .0001 if k in ('P','tau','DoD','eta','N') else -1000. if k=='price' else 0.; hi=1. if k in ('DoD','eta','r') else .9999 if k=='d' else None
                p[n][k]=c.number_input(f'{n}: {label}',min_value=lo,max_value=hi,value=default,step=1 if k=='T' else .0001 if unit=='fraction' else .01 if k in ('price','grid') else 1.,key=n+k,label_visibility='collapsed',format='%d' if k=='T' else '%.4f')
        st.caption('Li-ion degradation: 0.015 + 0.00005 × 365 × 0.8 = 0.0296 (Eq. 5–6). It is an independent effective rate here; if Li-ion cycles or DoD change, update d consistently with Eq. 5–6. Hydrogen lifetime: 20 years (Tables 13 and 16; Table 14 note differs). PHS variable O&M is neglected in the source.')
        st.markdown(f'[German day-ahead mean 2025]({PRICE_SOURCE}): 89.32 EUR/MWh; not a measured storage charging price. [Kühne (2016), pp. 180–182]({CYCLE_SOURCE}): 50–125 equivalent full cycles for new pumped storage in a German system model. We select 100 DoD cycles (90 nominal turnovers under our convention), an approximate scenario transfer. Li-ion and compressed hydrogen retain 365 literature cycles; no German project-specific evidence is claimed.')
        st.markdown(f'[§ 118(6) EnWG]({GRID_LAW}): this scenario assumes eligible new installations returning electricity to the same grid, with zero fees for years 1–20. Thereafter the editable fee applies. The default 28.60 EUR/MWh is a [2026 average transmission reference]({GRID_SOURCE}), not a storage tariff or future forecast. Capacity charges and other levies are excluded.')
        st.subheader('Parameter comparison'); label=st.selectbox('Parameter',[f[2] for f in FIELDS]); field=next(f for f in FIELDS if f[2]==label); st.plotly_chart(px.bar(x=NAMES,y=[p[n][field[0]] for n in NAMES],labels={'x':'Technology','y':field[3]},title=label),use_container_width=True)
    with method:
        st.header('Methodology'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}), pp. 14–17. Replacement term omitted as in the source for these three technologies. Grid fees added following the cost category in Friedel et al. (2026), DOI 10.1016/j.est.2026.120679. All equations apply independently to each technology.'); st.latex(MAIN)
        for eq in EQ: st.latex(eq)
        st.caption('All calculated costs in EUR, energy in MWh; FX converts only USD technology cost inputs. Constant real scenario values (2025 price and 2026 fee proxy, no escalation). Rates entered as fractions. Hydrogen uses compressed gas, not a cavern. Hourly dispatch is not simulated; annual cycles and charging prices are independent inputs.')
        st.dataframe(pd.DataFrame([{'Symbol':s,'Parameter':l,'Unit':u,'Source':src} for _,s,l,u,_,src in FIELDS]),hide_index=True)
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
                st.write(f'Nominal capacity = {a["P"]:g} × {a["tau"]:g} = {E:g} MWh'); st.write(f'CAPEX = 1000 × ({a["cP"]:g} × {a["P"]:g} + {a["cE"]:g} × {E:g}) / {fx:g} = {costs["CAPEX"]:,.2f} EUR')
                t=st.selectbox('Operating year',range(1,int(a['T'])+1),key='year'+n); row=rows[t-1]
                st.write(f'Delivered energy = {E:g} × {a["DoD"]:g} × {a["eta"]:g} × {a["N"]:g} × (1 − {a["d"]:g})^{t-1} = {row["Delivered_MWh"]:,.2f} MWh')
                st.write(f'Charged energy = {row["Delivered_MWh"]:,.2f} / {a["eta"]:g} = {row["Charged_MWh"]:,.2f} MWh')
                st.write(f'O&M = (1000 × {a["f"]:g} × {a["P"]:g} + {a["v"]:g} × {row["Delivered_MWh"]:,.2f}) / {fx:g} = {row["OM_EUR"]:,.2f} EUR')
                st.write(f'Charging = {row["Charged_MWh"]:,.2f} × {a["price"]:g} = {row["Charging_EUR"]:,.2f} EUR')
                st.write(f'Grid fees = {row["Charged_MWh"]:,.2f} × {row["Grid_fee_EUR_per_MWh"]:g} = {row["Grid_EUR"]:,.2f} EUR'); st.write(f'Discount divisor = (1 + {a["r"]:g})^{t} = {row["Discount_divisor"]:.6f}')
                st.dataframe(pd.DataFrame(rows),hide_index=True); st.write(f'LCOS = {sum(costs.values()):,.2f} / {pvE:,.2f} = {sum(parts.values()):.2f} EUR/MWh')
                st.dataframe(pd.DataFrame([{'Component':k,'Discounted EUR':costs[k],'EUR/MWh':v} for k,v in parts.items()]),hide_index=True)
if __name__=='__main__': main()
