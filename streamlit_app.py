import pandas as pd
import plotly.express as px
import streamlit as st

NAMES=['Lithium-Ion','Pumped Hydro','Hydrogen (compressed gas)']
SOURCE='https://doi.org/10.1016/j.est.2026.122230'
FIELDS=[('P','P','System power','MW',100.,'Table 14'),('tau',r'\tau','Storage duration','h',4.,'Table 14'),('DoD','DoD','Depth of discharge','fraction',0.,'Table 13'),('eta',r'\eta_{RTE}','Round-trip efficiency','fraction',0.,'Table 13'),('N','N_{cycles}','Annual cycles','cycles/year',365.,'Table 14'),('d','d','Annual degradation','fraction',0.,'Table 10; Eq. 5–6'),('T','T','Project lifetime','years',20,'Table 13'),('cE','c_E','Energy CAPEX','USD/kWh',0.,'Table 13'),('cP','c_P','Power CAPEX','USD/kW',0.,'Table 13'),('f','f','Fixed O&M','USD/kW/year',0.,'Table 13'),('v','v','Variable O&M','USD/MWh',0.,'Table 13'),('price','p_{elec}','Charging price','USD/kWh',.027,'Table 14'),('r','r','Real discount rate','fraction',.06,'Section 4.3; Table 14')]
BASE={n:{k:default for k,_,_,_,default,_ in FIELDS} for n in NAMES}
for n,values in zip(NAMES,[(.8,.86,.0296,15,179.,245.,8.,.3),(.9,.8,.001,40,169.,1706.,15.9,0.),(.95,.35,.0175,20,294.,1883.,20.,2.)]):
    BASE[n].update(zip(['DoD','eta','d','T','cE','cP','f','v'],values))
EQ=[r'E_0=P\tau',r'C_{capex}=1000(c_P P+c_E E_0)',r'E_{d,t}=1000 E_0 DoD\eta_{RTE}N_{cycles}(1-d)^{t-1}',r'C_{O\&M,t}=1000 fP+v E_{d,t}/1000',r'C_{charge,t}=E_{d,t}p_{elec}/\eta_{RTE}']
MAIN=r'LCOS=\frac{C_{capex}+\sum_{t=1}^{T}\frac{C_{O\&M,t}+C_{charge,t}}{(1+r)^t}}{\sum_{t=1}^{T}\frac{E_{d,t}}{(1+r)^t}}'
def calculate(p,fx):
    E=p['P']*p['tau']; cap=1000*(p['cP']*p['P']+p['cE']*E); rows=[]
    for t in range(1,int(p['T'])+1):
        energy=1000*E*p['DoD']*p['eta']*p['N']*(1-p['d'])**(t-1); om=1000*p['f']*p['P']+p['v']*energy/1000; charge=energy/p['eta']*p['price']; df=(1+p['r'])**t
        rows.append(dict(Year=t,Delivered_kWh=energy,OM_USD=om,Charging_USD=charge,Discount_divisor=df,PV_energy_kWh=energy/df,PV_OM_USD=om/df,PV_charging_USD=charge/df))
    pvE=sum(x['PV_energy_kWh'] for x in rows); costs={'CAPEX':cap,'O&M':sum(x['PV_OM_USD'] for x in rows),'Charging electricity':sum(x['PV_charging_USD'] for x in rows)}
    parts={k:v/pvE*1000/fx for k,v in costs.items()}; return E,rows,costs,pvE,parts

