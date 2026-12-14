"""Pure, deterministic discounted cash flow and dispatch calculations."""
from itertools import combinations
import math
import numpy as np
import pandas as pd

BASELINE = {
    'Lithium-ion': dict(capex_power=245., capex_energy=179., opex_fixed=8., opex_variable=.3, efficiency=86., dod=80., lifetime=15.),
    'Pumped Hydro': dict(capex_power=1706., capex_energy=169., opex_fixed=15.9, opex_variable=0., efficiency=80., dod=90., lifetime=40.),
    'Hydrogen': dict(capex_power=1883., capex_energy=294., opex_fixed=20., opex_variable=2., efficiency=35., dod=95., lifetime=20.),
}
PARAMETERS = {
    'capex_power':'Power CAPEX ($/kW)', 'capex_energy':'Energy CAPEX ($/kWh)',
    'opex_fixed':'Fixed OPEX ($/kW/year)', 'opex_variable':'Variable OPEX ($/MWh)',
    'efficiency':'Round-trip efficiency (%)', 'dod':'Depth of discharge (%)',
    'lifetime':'Calendar lifetime (years)',
}
GENERAL = dict(power=100., duration=8., cycles=250., discount=5., price=50., years=40., charge_ratio=1., currency='USD', eur_per_usd=.90)
COLORS = {'Lithium-ion':'#2A9D75','Pumped Hydro':'#3977BE','Hydrogen':'#D88A32'}
SOURCE = 'https://doi.org/10.1016/j.est.2026.122230'
COMPONENTS = ['Initial CAPEX','Replacement','Residual value','Fixed OPEX','Variable OPEX','Charging energy']


def evaluate(p, g, duration=None, cycles=None, annual=None):
    """Storage capacity is nominal discharge-equivalent MWh; usable = nominal * DoD.
    annual=(discharged MWh, charged MWh) optionally overrides analytical dispatch.
    All literature money remains USD internally; user price is in selected output currency.
    """
    d = float(g['duration'] if duration is None else duration)
    target = float(g['cycles'] if cycles is None else cycles)
    power, ratio = float(g['power']), float(g['charge_ratio'])
    eta, dod = p['efficiency']/100., p['dod']/100.
    life, years = int(round(p['lifetime'])), int(round(g['years']))
    r = g['discount']/100.
    fx = g['eur_per_usd'] if g['currency']=='EUR' else 1.
    if min(d,power,ratio,eta,dod,life,years,fx)<=0 or r<0 or eta>1 or dod>1 or target<0:
        raise ValueError('Invalid physical or economic parameters.')
    usable = power*d
    nominal = usable/dod
    max_cycles = 8760./(d*(1.+1./(eta*ratio)))
    actual = min(target,max_cycles)
    discharged = usable*actual
    charged = discharged/eta
    if annual is not None:
        discharged, charged = map(float,annual)
        if min(discharged,charged)<0: raise ValueError('Annual energy cannot be negative.')
        actual = discharged/usable
    capex = (p['capex_power']*power*1000 + p['capex_energy']*nominal*1000)*fx
    # Power CAPEX is a composite cost for the reference equal-power system.
    # Charge ratio changes the dispatch limit only; no separate charger CAPEX data.
    fixed = p['opex_fixed']*power*1000*fx
    variable = p['opex_variable']*discharged*fx
    charge_cost = g['price']*charged
    years_index = np.arange(1,years+1)
    factors = (1.+r)**(-years_index)
    af = float(factors.sum())
    replacement_years = list(range(life,years,life))
    replacement = sum(capex/(1+r)**t for t in replacement_years)
    last_install = replacement_years[-1] if replacement_years else 0
    salvage = capex*max(0.,1.-(years-last_install)/life)/(1+r)**years
    pv_energy = discharged*af
    parts = dict(zip(COMPONENTS,[capex,replacement,-salvage,fixed*af,variable*af,charge_cost*af]))
    total = sum(parts.values())
    lcos = total/pv_energy if pv_energy>0 else math.nan
    ledger = None
    return dict(lcos=lcos, capex=capex, nominal=nominal, usable=usable, cycles=actual,
                max_cycles=max_cycles, capped=annual is None and target>max_cycles+1e-8,
                utilization=discharged/(power*8760)*100, discharge=discharged, charge=charged,
                pv_cost=total, pv_energy=pv_energy, parts=parts,
                unit_parts={k:v/pv_energy if pv_energy>0 else math.nan for k,v in parts.items()})


