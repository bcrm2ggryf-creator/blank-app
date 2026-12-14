import unittest
from copy import deepcopy
from unittest.mock import patch
import math
import numpy as np
import pandas as pd
from lcos_model import BASELINE, GENERAL, evaluate, compare, dispatch, crossings, sweep
from grid_data import demo, parse_csv, validate_hourly, fetch_year

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.g=deepcopy(GENERAL); self.p=deepcopy(BASELINE['Lithium-ion'])
    def test_baseline(self):
        for r in compare(BASELINE,self.g).values():
            self.assertTrue(math.isfinite(r['lcos']))
            self.assertAlmostEqual(r['lcos'],sum(r['unit_parts'].values()))
            self.assertAlmostEqual(r['capex'],r['parts']['Initial CAPEX'])
            self.assertGreater(r['nominal'],r['usable'])
    def test_simple_dcf(self):
        self.g.update(power=1.,duration=1.,cycles=100.,discount=0.,price=20.,years=2.)
        self.p.update(capex_power=100.,capex_energy=0.,opex_fixed=0.,opex_variable=0.,efficiency=100.,dod=100.,lifetime=2.)
        r=evaluate(self.p,self.g)
        self.assertAlmostEqual(r['lcos'],520.)
        self.assertEqual(r['parts']['Replacement'],0.)
    def test_replacement_and_salvage(self):
        self.g.update(years=40.,discount=0.)
        r=evaluate(self.p,self.g)
        self.assertAlmostEqual(r['parts']['Replacement'],2*r['capex'])
        self.assertAlmostEqual(r['parts']['Residual value'],-r['capex']/3)
    def test_cycle_limit(self):
        r=evaluate(self.p,self.g,duration=168.,cycles=250.)
        self.assertTrue(r['capped'])
        self.assertAlmostEqual(r['cycles']*168*(1+1/.86),8760.)
    def test_zero_throughput(self): self.assertTrue(math.isnan(evaluate(self.p,self.g,cycles=0.)['lcos']))
    def test_currency(self):
        usd=evaluate(self.p,self.g)['lcos']; self.g.update(currency='EUR',eur_per_usd=.9,price=45.)
        self.assertAlmostEqual(evaluate(self.p,self.g)['lcos'],usd*.9)
    def test_dispatch_balance(self):
        flow,start,end=dispatch(np.tile([-120.,-20.,80.,90.],50),self.p,self.g)
        self.assertAlmostEqual(start,end,places=6)
        self.assertAlmostEqual(flow['Charge (MWh)'].sum()*.86,flow['Discharge (MWh)'].sum(),places=6)
        self.assertGreaterEqual(flow['SOC (MWh)'].min(),0)
        self.assertLessEqual(flow['SOC (MWh)'].max(),800)
        self.assertLessEqual(flow['Charge (MWh)'].max(),100)
        self.assertLessEqual(flow['Discharge (MWh)'].max(),100)
    def test_dispatch_no_surplus(self):
        flow,start,end=dispatch(np.full(24,100.),self.p,self.g)
        self.assertEqual(flow['Discharge (MWh)'].sum(),0)
    def test_sweep(self):
        x=np.geomspace(1,168,60); df=sweep(BASELINE,self.g,x,'duration')
        self.assertEqual(len(df),180)
        roots=crossings(BASELINE,self.g,x)
        for _,row in roots.iterrows():
            self.assertAlmostEqual(evaluate(BASELINE[row['Technology A']],self.g,duration=row['Duration (h)'])['lcos'],evaluate(BASELINE[row['Technology B']],self.g,duration=row['Duration (h)'])['lcos'],places=6)
    def test_csv(self):
        df=demo(); parsed=parse_csv(df.to_csv(index=False).encode()); self.assertEqual(len(parsed),8760)
        self.assertEqual(len(demo(2024)),8784)
        with self.assertRaises(ValueError): validate_hourly(df.iloc[:-1])
    def test_api_v2_mock(self):
        start=pd.Timestamp('2025-01-01',tz='Europe/Berlin'); end=pd.Timestamp('2026-01-01',tz='Europe/Berlin')
        ts=pd.date_range(start,end,freq='15min',inclusive='left')
        labels=['Load','Solar','Wind onshore','Wind offshore','Biomass','Hydro Run-of-River']; ids=['load','solar','wind_onshore','wind_offshore','biomass','hydro_run_of_river']
        j={'unit':'MW','interval_minutes':15,'series':[{'name':n,'id':i} for n,i in zip(labels,ids)],'data':[{'timestamp':t.isoformat(),'values':dict(zip(ids,[100,1,2,3,4,5]))} for t in ts]}
        with patch('grid_data.requests.get') as get:
            get.return_value.json.return_value=j
            df,source=fetch_year(2025)
        self.assertEqual(len(df),8760); self.assertEqual(df.renewables_mw.iloc[0],15); self.assertIn('v2/public_power',source)

if __name__=='__main__': unittest.main()
