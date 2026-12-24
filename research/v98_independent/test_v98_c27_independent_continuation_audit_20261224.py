"""Adversarial synthetic-only tests; no future prices or validation data."""
import copy
import unittest
from .v98_c27_independent_continuation_audit_20261224 import audit_continuation,ASSETS
from .v98_c27_variable_horizon_kernel import continue_replay
from .v98_composed_c26 import WARMUP

class IndependentAuditTests(unittest.TestCase):
    def setUp(self):
        start=WARMUP+2
        self.state=dict(equity=10000.,peak=10000.,weights={a:.1 for a in ASSETS},
                        queued={a:0. for a in ASSETS},
                        histories={a:[100.] * start for a in ASSETS},
                        previous_open={a:100. for a in ASSETS},
                        decision_equity=10000.,decision_peak=10000.,absolute_index=start)
        self.bars={a:[(101.,103.,99.,102.,500.),(102.,104.,100.,103.,600.)] for a in ASSETS}
        self.funding={a:{0:.0001} for a in ASSETS}
        self.scale=12.
        self.result=continue_replay(self.bars,self.funding,self.scale,self.state)
    def check(self,r):
        return audit_continuation(self.bars,self.funding,self.state,r,WARMUP,self.scale)
    def test_happy_and_tampered_cashflow(self):
        self.assertEqual(self.check(self.result)["checked_hours"],2)
        for key in ("funding_return","gross_return","cost_return","turnover","equity"):
            with self.subTest(key=key):
                r=copy.deepcopy(self.result); r["ledger"][0][key]+=.01
                with self.assertRaisesRegex(ValueError,"CONT_AUDIT"):
                    self.check(r)
    def test_clock_and_off_clock_buys_rejected(self):
        r=copy.deepcopy(self.result); r["ledger"][0]["order_type"]="strategic"
        with self.assertRaisesRegex(ValueError,"CONT_AUDIT_CLOCK"): self.check(r)
        r=copy.deepcopy(self.result); r["ledger"][0]["weights_after_fill"]["BTCUSDT"]+=.01
        with self.assertRaisesRegex(ValueError,"CONT_AUDIT_OFF_CLOCK_TRADE"): self.check(r)
    def test_queue_and_checkpoint_tamper(self):
        r=copy.deepcopy(self.result); r["ledger"][0]["queued_next_open_sell_fractions"]["BTCUSDT"]+=.01
        with self.assertRaisesRegex(ValueError,"CONT_AUDIT_NEXT_QUEUE"): self.check(r)
        r=copy.deepcopy(self.result); r["carry_out"]["histories"]["BTCUSDT"][-1]+=1
        with self.assertRaisesRegex(ValueError,"CONT_AUDIT_CARRY_HISTORY"): self.check(r)
        r=copy.deepcopy(self.result); r["final_equity"]+=1
        with self.assertRaisesRegex(ValueError,"CONT_AUDIT_TERMINAL_CLOSE"): self.check(r)

if __name__=="__main__": unittest.main()