def compare(techs,g,**kwargs):
    return {name:evaluate(p,g,**kwargs) for name,p in techs.items()}


def summary(results):
    return pd.DataFrame([{'Technology':name,'LCOS':v['lcos'],'CAPEX':v['capex'],
        'Usable capacity (MWh)':v['usable'],'Nominal capacity (MWh)':v['nominal'],
        'Annual discharged energy (MWh)':v['discharge'],'Annual charged energy (MWh)':v['charge'],
        'Equivalent full cycles/year':v['cycles'],'Discharge utilization (%)':v['utilization'],
        'PV lifetime costs':v['pv_cost'],'PV lifetime discharge (MWh)':v['pv_energy'],
        'Analytical cycle limit applied':v['capped']} for name,v in results.items()])


def sweep(techs,g,x,dimension):
    rows=[]
    for value in x:
        for name,result in compare(techs,g,**{dimension:float(value)}).items():
            rows.append({'x':float(value),'Technology':name,'LCOS':result['lcos'],
                         'Actual cycles/year':result['cycles'],'Cycle limit applied':result['capped']})
    return pd.DataFrame(rows)


def crossings(techs,g,x):
    """Pairwise crossings on sampled duration range, refined by bisection."""
    rows=[]
    for a,b in combinations(techs,2):
        def delta(d): return evaluate(techs[a],g,duration=d)['lcos']-evaluate(techs[b],g,duration=d)['lcos']
        previous=None
        for lo,hi in zip(x[:-1],x[1:]):
            flo,fhi=delta(lo),delta(hi)
            if not (math.isfinite(flo) and math.isfinite(fhi)): continue
            if abs(flo)<1e-9: root=float(lo)
            elif flo*fhi>0: continue
            else:
                left,right=float(lo),float(hi)
                for _ in range(35):
                    mid=(left+right)/2; fm=delta(mid)
                    if flo*fm<=0: right=mid
                    else: left=mid; flo=fm
                root=(left+right)/2
            if previous is not None and abs(root-previous)<1e-5: continue
            previous=root
            costs={n:evaluate(p,g,duration=root)['lcos'] for n,p in techs.items()}
            rows.append({'Technology A':a,'Technology B':b,'Duration (h)':root,
                         'LCOS':costs[a],'Joint lowest LCOS':costs[a]<=min(costs.values())+1e-6})
    return pd.DataFrame(rows)


def dispatch(residual_mw,p,g,initial=0.):
    """Hourly greedy dispatch; residual >0 is deficit; SOC in deliverable MWh."""
    residual=np.asarray(residual_mw,dtype=float)
    if not np.isfinite(residual).all(): raise ValueError('Missing or non-finite residual load.')
    eta=p['efficiency']/100.; power=g['power']; cap=power*g['duration']; charge_limit=power*g['charge_ratio']
    def run(start,keep=False):
        soc=start; out=[]
        for v in residual:
            if v<0:
                charge=min(-v,charge_limit,max(0.,cap-soc)/eta); discharge=0.
            else:
                charge=0.; discharge=min(v,power,max(0.,soc))
            soc=min(cap,max(0.,soc+charge*eta-discharge))
            if keep: out.append((charge,discharge,soc,max(0.,v-discharge),max(0.,-v-charge)))
        return soc,out
    # For repeated annual dispatch, solve end SOC == start SOC by bisection.
    lo,hi=0.,cap
    if abs(run(lo)[0]-lo)<1e-8: start=lo
    else:
        for _ in range(45):
            mid=(lo+hi)/2
            if run(mid)[0]>mid: lo=mid
            else: hi=mid
        start=(lo+hi)/2
    end,records=run(start,True)
    frame=pd.DataFrame(records,columns=['Charge (MWh)','Discharge (MWh)','SOC (MWh)','Remaining deficit (MWh)','Unused surplus (MWh)'])
    return frame, start, end
