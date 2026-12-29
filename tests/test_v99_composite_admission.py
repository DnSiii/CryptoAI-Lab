"""Strict admission regression tests. Every value and symbol is fictional."""
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from cryptoai_v13.v99_composite_admission import CompositeAdmissionError
from cryptoai_v13.v99_frozen import combine_dynamic_results as historical
from cryptoai_v13.v99_paper_execution import combine_dynamic_results as paper

class TestV99CompositeAdmission(unittest.TestCase):
    def setUp(self):
        self.idx=pd.date_range('2099-01-01',periods=5,freq='h',tz='UTC')
    def result(self,eq,idx=None):
        idx=self.idx if idx is None else idx
        return SimpleNamespace(equity=pd.Series(eq,index=idx,dtype=float),positions=pd.DataFrame({'SYNTH':.2},index=idx))
    def normal(self):
        return self.result([1,1.02,1.04,1.06,1.08]),self.result([1,1.01,1.02,1.03,1.04]),pd.Series(.1,index=self.idx)
    def check_deny(self,p,s,t,h=1,c=.001):
        for fn in (historical,paper):
            with self.subTest(fn=fn.__module__):
                with self.assertRaises(CompositeAdmissionError):
                    fn(p,s,t,h,c)
    def test_normal_golden(self):
        p,s,t=self.normal()
        for fn in (historical,paper):
            e,w,pos,c=fn(p,s,t,1,.001)
            self.assertAlmostEqual(e.iloc[-1],1.0767840425071742,places=15)
            self.assertAlmostEqual(c,.00020928843155341203,places=15)
            self.assertAlmostEqual(w.iloc[-1],.1,places=15)
            self.assertTrue(np.isfinite(pos.to_numpy()).all())
            self.assertEqual(len(e),5)
    def test_ruin_and_bad_equity_refused(self):
        for vals in ([1,0,0,0,0],[1,1,-1,1,1],[1,1,np.inf,1,1],[1,1,np.nan,1,1],[1e-300,1e300,1,1,1]):
            p,s,t=self.normal()
            with self.subTest(vals=vals):self.check_deny(p,self.result(vals),t)
    def test_gaps_and_timestamp_schema(self):
        p,s,t=self.normal()
        for idx in (self.idx.delete(2),self.idx[::-1],self.idx.tz_localize(None),self.idx.insert(2,self.idx[1]),self.idx[:0]):
            with self.subTest(idx=idx):self.check_deny(self.result([1]*len(idx),idx),s,t)
        missing=self.idx.delete(2)
        self.check_deny(self.result([1]*4,missing),self.result([1]*4,missing),pd.Series(.1,index=missing))
    def test_target_bounds_and_no_silent_dropping(self):
        p,s,t=self.normal()
        for value in (np.nan,np.inf,1.5,-.1):
            with self.subTest(value=value):self.check_deny(p,s,pd.Series(value,index=self.idx))
        self.check_deny(p,s,t.iloc[1:])
    def test_cost_and_rebalance_parameters(self):
        p,s,t=self.normal()
        for c in (-.1,np.inf,np.nan,.5):
            with self.subTest(c=c):self.check_deny(p,s,t,c=c)
        for h in (0,1.5,True):
            with self.subTest(h=h):self.check_deny(p,s,t,h=h)
    def test_missing_and_nonfinite_positions(self):
        p,s,t=self.normal()
        self.check_deny(SimpleNamespace(equity=p.equity,positions=p.positions.iloc[1:]),s,t)
        for val in (np.nan,np.inf):
            p,s,t=self.normal()
            p.positions.iloc[2,0]=val
            self.check_deny(p,s,t)
    def test_valid_two_paths_match(self):
        rng=np.random.default_rng(59171)
        for i in range(20):
            p,s,t=self.normal()
            p.equity.iloc[:]=np.r_[1,np.cumprod(1+rng.uniform(-.02,.02,4))]
            s.equity.iloc[:]=np.r_[1,np.cumprod(1+rng.uniform(-.02,.02,4))]
            t.iloc[:]=rng.uniform(0,.1,5)
            a=historical(p,s,t,1,.001);b=paper(p,s,t,1,.001)
            pd.testing.assert_series_equal(a[0],b[0],check_exact=True)
            pd.testing.assert_series_equal(a[1],b[1],check_exact=True)
            pd.testing.assert_frame_equal(a[2],b[2],check_exact=True)
            self.assertEqual(a[3],b[3])
            self.assertTrue((a[0]>0).all() and a[1].between(0,1).all() and a[3]>=0)
if __name__=='__main__':unittest.main()
