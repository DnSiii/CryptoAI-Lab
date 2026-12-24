"""Synthetic metric arithmetic, no market data."""
import unittest
from .v98_rd3_artifact_metric_oracle_20261224 import independent_cell,eq_metric
class Tests(unittest.TestCase):
    def test_two_fixed_calendar_days_and_terminal_mark(self):
        rows=[];old=10000.
        for i in range(48):
            current=old*(1.02 if i==23 else .99 if i==47 else 1.)
            r={"prior_equity":old,"pre":current,"equity":current,"regime":"BULL" if i<24 else "BEAR",
               "weights":{"BTCUSDT":.25,"ETHUSDT":-.25,"BNBUSDT":0.,"SOLUSDT":0.},
               "turnover":0.1,"fee_return":.0001,"funding_return":.0002}
            rows.append(r);old=current
        rows[-1]["terminal_close_equity"]=old*.99
        m=independent_cell(rows)
        self.assertEqual(m["calendar_days"],2)
        self.assertEqual(m["positive_days"],1)
        self.assertAlmostEqual(m["return"],1.02*.99*.99-1)
        self.assertAlmostEqual(m["daily_pf"],.02/(1-.99*.99))
        self.assertAlmostEqual(m["max_gross"],.5)
        self.assertEqual(m["hard_cap_breaches"],0)
        self.assertAlmostEqual(m["concentration_hhi"],.5)
    def test_exact_deep_metric_tamper(self):
        a={"one":{"x":.12},"two":0};b={"one":{"x":.12},"two":0}
        eq_metric(a,b,"test")
        b["one"]["x"]+=.01
        with self.assertRaisesRegex(ValueError,"METRIC_MISMATCH"):eq_metric(a,b,"test")
if __name__=="__main__":unittest.main()