def main():
    st.set_page_config(page_title='SERTS | LCOS',layout='wide'); st.title('SERTS Assignment'); st.markdown('### Techno-economic comparison of electricity storage technologies')
    overview,method,inputs=st.tabs(['Overview','Methodology','Input Parameters'])
    with inputs:
        st.header('Input Parameters'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}) — Daily operation / load shifting reference case, Tables 10, 13–14.')
        fx=st.number_input('Exchange rate (USD per EUR)',min_value=.01,value=1.13,step=.01,format='%.4f'); st.caption('Editable currency conversion only; default 2025 annual average (ECB).')
        p={n:{} for n in NAMES}
        cols=st.columns([2,1]+[1.4]*3)
        for c,label in zip(cols,['Parameter','Unit']+NAMES): c.write(label)
        for k,sym,label,unit,_,source in FIELDS:
            cols=st.columns([2,1]+[1.4]*3); cols[0].markdown(f'${sym}$ — {label}'); cols[0].caption(source); cols[1].write(unit)
            for c,n in zip(cols[2:],NAMES):
                default=BASE[n][k]; lo=1 if k=='T' else .0001 if k in ('P','tau','DoD','eta','N') else 0.; hi=1. if k in ('DoD','eta','r') else .9999 if k=='d' else None
                p[n][k]=c.number_input(f'{n}: {label}',min_value=lo,max_value=hi,value=default,step=1 if k=='T' else .0001 if unit=='fraction' or k=='price' else 1.,key=n+k,label_visibility='collapsed',format='%d' if k=='T' else '%.4f')
        st.caption('Li-ion degradation: 0.015 + 0.00005 × 365 × 0.8 = 0.0296 (Eq. 5–6). It is an independent effective rate here. Hydrogen lifetime: 20 years (Tables 13 and 16; Table 14 note differs). PHS variable O&M is neglected in the source.')
        st.subheader('Parameter comparison'); label=st.selectbox('Parameter',[f[2] for f in FIELDS]); field=next(f for f in FIELDS if f[2]==label); st.plotly_chart(px.bar(x=NAMES,y=[p[n][field[0]] for n in NAMES],labels={'x':'Technology','y':field[3]},title=label),use_container_width=True)
    with method:
        st.header('Methodology'); st.markdown(f'[Aduama et al. (2026)]({SOURCE}), pp. 14–17. Replacement term omitted as in the source for these three technologies.'); st.latex(MAIN)
        for eq in EQ: st.latex(eq)
        st.latex(r'LCOS_{EUR/MWh}=1000\,LCOS_{USD/kWh}/FX'); st.caption('Constant 2025 USD; real discount rate. Rates entered as fractions. Hydrogen uses compressed gas, not a cavern.')
        st.dataframe(pd.DataFrame([{'Symbol':s,'Parameter':l,'Unit':u,'Source':src} for _,s,l,u,_,src in FIELDS]),hide_index=True)
    with overview:
        st.header('Overview'); results={n:calculate(p[n],fx) for n in NAMES}
        for c,n in zip(st.columns(3),NAMES): c.metric(n,f'{sum(results[n][4].values()):.2f} €/MWh')
        chart,menu=st.columns([4,1]); selected=menu.multiselect('Cost components',['CAPEX','O&M','Charging electricity'],default=['CAPEX','O&M','Charging electricity'])
        frame=pd.DataFrame([{'Technology':n,'Component':k,'EUR/MWh':v} for n in NAMES for k,v in results[n][4].items() if k in selected]);
        if selected: chart.plotly_chart(px.bar(frame,x='Technology',y='EUR/MWh',color='Component',barmode='relative',text_auto='.2f'),use_container_width=True)
        st.subheader('Detailed calculation')
        for n in NAMES:
            E,rows,costs,pvE,parts=results[n]; a=p[n]
            with st.expander(n):
                st.write(f'Nominal capacity = {a["P"]:g} × {a["tau"]:g} = {E:g} MWh'); st.write(f'CAPEX = 1000 × ({a["cP"]:g} × {a["P"]:g} + {a["cE"]:g} × {E:g}) = {costs["CAPEX"]:,.2f} USD')
                t=st.selectbox('Operating year',range(1,int(a['T'])+1),key='year'+n); row=rows[t-1]
                st.write(f'Delivered energy = 1000 × {E:g} × {a["DoD"]:g} × {a["eta"]:g} × {a["N"]:g} × (1 − {a["d"]:g})^{t-1} = {row["Delivered_kWh"]:,.2f} kWh'); st.write(f'O&M = 1000 × {a["f"]:g} × {a["P"]:g} + {a["v"]:g} × {row["Delivered_kWh"]:,.2f}/1000 = {row["OM_USD"]:,.2f} USD'); st.write(f'Charging = {row["Delivered_kWh"]:,.2f} / {a["eta"]:g} × {a["price"]:g} = {row["Charging_USD"]:,.2f} USD'); st.write(f'Discount divisor = (1 + {a["r"]:g})^{t} = {row["Discount_divisor"]:.6f}')
                st.dataframe(pd.DataFrame(rows),hide_index=True); st.write(f'LCOS = {sum(costs.values()):,.2f} / {pvE:,.2f} × 1000 / {fx:g} = {sum(parts.values()):.2f} EUR/MWh')
                st.dataframe(pd.DataFrame([{'Component':k,'Discounted USD':costs[k],'EUR/MWh':v} for k,v in parts.items()]),hide_index=True)
if __name__=='__main__': main()
