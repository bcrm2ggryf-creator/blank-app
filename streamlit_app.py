"""SERTS LCOS model — first transparent analytical version."""
import math
from decimal import Decimal

# 1. SOURCES AND BASELINE INPUTS
FRIEDEL = 'https://doi.org/10.1016/j.est.2026.120679'
JUELCH = 'https://doi.org/10.1016/j.apenergy.2016.08.165'
ADUAMA = 'https://doi.org/10.1016/j.est.2026.122230'
PYPSA = 'https://github.com/PyPSA/technology-data/blob/master/outputs/costs_2025.csv'
SMARD = 'https://www.bundesnetzagentur.de/1087156'
ECB = 'https://data.ecb.europa.eu/data/datasets/EXR/EXR.A.USD.EUR.SP00.A'
GRID = 'https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/EN/2026/20260527_agnes.html'
SCHMIDT = 'https://doi.org/10.1016/j.joule.2018.12.008'
PNNL = 'https://www.pnnl.gov/projects/esgc-cost-performance/lcos-estimates'
FX = 1.13  # default USD per EUR, ECB 2025 annual average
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
# Additional parameters. A zero cycle-life limit means disabled, not infinite physical life.
# Retention is compounded from Jülch's original daily/monthly rates.
BASE[NAMES[0]].update(cycle_life=7000, self_discharge=100*(1-.99**(1/720)),
                      degradation=100*(1-.8**(1/15)), ratio=1., charge_share=50.)
BASE[NAMES[1]].update(cycle_life=20000, self_discharge=100*(1-(1-.00013)**(1/24)),
                      degradation=0., ratio=1., charge_share=50.)
BASE[NAMES[2]].update(cycle_life=0, self_discharge=100*(1-(1-.00017)**(1/24)),
                      degradation=0., ratio=1., charge_share=100*1038257.3947/(1038257.3947+1034058.8665))
GENERAL = dict(hold=2., power=100., duration=8., cycles=250., years=30, wacc=8.,
               inflation=2., price=89.32, grid=0., grid_growth=2.)
# Source-currency values are retained separately; calculation inputs are always EUR.
USD_REFERENCE = {
    NAMES[0]: dict(power=245., energy=179., fixed=8., variable=.3),
    NAMES[1]: dict(power=1706., energy=169., fixed=15.9),
    NAMES[2]: {},
}
MONETARY_KEYS = {'power', 'energy', 'fixed', 'fixed_energy', 'variable'}
NATIVE_BASE = {name: {**BASE[name], **USD_REFERENCE[name]} for name in NAMES}

def to_eur(name, values, fx):
    """Convert only source-currency USD fields, once, without mutating inputs."""
    if not math.isfinite(fx) or fx <= 0:
        raise ValueError('Exchange rate must be finite and positive (USD/EUR).')
    return {key: value/fx if key in USD_REFERENCE[name] else value
            for key, value in values.items()}

def native_unit(name, key, unit):
    return unit.replace('€', 'USD') if key in USD_REFERENCE[name] else unit

def calculate(p, g):
    """EUR, MWh; t=0 commercial operation date; annual end-of-year accounting."""
    eta, dod = p['rte']/100, p['dod']/100
    r, pi, esc = (g[k]/100 for k in ('wacc','inflation','grid_growth'))
    P, d, N, T = g['power'], g['duration'], g['cycles'], g['years']
    k, a, h = p['ratio'], p['charge_share']/100, g['hold']
    delta, sigma = p['degradation']/100, p['self_discharge']/100
    retention = (1-sigma)**h
    scale = 1-a+a*k
    usable = P*d
    nominal = usable/dod
    initial = 1000*(P*p['power']*scale+nominal*p['energy'])
    fv = initial*(1+r)**(p['build']/12)
    max_cycles = 8760/(d/(eta*k)+h+d*retention)
    cycle_interval = math.floor(p['cycle_life']/N) if N>0 and p['cycle_life']>0 else p['life']
    L = min(p['life'], cycle_interval)
    common = dict(max_cycles=max_cycles, usable=usable, nominal=nominal, initial=initial,
                  compounded=fv, retention=retention, interval=L, charge_power=P*k, scale=scale)
    if N<=0 or N>max_cycles+1e-9 or L<1:
        reason = 'No energy output' if N<=0 else ('Infeasible annual cycle target' if N>max_cycles+1e-9 else 'Cycle limit requires within-year replacement (not supported)')
        return dict(**common,lcos=None,reason=reason)
    fixed = 1000*(P*p['fixed']*scale+nominal*p['fixed_energy'])
    pv = dict(Initial_CAPEX=fv, OPEX=0., Charging=0., Grid_fees=0., Replacement=0., Residual=0.)
    discounted_energy = 0.
    rows = []
    for t in range(1,T+1):
        age = (t-1)%L
        fade = (1-delta)**age
        ein = usable*N*fade/eta
        eout = usable*N*fade*retention
        disc = (1+r)**t
        O = (fixed+eout*p['variable'])*(1+pi)**t
        C = ein*g['price']
        G = ein*g['grid']*(1+esc)**t
        I = initial*p['replace']/100*(1+pi)**t if t<T and t%L==0 else 0.
        R = initial*p['residual']/100*(1+pi)**t if t==T else 0.
        for name,value in [('OPEX',O),('Charging',C),('Grid_fees',G),('Replacement',I),('Residual',-R)]:
            pv[name]+=value/disc
        discounted_energy += eout/disc
        rows.append(dict(Year=t, Age_at_start=age, Capacity_factor=fade, OPEX=O, Charging=C, Grid_fees=G, Replacement=I,
                         Residual=R, Discount_divisor=disc, PV_OPEX=O/disc, PV_Charging=C/disc, PV_Grid_fees=G/disc, PV_Replacement=I/disc, PV_Residual=R/disc, Net_discounted_cost=(O+C+G+I-R)/disc,
                         Charged_MWh=ein, Discharged_MWh=eout, Discounted_MWh=eout/disc))
    return dict(**common,lcos=sum(pv.values())/discounted_energy,
                annual_output=rows[0]['Discharged_MWh'],annual_input=rows[0]['Charged_MWh'],
                annual_opex=rows[0]['OPEX'],fixed_opex=fixed,
                discounted_energy=discounted_energy,pv=pv,rows=rows,
                utilization=100*rows[0]['Discharged_MWh']/P/8760)

