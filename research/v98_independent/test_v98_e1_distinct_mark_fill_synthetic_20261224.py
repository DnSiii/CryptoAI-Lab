import random,unittest,copy
from .v98_e1_physical_ledger_synthetic_20261224 import A,SCOPED
from .v98_e1_distinct_mark_fill_synthetic_20261224 import execute,completed_volume_attestation
from .v98_e1_distinct_mark_fill_decimal_oracle_20261224 import check
class Tests(unittest.TestCase):
    def test_random_250_analytic_decimal(self):
        r=random.Random(20261224)
        for i in range(250):
            E=10000.;m={a:r.uniform(60,150) for a in A};x={a:m[a]*r.uniform(.99,1.01) for a in A};q={a:r.uniform(-.15,.15)*E/m[a] for a in A};t={a:r.uniform(-.2,.2) for a in A};c=.0007*(1,2,4,8,12)[i%5]
            out=execute(scope=SCOPED,pre_equity=E,prior_units=q,mark=m,execution=x,cost=c,desired_weights=t)
            check(out,pre=E,prior=q,mark=m,execution=x,cost=c,target=t)
    def test_queued_unit_reductions_and_adverse_fill(self):
        m={a:100. for a in A};x=dict(m);q={a:0. for a in A};q[A[0]]=20;x[A[0]]=99.;red={a:.5 for a in A}
        out=execute(scope=SCOPED,pre_equity=10000,prior_units=q,mark=m,execution=x,cost=.0084,queued_reductions=red)
        self.assertEqual(out["post_units"][A[0]],10.);self.assertAlmostEqual(out["mark_to_fill_pnl"],-10.)
        check(out,pre=10000,prior=q,mark=m,execution=x,cost=.0084,reductions=red)
        v={a:1000. for a in A};v[A[0]]=0.
        a=completed_volume_attestation(out,v,True);self.assertTrue(a["fails_fill_evidence"]);self.assertEqual(a["zero_volume_fill_assets"],[A[0]])
        with self.assertRaises(ValueError):completed_volume_attestation(out,v,False)
    def test_tampered_fee(self):
        m={a:100. for a in A};x={a:101. for a in A};q={a:0. for a in A};t={a:.1 for a in A}
        z=execute(scope=SCOPED,pre_equity=10000,prior_units=q,mark=m,execution=x,cost=.0084,desired_weights=t)
        z["fee"]+=.01
        with self.assertRaises(ValueError):check(z,pre=10000,prior=q,mark=m,execution=x,cost=.0084,target=t)
if __name__=="__main__":unittest.main()
