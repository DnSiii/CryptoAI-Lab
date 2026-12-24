"""Synthetic-only RD2 funding lookback, timing, stress and oracle tamper tests."""
import copy
import unittest
from .v98_e1_rd2_train_20261224 import ASSETS,signal,trim,queue,is_strategic,START
from .v98_e1_rd2_strategy_oracle_20261224 import check_strategy

class Tests(unittest.TestCase):
    def setUp(self):
        self.i=800
        self.bars={a:[(100.,101.,99.,100.,1000.) for _ in range(830)] for a in ASSETS}
        levels=dict(zip(ASSETS,(.0004,-.0004,.0001,-.0001)))
        self.rates={a:{t:levels[a] for t in range(0,830,8)} for a in ASSETS}
    def actual(self):return signal(self.bars,self.rates,self.i,10000.,10000.)
    def test_six_causal_funding_events_and_pair(self):
        d=self.actual()
        self.assertEqual(d["event_hours"]["BTCUSDT"],[752,760,768,776,784,792])
        self.assertAlmostEqual(d["scores"]["opportunity"]["BTCUSDT"],-.0024)
        self.assertAlmostEqual(d["scores"]["opportunity"]["ETHUSDT"],.0024)
        self.assertEqual(d["scores"]["relative"],dict(zip(ASSETS,(-1,1,0.,0.))))
        self.assertTrue(check_strategy(self.bars,self.rates,self.i,10000.,10000.,d,d["target"]))
        # Same-open and later rates, bars and out-of-window history may not affect a target.
        changed=copy.deepcopy(self.rates);newbars=copy.deepcopy(self.bars)
        for a in ASSETS:
            changed[a][self.i]=.99;changed[a][self.i+8]=-.99;changed[a][self.i-169]=.99
            newbars[a][self.i:]=[(1000.,1001.,999.,1000.,1e9)]*30
        self.assertEqual(d,signal(newbars,changed,self.i,10000.,10000.))
    def test_missing_and_mixed_funding(self):
        self.rates["BTCUSDT"]={self.i-8:.0004}
        d=self.actual();self.assertEqual(d["scores"]["opportunity"]["BTCUSDT"],0.)
        self.assertEqual(d["scores"]["relative"],{a:0. for a in ASSETS})
        self.rates["ETHUSDT"][self.i-8]=.0004
        self.assertEqual(self.actual()["scores"]["opportunity"]["ETHUSDT"],0.)
    def test_stress_uses_disjoint_windows_and_three_negative_assets(self):
        for j,a in enumerate(ASSETS):
            if j<3:
                for t in range(self.i-25,self.i):
                    p=100*.97**(t-(self.i-25))
                    self.bars[a][t]=(p,p*1.01,p*.99,p,1000.)
        d=self.actual()
        self.assertGreater(d["rms24"],1.5*d["rms96"])
        self.assertTrue(all(d["scores"]["stress"][a]<0 for a in ASSETS[:3]))
        self.assertEqual(d["scores"]["stress"][ASSETS[3]],0.)
        self.assertTrue(check_strategy(self.bars,self.rates,self.i,10000.,10000.,d,d["target"]))
    def test_frozen_clock_and_signed_guard(self):
        self.assertTrue(is_strategic(START));self.assertFalse(is_strategic(START+24))
        self.assertTrue(is_strategic(START+48))
        w=dict(zip(ASSETS,[.45,-.4,.2,-.1]));t=trim(w);q=queue(w)
        for a in ASSETS:self.assertAlmostEqual(w[a]*(1-q[a]),t[a])
        self.assertLessEqual(sum(abs(v) for v in t.values()),.85+1e-12)
        self.assertEqual(signal(self.bars,self.rates,self.i,6900.,10000.)["target"],{a:0. for a in ASSETS})
    def test_oracle_rejects_score_funding_clock_and_order_tamper(self):
        d=self.actual();bad=copy.deepcopy(d);bad["scores"]["opportunity"]["ETHUSDT"]+=.001
        with self.assertRaisesRegex(ValueError,"RD2_ORACLE_opportunity"):check_strategy(self.bars,self.rates,self.i,10000.,10000.,bad,bad["target"])
        bad=copy.deepcopy(d);bad["event_hours"]["BTCUSDT"][-1]=self.i
        with self.assertRaisesRegex(ValueError,"RD2_ORACLE_EVENT"):check_strategy(self.bars,self.rates,self.i,10000.,10000.,bad,bad["target"])
        bad=copy.deepcopy(d["target"]);bad["ETHUSDT"]+=.01
        with self.assertRaisesRegex(ValueError,"RD2_ORACLE_FILL"):check_strategy(self.bars,self.rates,self.i,10000.,10000.,d,bad)
if __name__=="__main__":unittest.main()