# 3. PARAMETER DEFINITIONS — Chapter 2.3–2.5, in the same order as the paper.
# key, LaTeX symbol, name, unit, min, max, step, description, methodological source
F = f'[Friedel et al. (2026)]({FRIEDEL})'
J = f'[Jülch (2016)]({JUELCH})'
S = f'[Schmidt et al. (2019)]({SCHMIDT})'
A = f'[Aduama et al. (2026)]({ADUAMA})'
H = f'[PyPSA costs_2025.csv]({PYPSA})'
M = '[Migliari et al. (2025)](https://doi.org/10.3390/en18143602)'
TECH_FIELDS = [
 ('rte',r'\eta_{RT}','Round-trip efficiency','%',.01,100.,.1,'Combined charging and discharging efficiency, excluding separately modelled holding losses.', F+', p. 5, Eq. (2)'),
 ('life',r'L_{cal}','Calendar lifetime','Years',1,100,1,'Maximum calendar age before replacement.',J+', p. 1598, Table 3'),
 ('cycle_life',r'L_{cyc}','Cycle lifetime','Cycles',0,10000000,100,'Maximum full cycles at the specified DoD; 0 disables the constraint.',J+', p. 1598, Table 3; '+S+', p. 95'),
 ('dod','DoD','Depth of discharge','%',.01,100.,.1,'Usable fraction of nominal discharge-equivalent capacity.',J+', p. 1597, Eq. (3); '+F+', p. 7, Table 1'),
 ('self_discharge',r'\sigma','Self-discharge rate','%/h',0.,10.,.0001,'Hourly energy loss during holding, separate from conversion losses.',J+', pp. 1597–1598, Tables 1, 3, 5; '+S+', p. 97'),
 ('degradation',r'\delta','Degradation rate','%/year',0.,50.,.01,'Annual capacity reduction; applied from the start of each subsequent year.',S+', pp. 95–97; geometric annual adaptation'),
 ('build','CP','Construction period','Months',0,240,1,'Time required to construct the facility.',F+', p. 5, Eq. (3)'),
 ('ratio','k','Charge-to-discharge power ratio','–',.01,20.,.05,'Rated charging power divided by discharge power.',J+', p. 1599, Table 6'),
]
COST_FIELDS = [
 ('power','c_P','Power-specific CAPEX','€/kW',0.,100000.,1.,'Combined charging and discharging power cost per kW at a reference power ratio of 1.',J+', pp. 1598–1599, Table 6; '+S+', p. 96'),
 ('energy','c_E','Energy-specific CAPEX','€/kWh',0.,100000.,.1,'Investment cost per nominal discharge-equivalent kWh.',J+', pp. 1598–1599, Table 6; '+S+', p. 96'),
 ('fixed','f_P','Power-related fixed OPEX','€/kW/year',0.,10000.,.1,'Annual fixed OPEX per kW at a reference power ratio of 1.',J+', p. 1599, Table 7'),
 ('fixed_energy','f_E','Capacity-related fixed OPEX','€/kWh/year',0.,10000.,.01,'Annual fixed operating cost related to nominal capacity.',M+', p. 7, Table 1; adapted to nominal capacity'),
 ('variable','v','Variable OPEX','€/MWh',0.,10000.,.1,'Operating cost per MWh discharged.',J+', p. 1599, Table 7'),
 ('replace','q','Replacement cost share','%',0.,100.,1.,'Share of initial CAPEX paid at replacement.',J+', p. 1597, Eq. (2); share is own assumption'),
 ('residual','s','Residual value share','%',0.,100.,1.,'Terminal recovery value as a share of initial CAPEX.',J+', p. 1597, Eq. (2); share is own assumption'),
 ('charge_share','a','Charging equipment cost share','%',0.,100.,1.,'Share of reference power CAPEX and fixed OPEX allocated to charging; a common share is assumed.',J+', pp. 1598–1599, Table 6; allocation is own assumption'),
]
GEN_FIELDS = [
 ('power','P','Reference discharge power','MW',.01,100000.,1.,'Rated electrical discharge power.',F+', p. 6, Eq. (4)'),
 ('duration','d','Storage duration','h',.01,8760.,.5,'Initial discharge duration at rated power before holding losses.',F+', p. 6, Eq. (5)'),
 ('cycles','N','Annual full cycles','Cycles/year',0.,8760.,1.,'Annual full cycles of available capacity before holding losses.',F+', p. 6, Eq. (5); '+J+', p. 1597, Eq. (5)'),
 ('hold','h','Holding time','h',0.,8760.,.5,'Time between charging and discharging.',S+', p. 97; fixed holding time is own adaptation'),
 ('price','c_{el}','Charging electricity price','€/MWh',-500.,5000.,1.,'Fixed nominal purchase price per MWh of charging electricity.',F+', pp. 5, 7, Eq. (2), Table 3'),
 ('wacc','r','Discount rate (WACC)','%',0.,50.,.25,'Nominal rate for discounting future flows.',F+', pp. 5, 7, Eq. (2), Table 1'),
 ('inflation',r'\pi','Inflation rate','%/year',-10.,30.,.1,'Annual escalation of OPEX, replacement and terminal recovery.',F+', pp. 5, 7, Eq. (2), Table 1; extension to replacement/recovery is own assumption'),
 ('grid','g_0','Grid fees','€/MWh',0.,5000.,1.,'Effective volumetric network fee per MWh charged; scenario-specific.',F+', pp. 5, 7, Eq. (2), Table 3'),
 ('grid_growth','e_g','Grid fee escalation rate','%/year',-10.,30.,.1,'Annual nominal change in grid fees.',F+', pp. 5–7, Eq. (2), Table 1'),
 ('years','T','Analysis period','Years',1,100,1,'Common economic evaluation period.',F+', p. 6, Section 3.2'),
]
MAIN_EQ = r'\mathrm{LCOS}=\frac{FV(CAPEX)+\sum_{t=1}^{T}\frac{O_t+C_t+G_t+I_{rep,t}-R_t}{(1+r)^t}}{\sum_{t=1}^{T}\frac{E_{out,t}}{(1+r)^t}}'
# One row per calculated term of the main LCOS equation, as in Chapter 2.6.
# Supporting variables are defined only once. The last column lists direct inputs.
EQ_ROWS = [
 ('FV(CAPEX)','Future value of CAPEX','€', [r'E_u=P\cdot d',r'E_n=\frac{E_u}{DoD}',r'm=1-a+ak',r'CAPEX=1000(c_P Pm+c_E E_n)',r'FV(CAPEX)=CAPEX(1+r)^{CP/12}'],r'P,d,DoD,a,k,c_P,c_E,r,CP'),
 ('E_{out,t}','Annual discharged energy','MWh',[r'L=\min(L_{cal},\lfloor L_{cyc}/N\rfloor)',r'A_t=(t-1)\bmod L',r'F_t=(1-\delta)^{A_t}',r'S=(1-\sigma)^h',r'E_{out,t}=E_uNF_tS'],r'L_{cal},L_{cyc},N,\delta,\sigma,h'),
 ('O_t','Annual OPEX','€',[r'O_{fixed}=1000(f_P Pm+f_E E_n)',r'O_t=(O_{fixed}+vE_{out,t})(1+\pi)^t'],r'f_P,f_E,P,v,\pi'),
 ('C_t','Charging electricity costs','€',[r'E_{in,t}=\frac{E_uNF_t}{\eta_{RT}}',r'C_t=E_{in,t}c_{el}'],r'N,\eta_{RT},c_{el}'),
 ('G_t','Grid fee costs','€',[r'G_t=E_{in,t}g_0(1+e_g)^t'],r'g_0,e_g'),
 ('I_{rep,t}','Replacement investment','€',[r'I_{rep,t}=q\,CAPEX(1+\pi)^t',r'\text{if }t<T\text{ and }t\bmod L=0;\ 0\text{ otherwise}'],r'q,\pi,T'),
 ('R_t','Residual value','€',[r'R_t=s\,CAPEX(1+\pi)^T',r'\text{if }t=T;\ 0\text{ otherwise}'],r's,\pi,T'),
]

