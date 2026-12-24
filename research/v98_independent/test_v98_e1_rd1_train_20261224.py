"""Synthetic logic tests only; no market source or future data."""
import copy
import unittest
from .v98_e1_rd1_train_20261224 import ASSETS,sleeve_targets,regime_at,trim,queue
class RD1Tests(unittest.TestCase):
    def test_future_perturbation_cannot_change_open_target(self):
        bars={a:[(100+i*.1*(j+1),101+i*.1*(j+1),99+i*.1*(j+1),100+i*.1*(j+1),500.) for i in range(220)]
              for j,a in enumerate(ASSETS)}
        before=sleeve_targets(bars,200,10000.,10000.); rg=regime_at(bars,200)
        changed=copy.deepcopy(bars)
        for a in ASSETS:
            changed[a][200:]=[(10000.,10001.,9999.,10000.,1e9)]*20
        self.assertEqual(before,sleeve_targets(changed,200,10000.,10000.))
        self.assertEqual(rg,regime_at(changed,200))
        self.assertLessEqual(sum(abs(v) for v in before.values()),.85+1e-12)
        self.assertLessEqual(max(abs(v) for v in before.values()),.30+1e-12)
        self.assertTrue(any(abs(v)>0 for v in before.values()))
    def test_signed_units_trim_only(self):
        w=dict(zip(ASSETS,[.5,-.45,.2,-.1])); t=trim(w); q=queue(w)
        for a in ASSETS:
            self.assertAlmostEqual(w[a]*(1-q[a]),t[a])
            self.assertLessEqual(abs(t[a]),abs(w[a]))
        self.assertLessEqual(sum(abs(v) for v in t.values()),.85+1e-12)
    def test_drawdown_guard_causal_cash(self):
        bars={a:[(100.+i,101.+i,99.+i,100.+i,100.) for i in range(201)] for a in ASSETS}
        self.assertEqual(sleeve_targets(bars,200,6900.,10000.),{a:0. for a in ASSETS})
if __name__=="__main__":unittest.main()