# 4. Source register: starting values and methodological origins are separate.
# The starting dataset is preserved from v2 so that previous results are reproducible.
def provenance(key, name=None):
    is_h = name == NAMES[2]
    if name is None:
        if key in ('wacc','inflation','grid_growth'):
            return 'Literature scenario', F+', p. 7, Table 1. '+('Grid fee escalation is an assumption in the paper. ' if key=='grid_growth' else '')+'Not a current market estimate.'
        if key=='price':
            return 'Official market statistic', f'[Bundesnetzagentur / SMARD, 2025 annual review]({SMARD}). 89.32 €/MWh day-ahead mean, not a storage-specific purchase price.'
        if key=='grid':
            return 'Own scenario assumption', f'Zero-fee scenario. {F}, p. 7, Table 3, uses 57 €/MWh for Germany based on older data. [Regulatory context]({GRID}); eligibility not assessed.'
        return 'Own scenario assumption','Analytical reference scenario; not measured German dispatch.'
    if key in ('rte','life','dod','power','energy','fixed','variable','fixed_energy') and not is_h:
        if key=='fixed_energy': return 'Model exclusion','No separate capacity-related fixed OPEX included; not a measured zero.'
        if name==NAMES[1] and key=='variable': return 'Literature simplification',A+', p. 17, Table 13: variable O&M neglected.'
        note=A+', pp. 16–17, Tables 12–13.'
        if key in ('power','energy','fixed','variable'):
            note+=f' USD input converted using the active USD/EUR rate (2025 default: 1.1300, [ECB]({ECB})). Energy cost basis mapped to nominal discharge-equivalent capacity, pending validation.'
        return 'Literature estimate / conversion',note
    if is_h and key in ('rte','life','power','energy','fixed','fixed_energy','charge_share'):
        note=H+', Hydrogen-charger / Hydrogen-discharger / Hydrogen-store rows; Viswanathan (2022), pp. 111, 113 (PDF pp. 133, 135).'
        extra={'rte':' 0.6963 × 0.4869 (conversion only; separate holding-loss treatment is a modelling assumption).','life':' All three rows specify 30 years; used as a single system-level lifetime; component replacements not separately modelled.', 'power':' (1,038,257.3947 + 1,034,058.8665) / 1000; assumed electrical nameplate basis, pending validation.', 'energy':' 6.01 / 0.4869; discharge-equivalent mapping.', 'fixed':' (1,038,257.3947 × 0.005473 + 1,034,058.8665 × 0.005307) / 1000; underlying FOM labelled guesstimates in dataset.', 'fixed_energy':' (6.01 / 0.4869) × 0.0043; underlying FOM derived estimate.', 'charge_share':' Charging CAPEX / total power CAPEX; same share assumed for fixed power OPEX.'}
        return 'Dataset estimate / model mapping',note+extra[key]
    if key=='cycle_life' and name==NAMES[0]: return 'Historical literature proxy',J+', p. 1598, Table 3: 7,000 cycles at 80% DoD; not updated to 2026.'
    if key=='self_discharge':
        original={NAMES[0]:'1% per 30-day month, Table 3',NAMES[1]:'0.013% per day, Table 1',NAMES[2]:'0.017% per day, Table 5'}[name]
        return 'Historical literature proxy',J+', pp. 1597–1598: '+original+'; converted geometrically to hourly rate. '+('Transferred from the PtG system to the cavern scenario; not cavern-specific measurement.' if is_h else '')
    if key=='degradation' and name==NAMES[0]: return 'Derived assumption',S+', p. 95, motivates capacity fade; own 80% retention after 15 years gives 100 × (1 − 0.8^(1/15)). Not a measured annual rate.'
    if key=='dod' and is_h: return 'Transferred assumption',A+', p. 17, Table 13: generic hydrogen DoD transferred to cavern scenario; not cavern-specific evidence.'
    notes={'build':'Illustrative construction period; not site-specific evidence.', 'cycle_life':'20,000 cycle scenario for hydro; 0 for hydrogen disables cycle-life constraint, not infinite physical life.', 'degradation':'Zero capacity fade is a model exclusion.', 'ratio':'Equal rated charging and discharge power (scenario).', 'replace':'100% of initial investment at replacement, full capacity restoration; not component-specific evidence.', 'residual':'Zero terminal value scenario, not a valuation.', 'charge_share':'50% of reference power CAPEX and fixed OPEX attributed to charging; common allocation assumed.', 'variable':'No separate variable OPEX included; unverified placeholder.'}
    return 'Own scenario assumption',notes.get(key,'Own scenario assumption; requires validation.')

# Original value/unit register: records the actual data behind the existing baseline.
# Direct USD and EUR fields keep the native input currency; transformations are documented.
ORIGINAL_OVERRIDES = {
    (NAMES[0], 'rte'): ('0.86', 'fraction'),
    (NAMES[1], 'rte'): ('0.80', 'fraction'),
    (NAMES[0], 'dod'): ('0.80', 'fraction'),
    (NAMES[1], 'dod'): ('0.90', 'fraction'),
    (NAMES[2], 'dod'): ('0.95 (generic hydrogen)', 'fraction'),
    (NAMES[0], 'self_discharge'): ('1', '%/month (30 days assumed)'),
    (NAMES[1], 'self_discharge'): ('0.013', '%/day'),
    (NAMES[2], 'self_discharge'): ('0.017', '%/day'),
    (NAMES[0], 'degradation'): ('80% after 15 years (own assumption)', 'retained fraction / years'),
    (NAMES[2], 'rte'): ('0.6963 × 0.4869', 'fractions'),
    (NAMES[2], 'power'): ('1,038,257.3947 + 1,034,058.8665', 'EUR/MW (electrical basis assumed)'),
    (NAMES[2], 'energy'): ('6,010', 'EUR/MWh H2; divide by efficiency and 1,000'),
    (NAMES[2], 'fixed'): ('1,038,257.3947 × 0.5473%; 1,034,058.8665 × 0.5307%', 'EUR/MW and %/year'),
    (NAMES[2], 'fixed_energy'): ('6,010 × 0.43% / 0.4869', 'EUR/MWh H2 and %/year'),
    (NAMES[2], 'charge_share'): ('1,038,257.3947 / 2,072,316.2612', 'ratio of EUR/MW costs'),
    (NAMES[1], 'variable'): ('Not reported; neglected', 'USD/MWh (table heading)'),
}

def original_reference(name, k, unit):
    status, note = provenance(k, name)
    if (name, k) in ORIGINAL_OVERRIDES:
        original, original_unit = ORIGINAL_OVERRIDES[name, k]
    elif status in ('Own scenario assumption', 'Model exclusion'):
        original, original_unit = 'No external numerical source', '—'
    else:
        original = num(GENERAL[k] if name is None else NATIVE_BASE[name][k])
        original_unit = unit if name is None else native_unit(name, k, unit)
    return original, original_unit, status, note

def source_register(fx=FX, native=None, general=None):
    native = NATIVE_BASE if native is None else native
    general = GENERAL if general is None else general
    records = []
    for scope, fields, names in [('Technical', TECH_FIELDS, NAMES), ('Economic', COST_FIELDS, NAMES), ('General', GEN_FIELDS, [None])]:
        for k, sym, label, unit, *_, method in fields:
            for name in names:
                original, original_unit, status, note = original_reference(name,k,unit)
                reference = GENERAL[k] if name is None else NATIVE_BASE[name][k]
                current = general[k] if name is None else native[name][k]
                converted = name is not None and k in USD_REFERENCE[name]
                records.append({'Group':scope, 'Technology':name or 'Common', 'Symbol':sym, 'Parameter':label,
                    'Source value':original,'Source unit':original_unit,'Data status':status,'Value source and transformation':note,
                    'Methodological source':method,'Reference editable value':reference,'Editable unit':unit if name is None else native_unit(name,k,unit),
                    'Current editable value':current,'FX applied':converted,'FX USD/EUR':fx if converted else '',
                    'Effective model value':current/fx if converted else current,'Model unit':unit,'Input changed':current!=reference})
    records.append({'Group':'Data preparation','Technology':'Common','Symbol':'FX','Parameter':'Exchange rate',
        'Source value':'1.1300','Source unit':'USD/EUR','Data status':'Official annual average',
        'Value source and transformation':f'ECB EXR.A.USD.EUR.SP00.A, 2025: {ECB}',
        'Methodological source':'Currency normalization, USD / FX = EUR','Reference editable value':FX,'Editable unit':'USD/EUR',
        'Current editable value':fx,'FX applied':False,'FX USD/EUR':fx,'Effective model value':fx,'Model unit':'USD/EUR','Input changed':fx!=FX})
    return records

# 5. Calculation audit helpers (display only; same calculation engine as above)
def num(x):
    """Use sufficient precision for substitutions; omit thousands separators in math."""
    return format(Decimal(f'{x:.12g}'), 'f')

def step(st, title, formula, substituted):
    st.markdown('**'+title+'**')
    st.latex(formula)
    st.latex(substituted)

def calculation_details(st, pd, name, p, g, result, fx=FX, native=None):
    n=num; z=result
    r,pi,eg = [g[x]/100 for x in ('wacc','inflation','grid_growth')]
    eta,dod,a,k,delta,sigma,q,s = [p[x]/100 if x!='ratio' else p[x] for x in ('rte','dod','charge_share','ratio','degradation','self_discharge','replace','residual')]
    P,d,N,T,h = [g[x] for x in ('power','duration','cycles','years','hold')]
    st.caption('All equations below use the active input values, not hard-coded baseline results. Display values are rounded; calculations retain full numerical precision.')
    st.markdown('#### Active input values')
    st.caption(f'Exchange rate: {fx:.4f} USD per EUR. EUR values below are calculated from the native inputs; no conversion is applied to EUR-based data.')
    if native is not None and USD_REFERENCE[name]:
        st.dataframe(pd.DataFrame([{'Parameter':k,'Native USD value':native[k],'FX (USD/EUR)':fx,'Converted EUR value':p[k]} for k in USD_REFERENCE[name]]),hide_index=True,width='stretch')
    records=[]
    for scope,fields,values,base in [('Technical',TECH_FIELDS,p,to_eur(name,NATIVE_BASE[name],fx)),('Economic',COST_FIELDS,p,to_eur(name,NATIVE_BASE[name],fx)),('General',GEN_FIELDS,g,GENERAL)]:
        for key,sym,label,unit,*_ in fields:
            records.append({'Group':scope,'Parameter':label,'Value':values[key],'Unit':unit,'Status':'Reference value' if values[key]==base[key] else 'User-defined'})
    st.dataframe(pd.DataFrame(records),hide_index=True,width='stretch')
    st.markdown('#### 1. System dimensions and feasibility')
    step(st,'Charging power',r'P_{in}=kP',rf'P_{{in}}={n(k)}\cdot {n(P)}={n(z["charge_power"])}\ \mathrm{{MW}}')
    step(st,'Usable and nominal capacity',r'E_u=P d,\qquad E_n=E_u/DoD',rf'E_u={n(P)}\cdot {n(d)}={n(z["usable"])},\quad E_n={n(z["usable"])}/{n(dod)}={n(z["nominal"])}\ \mathrm{{MWh}}')
    step(st,'Holding loss',r'S=(1-\sigma)^h',rf'S=(1-{n(sigma)})^{{{n(h)}}}={n(z["retention"])}')
    step(st,'Maximum annual cycles',r'N_{max}=\frac{8760}{d/(\eta_{RT}k)+h+dS}',rf'N_{{max}}=\frac{{8760}}{{{n(d)}/({n(eta)}\cdot {n(k)})+{n(h)}+{n(d)}\cdot {n(z["retention"])}}}={n(z["max_cycles"])}')
    if z['lcos'] is None:
        st.error(z['reason']+'. No LCOS is returned. Change the scenario to obtain a feasible positive annual energy output.')
        return
    if p['cycle_life']>0:
        step(st,'Replacement interval',r'L=\min(L_{cal},\lfloor L_{cyc}/N\rfloor)',rf'L=\min({p["life"]},\lfloor {p["cycle_life"]}/{n(N)}\rfloor)={z["interval"]}\ \mathrm{{years}}')
    else:
        step(st,'Replacement interval (cycle constraint disabled)',r'L=L_{cal}',rf'L={z["interval"]}\ \mathrm{{years}}')
    st.markdown('#### 2. Initial investment and fixed OPEX')
    step(st,'Power cost scaling',r'm=1-a+ak',rf'm=1-{n(a)}+{n(a)}\cdot {n(k)}={n(z["scale"])}')
    step(st,'Initial CAPEX',r'CAPEX=1000(c_P Pm+c_E E_n)',rf'CAPEX=1000({n(p["power"])}\cdot {n(P)}\cdot {n(z["scale"])}+{n(p["energy"])}\cdot {n(z["nominal"])})')
    st.latex(rf'CAPEX={n(z["initial"])}\ \mathrm{{EUR}}')
    step(st,'Construction financing',r'FV(CAPEX)=CAPEX(1+r)^{CP/12}',rf'FV(CAPEX)={n(z["initial"])}(1+{n(r)})^{{{p["build"]}/12}}={n(z["compounded"])}\ \mathrm{{EUR}}')
    step(st,'Annual fixed OPEX',r'O_{fixed}=1000(f_P Pm+f_E E_n)',rf'O_{{fixed}}=1000({n(p["fixed"])}\cdot {n(P)}\cdot {n(z["scale"])}+{n(p["fixed_energy"])}\cdot {n(z["nominal"])})={n(z["fixed_opex"])}\ \mathrm{{EUR}}')
    st.markdown('#### 3. Annual calculation — choose any operating year')
    t=st.selectbox('Operating year',range(1,T+1),key='audit_year_'+name)
    row=z['rows'][t-1]; age=row['Age_at_start']; fade=row['Capacity_factor']; ein=row['Charged_MWh']; eout=row['Discharged_MWh']; disc=row['Discount_divisor']
    step(st,'Technology age and capacity retention',r'A_t=(t-1)\bmod L,\qquad F_t=(1-\delta)^{A_t}',rf'A_{{{t}}}=({t}-1)\bmod {z["interval"]}={age},\quad F_{{{t}}}=(1-{n(delta)})^{{{age}}}={n(fade)}')
    step(st,'Charging energy',r'E_{in,t}=E_uNF_t/\eta_{RT}',rf'E_{{in,{t}}}={n(z["usable"])}\cdot {n(N)}\cdot {n(fade)}/{n(eta)}={n(ein)}\ \mathrm{{MWh}}')
    step(st,'Discharged energy',r'E_{out,t}=E_uNF_tS',rf'E_{{out,{t}}}={n(z["usable"])}\cdot {n(N)}\cdot {n(fade)}\cdot {n(z["retention"])}={n(eout)}\ \mathrm{{MWh}}')
    step(st,'Operating costs',r'O_t=(O_{fixed}+vE_{out,t})(1+\pi)^t',rf'O_{{{t}}}=({n(z["fixed_opex"])}+{n(p["variable"])}\cdot {n(eout)})(1+{n(pi)})^{{{t}}}')
    st.latex(rf'O_{{{t}}}={n(row["OPEX"])}\ \mathrm{{EUR}}')
    step(st,'Charging electricity costs',r'C_t=E_{in,t}c_{el}',rf'C_{{{t}}}={n(ein)}\cdot({n(g["price"])})={n(row["Charging"])}\ \mathrm{{EUR}}')
    step(st,'Grid fees',r'G_t=E_{in,t}g_0(1+e_g)^t',rf'G_{{{t}}}={n(ein)}\cdot {n(g["grid"])}(1+{n(eg)})^{{{t}}}={n(row["Grid_fees"])}\ \mathrm{{EUR}}')
    if t<T and t%z['interval']==0:
        step(st,'Replacement investment',r'I_{rep,t}=q\,CAPEX(1+\pi)^t',rf'I_{{rep,{t}}}={n(q)}\cdot {n(z["initial"])}(1+{n(pi)})^{{{t}}}={n(row["Replacement"])}\ \mathrm{{EUR}}')
    else: st.markdown(f'**Replacement investment:** $I_{{rep,{t}}}=0$ EUR (no scheduled replacement in this year).')
    if t==T:
        step(st,'Terminal residual value',r'R_T=s\,CAPEX(1+\pi)^T',rf'R_{{{t}}}={n(s)}\cdot {n(z["initial"])}(1+{n(pi)})^{{{T}}}={n(row["Residual"])}\ \mathrm{{EUR}}')
    else: st.markdown(f'**Residual value:** $R_{{{t}}}=0$ EUR (not the terminal year).')
    step(st,'Discount divisor',r'D_t=(1+r)^t',rf'D_{{{t}}}=(1+{n(r)})^{{{t}}}={n(disc)}')
    st.latex(r'PV_{cost,t}=\frac{O_t+C_t+G_t+I_{rep,t}-R_t}{D_t}')
    st.latex(rf'PV_{{cost,{t}}}=\frac{{{n(row["OPEX"])}+({n(row["Charging"])})+{n(row["Grid_fees"])}+{n(row["Replacement"])}-{n(row["Residual"])}}}{{{n(disc)}}}')
    st.latex(rf'PV_{{cost,{t}}}={n(row["Net_discounted_cost"])}\ \mathrm{{EUR}}')
    step(st,'Discounted electricity output',r'PV_{energy,t}=E_{out,t}/D_t',rf'PV_{{energy,{t}}}={n(eout)}/{n(disc)}={n(row["Discounted_MWh"])}\ \mathrm{{MWh}}')
    st.markdown('#### 4. Complete annual calculation and export')
    annual=pd.DataFrame(z['rows'])
    st.caption('Each row corresponds to one operating year. PV columns are discounted to commissioning (t = 0); residual is a positive recovery and is subtracted from costs.')
    st.dataframe(annual,width='stretch',hide_index=True)
    st.download_button('Download all annual calculations (CSV)',annual.to_csv(index=False),f'{name.replace(" ","_")}_annual_calculation.csv','text/csv',key='annual_'+name)
    st.markdown('#### 5. Lifetime sums and final LCOS')
    st.dataframe(pd.DataFrame([{'Cost component':x.replace('_',' '),'Discounted cost (EUR)':y,'Contribution (EUR/MWh)':y/z['discounted_energy']} for x,y in z['pv'].items()]),width='stretch',hide_index=True)
    st.latex(MAIN_EQ)
    pv=z['pv']; total=sum(pv.values()); energy=z['discounted_energy']
    st.latex(rf'LCOS=\frac{{{n(pv["Initial_CAPEX"])}+{n(pv["OPEX"])}+({n(pv["Charging"])})+{n(pv["Grid_fees"])}+{n(pv["Replacement"])}-{n(-pv["Residual"])}}}{{{n(energy)}}}')
    st.latex(rf'LCOS=\frac{{{n(total)}}}{{{n(energy)}}}={z["lcos"]:.2f}\ \mathrm{{EUR/MWh}}')
    st.metric('Calculated LCOS',f'{z["lcos"]:,.2f} €/MWh')

# 6. Streamlit interface

def main():
    import streamlit as st
    import pandas as pd
    import plotly.express as px
    st.set_page_config(page_title='SERTS Assignment | LCOS Model',layout='wide')
    st.title('SERTS Assignment')
    st.markdown('### A Techno-Economic Comparison for the Levelized Cost of Storage of Lithium-Ion Batteries, Pumped Hydro, and Hydrogen Storage for Grid Balancing')
    st.caption('Analytical model · Chapter 2 equations · Version 4.1 · source currency inputs')
    def key(name,k): return 'v4_'+name+'_'+k
    for name in NAMES:
        for k,v in NATIVE_BASE[name].items(): st.session_state.setdefault(key(name,k),v)
    for k,v in GENERAL.items(): st.session_state.setdefault(key('common',k),v)
    st.session_state.setdefault('v4_fx', FX)
    def reset():
        for name in NAMES:
            for k,v in NATIVE_BASE[name].items(): st.session_state[key(name,k)]=v
        for k,v in GENERAL.items(): st.session_state[key('common',k)]=v
        st.session_state['v4_fx']=FX
    # Tabs keep widgets mounted so edits persist and results use the same state.
    overview, method, inputs=st.tabs(['Overview','Methodology','Input Parameters'])
    colors=dict(zip(NAMES,['#29866c','#3977be','#bf8030']))
    def render_inputs(fields, names, show_currency=False):
        cols=st.columns([.65,2.1,1.05]+[1.4]*len(names))
        for c,lab in zip(cols,['Symbol','Parameter','Unit']+['Value' if name=='common' else name for name in names]): c.markdown('**'+lab+'**')
        for k,sym,label,unit,low,high,inc,desc,source in fields:
            cols=st.columns([.65,2.1,1.05]+[1.4]*len(names))
            cols[0].markdown('$'+sym+'$'); cols[1].write(label); cols[2].write('See cell' if show_currency and k in MONETARY_KEYS else unit)
            for c,name in zip(cols[3:],names):
                c.number_input(f'{name}: {label}',min_value=low,max_value=high,step=inc,key=key(name,k),label_visibility='collapsed',help=desc,format='%d' if isinstance(inc,int) else ('%.10f' if k=='self_discharge' else '%.6f' if k=='degradation' else '%.4f'))
                if show_currency and k in MONETARY_KEYS: c.caption(native_unit(name,k,unit))
    with inputs:
        st.header('Input Parameters')
        st.caption('Same 26 LCOS inputs as Chapter 2 plus one exchange-rate input for data preparation. Costs are entered in their indicated source currencies and converted to EUR before calculation. Rates are entered in percent.')
        st.button('Reset all inputs to reference values',on_click=reset)
        st.markdown(f'**Reference datasets:** {A}, pp. 16–17, Tables 12–13 (Li-ion and pumped hydro); {H} (hydrogen cavern system); [Bundesnetzagentur 2025 market data]({SMARD}).')
        st.warning('Preliminary literature-based reference scenario. Some values are historical proxies or own assumptions. Source details and conversions are listed below; these are not verified German project quotations.')
        st.subheader('1. Technical parameters')
        st.caption('Physical and operational characteristics of each storage technology.')
        render_inputs(TECH_FIELDS,NAMES)
        st.subheader('2. Economic parameters')
        st.caption('Technology-specific costs. USD cells remain in USD even when the exchange rate changes; other cells are in EUR.')
        fx=st.number_input('Exchange rate (FX) — USD per 1 EUR',min_value=0.01,max_value=100.0,step=.01,format='%.4f',key='v4_fx',help='2025 annual ECB reference average: 1.1300 USD/EUR. Changing this value affects USD-based cells only.')
        st.caption(f'[ECB annual reference rate, 2025]({ECB}) · USD / FX = EUR. Current: 1 USD = {1/fx:.6f} EUR. This is a scenario input, not a live quote.')
        render_inputs(COST_FIELDS,NAMES,show_currency=True)
        native={name:{k:st.session_state[key(name,k)] for k in NATIVE_BASE[name]} for name in NAMES}
        p={name:to_eur(name,native[name],fx) for name in NAMES}
        st.markdown('**Effective cost inputs used by the LCOS model (EUR)**')
        st.dataframe(pd.DataFrame([{'Parameter':f[2],'Unit':f[3],**{name:p[name][f[0]] for name in NAMES}} for f in COST_FIELDS if f[0] in MONETARY_KEYS]),hide_index=True,width='stretch')
        st.subheader('3. Visual comparison of technology parameters')
        fields={f[2]:f for f in TECH_FIELDS+COST_FIELDS}
        selected=st.multiselect('Select parameters to compare',list(fields),default=['Round-trip efficiency','Energy-specific CAPEX'])
        for label in selected:
            k,sym,_,unit,*_=fields[label]
            frame=pd.DataFrame({'Technology':NAMES,'Value':[p[name][k] for name in NAMES]})
            fig=px.bar(frame,x='Technology',y='Value',color='Technology',color_discrete_map=colors,text_auto='.4~g',title=label,labels={'Value':unit})
            fig.update_layout(showlegend=False); st.plotly_chart(fig,width='stretch',key='chart_'+k)
        st.subheader('4. General model assumptions')
        st.caption('Common financial and operational conditions.')
        render_inputs(GEN_FIELDS,['common'])
        g={k:st.session_state[key('common',k)] for k in GENERAL}
        with st.expander('Scientific sources and status of each reference input'):
            st.write('Methodological references justify the use of each parameter. Value references document its starting value; these are not necessarily the same source. Updated user inputs are not attributed to the literature.')
            for title,fs,ns in [('Technical parameters',TECH_FIELDS,NAMES),('Economic parameters',COST_FIELDS,NAMES),('General model assumptions',GEN_FIELDS,[None])]:
                st.markdown('#### '+title)
                for k,sym,label,unit,*_,source in fs:
                    st.markdown(f'**${sym}$ — {label} ({unit})**  \nMethod: {source}')
                    for name in ns:
                        base=GENERAL[k] if name is None else NATIVE_BASE[name][k]; current=g[k] if name is None else native[name][k]
                        original, original_unit, status, note=original_reference(name,k,unit)
                        st.markdown(f'**{name or "Common"} — original: {original} {original_unit}** ({status}): {note}')
                        effective=g[k] if name is None else p[name][k]
                        st.caption(f'Editable reference: {num(base)} {unit if name is None else native_unit(name,k,unit)}; effective model input: {num(effective)} {unit}'+(' · Native input modified.' if current!=base else '')+(' · FX modified.' if name is not None and k in USD_REFERENCE[name] and fx!=FX else ''))
        st.download_button('Download full parameter source register (CSV)',pd.DataFrame(source_register(fx,native,g)).to_csv(index=False),'parameter_source_register.csv','text/csv')
        st.download_button('Download technology inputs (CSV)',pd.DataFrame([{'Technology':name,**p[name]} for name in NAMES]).to_csv(index=False),'technology_inputs.csv','text/csv')
        st.download_button('Download source-currency inputs (CSV)',pd.DataFrame([{'Technology':name,'Parameter':f[2],'Native value':native[name][f[0]],'Native unit':native_unit(name,f[0],f[3]),'Effective value':p[name][f[0]],'Model unit':f[3],'FX USD/EUR':fx} for name in NAMES for f in TECH_FIELDS+COST_FIELDS]).to_csv(index=False),'source_currency_inputs.csv','text/csv')
        st.download_button('Download general assumptions (CSV)',pd.DataFrame([{**g,'FX_USD_per_EUR':fx}]).to_csv(index=False),'general_assumptions.csv','text/csv')
    with method:
        st.header('Methodology')
        st.write('LCOS is the ratio of discounted lifetime costs to discounted lifetime discharged electrical energy. The model combines Friedel et al. (2026) with replacement investments and residual values from Jülch (2016), and simplified ageing inspired by Schmidt et al. (2019).')
        st.latex(MAIN_EQ)
        st.markdown(f'**Main references:** {F}, pp. 5–6, Eqs. (2)–(6); {J}, pp. 1596–1597, Eqs. (1)–(7); {S}, pp. 95–97. This is an own methodological adaptation, not a verbatim reproduction.')
        st.subheader('Currency normalization (before LCOS calculation)')
        st.latex(r'c_{EUR}=c_{USD}/FX')
        st.caption(f'FX = USD per EUR. Default 1.1300 (2025 annual average, [ECB]({ECB})). Only USD-denominated inputs are converted. Currency conversion does not harmonize historical price years. The 26 LCOS parameters and all Chapter 2 equations remain unchanged.')
        st.subheader('Input definitions — Sections 2.3–2.5')
        for title,fields in [('Technical parameters',TECH_FIELDS),('Economic parameters',COST_FIELDS),('General model assumptions',GEN_FIELDS)]:
            with st.expander(title):
                rows=['| Symbol | Parameter | Unit | Description |','|---|---|---|---|']
                for k,sym,label,unit,*_,desc,source in fields: rows.append(f'| ${sym}$ | {label} | {unit} | {desc} |')
                st.markdown('\n'.join(rows))
        st.subheader('Calculated variables for the LCOS formula — Section 2.6')
        st.caption('Direct input parameters only; previously defined intermediate values are reused.')
        cols=st.columns([.9,1.5,.65,3.8,1.55])
        for c,l in zip(cols,['Symbol','Variable','Unit','Formula','Direct input parameters']): c.markdown('**'+l+'**')
        for sym,label,unit,equations,direct in EQ_ROWS:
            cols=st.columns([.9,1.5,.65,3.8,1.55]); cols[0].markdown('$'+sym+'$'); cols[1].write(label); cols[2].write(unit)
            for eq in equations: cols[3].latex(eq)
            if sym=='E_{out,t}': cols[3].caption('If cycle lifetime is disabled: L = calendar lifetime.')
            cols[4].markdown('$'+direct+'$'); st.divider()
        st.markdown('**Feasibility constraint**')
        st.latex(r'P_{in}=kP,\qquad N_{max}=\frac{8760}{d/(\eta_{RT}k)+h+dS},\qquad 0<N\leq N_{max}')
        st.write('The constraint is an own derivation for sequential charging, holding and discharging at beginning of life. No result is returned for zero or infeasible cycles or for a replacement interval below one year.')
        st.caption('t = 1, …, T; operation begins at t = 0. Annual flows are at year-end. Percentages enter as fractions. 1,000 converts MW/MWh to kW/kWh. Discount rate r is nominal. Charging price is constant nominal; OPEX, replacement and terminal recovery escalate with inflation; grid fees have their own escalation.')
        st.markdown(f'**Methodological basis:** {F}, pp. 5–7; {J}, pp. 1597–1599; {S}, pp. 95–97; {M}, p. 7, Table 1 (capacity-related OPEX). Cost allocation, replacement timing, recovery shares, holding losses and annual ageing are model-specific adaptations.')
        with st.expander('Scope and scientific limitations'):
            st.write('Electricity-to-electricity comparison at equal initial usable discharge-equivalent capacity and rated discharge power. The energy capacity cost basis is assumed consistent with nominal discharge-equivalent capacity; literature mappings require validation. All initial CAPEX is assumed paid at construction start. The model restores full capacity at replacement, uses a single system-level lifetime, omits independent cycle-induced degradation and uses an assumed terminal recovery share. All three technologies must meet the specified common cycle target; later capacity fade reduces annual energy delivered. A lower LCOS does not automatically imply a higher grid-balancing contribution. This version does not simulate hourly German grid dispatch, frequency control or reserve markets. No live market-data download is required.')
    with overview:
        st.header('Overview')
        st.caption(f'Common scenario: {g["power"]:g} MW · {g["duration"]:g} h · {g["cycles"]:g} cycles/year · {g["years"]} years · WACC {g["wacc"]:g}% · FX {fx:.4f} USD/EUR')
        results={name:calculate(p[name],g) for name in NAMES}
        for c,name in zip(st.columns(3),NAMES):
            z=results[name]; c.metric(name,'N/A' if z['lcos'] is None else f'{z["lcos"]:,.2f} €/MWh')
            if z['lcos'] is None: c.caption(z['reason'])
        valid=[{'Technology':name,'LCOS (€/MWh)':z['lcos']} for name,z in results.items() if z['lcos'] is not None]
        if valid:
            fig=px.bar(pd.DataFrame(valid),x='Technology',y='LCOS (€/MWh)',color='Technology',color_discrete_map=colors,text_auto='.2f')
            fig.update_layout(showlegend=False); st.plotly_chart(fig,width='stretch')

        st.subheader('LCOS breakdown')
        st.write('The stacked bars show how the LCOS is composed. Use the menu on the right to filter individual cost components.')
        component_labels = {
            'Initial_CAPEX': 'Initial CAPEX',
            'OPEX': 'OPEX',
            'Charging': 'Charging electricity',
            'Grid_fees': 'Grid fees',
            'Replacement': 'Replacement',
            'Residual': 'Residual value'
        }
        breakdown_rows = []
        for name, z in results.items():
            if z['lcos'] is None:
                continue
            for comp_key, comp_label in component_labels.items():
                contribution = z['pv'][comp_key] / z['discounted_energy']
                breakdown_rows.append({
                    'Technology': name,
                    'Component': comp_label,
                    'LCOS contribution (€/MWh)': contribution
                })
        if breakdown_rows:
            breakdown_df = pd.DataFrame(breakdown_rows)
            all_components = list(component_labels.values())
            chart_col, menu_col = st.columns([4.5, 1.5])
            with menu_col:
                selected_components = st.multiselect(
                    'Filter components',
                    all_components,
                    default=all_components,
                    key='overview_component_filter'
                )
            filtered_breakdown = breakdown_df[breakdown_df['Component'].isin(selected_components)]
            with chart_col:
                if filtered_breakdown.empty:
                    st.info('Please select at least one component.')
                else:
                    fig = px.bar(
                        filtered_breakdown,
                        x='Technology',
                        y='LCOS contribution (€/MWh)',
                        color='Component',
                        text_auto='.2f',
                        barmode='stack'
                    )
                    fig.update_layout(legend_title_text='Cost component')
                    st.plotly_chart(fig, width='stretch')
            st.dataframe(
                filtered_breakdown.pivot(index='Technology', columns='Component', values='LCOS contribution (€/MWh)').reset_index(),
                hide_index=True,
                width='stretch'
            )

        if len(valid)!=len(NAMES): st.info('Only feasible scenarios are plotted. A complete comparison requires all three technologies to be feasible.')
        st.subheader('Detailed calculation')
        st.write('Expand a technology to inspect every calculation, including numeric substitutions, year-by-year costs and energy flows, lifetime discounting and the final LCOS.')
        for name,z in results.items():
            with st.expander(f'{name} — full calculation'+(' (infeasible)' if z['lcos'] is None else f' · {z["lcos"]:,.2f} €/MWh')):
                calculation_details(st,pd,name,p[name],g,z,fx,native[name])
        summary=pd.DataFrame([{'Technology':name,'LCOS (EUR/MWh)':z['lcos'],'Usable capacity (MWh)':z['usable'],'Nominal equivalent (MWh)':z['nominal'],'Charging power (MW)':z['charge_power'],'Maximum annual cycles':z['max_cycles'],'Year 1 output (MWh)':z.get('annual_output'),'FX USD/EUR':fx,'Status':z.get('reason','Feasible')} for name,z in results.items()])
        st.download_button('Download LCOS results (CSV)',summary.to_csv(index=False),'lcos_results.csv','text/csv')

if __name__=='__main__':
    main()
