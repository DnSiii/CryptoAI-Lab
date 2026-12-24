"""No data access: synthetic opening-metadata/carry binding tests."""
import copy
import unittest
from unittest.mock import patch
from .v98_c27_prewindow_state_binding_20261224 import (verify_opening_metadata, ASSETS,SCALES,BASELINE,N,PIN_PRICE,PIN_FUND)
from .v98_c27_independent_continuation_audit_20261224 import digest_state

class CarryClockTests(unittest.TestCase):
    def setUp(self):
        self.source={"mode":"V98_C27_PROSPECTIVE_SOURCE_ONLY","candidate_commit":BASELINE,
                     "exchange":"Binance","product":"USD-M","interval":"1h","phase083_used":False,
                     "fitting_allowed":False,"assets":{a:{} for a in ASSETS},
                     "start_utc":"2026-01-01T00:00:00Z","end_utc":"2026-02-01T00:00:00Z",
                     "window_precommitted":True,"precommit_reference":"SYNTHETIC_NO_VALIDATION"}
        self.states={k:{"absolute_index":N,"histories":{a:[100.]*N for a in ASSETS},"scale_fixture":k} for k in SCALES}
        def record(k):
            d=digest_state(self.states[k])
            return {"checkpoint_sha256":d,
                    "straight":{"checked_hours":15048,"independent_accounting_reconciled":True,"carry_sha256":d},
                    "two_processes":[{"checked_hours":6000,"independent_accounting_reconciled":True,"carry_sha256":"f"*64},
                                     {"checked_hours":9048,"independent_accounting_reconciled":True,"carry_sha256":d}]}
        self.audit={"status":"C27_FIXED_TRAINING_AUDIT_NOT_VALIDATION","holdout_accessed":False,
                    "promotion_eligible":False,"price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND,
                    "scenarios":{k:record(k) for k in SCALES}}
        self.pins={k:digest_state(self.states[k]) for k in ("1x","2x","4x")}
    def v(self):
        with patch("research.v98_independent.v98_c27_prewindow_state_binding_20261224.PIN_CARRY",self.pins):
            return verify_opening_metadata(self.source,self.audit,self.states)
    def test_valid_binding_never_allows_economic_replay(self):
        v=self.v()
        self.assertFalse(v["economic_replay_allowed"])
        self.assertFalse(v["future_market_read"])
    def test_gap_and_missing_cost(self):
        self.source["start_utc"]="2026-01-02T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"STATE_BIND_UNATTESTED_GAP"): self.v()
        self.source["start_utc"]="2026-01-01T00:00:00Z"
        del self.states["8x"]
        with self.assertRaisesRegex(ValueError,"STATE_BIND_MISSING_COST_PATH"): self.v()
    def test_swapped_cost_checkpoint_and_missing_provenance(self):
        self.states["8x"],self.states["12x"]=self.states["12x"],self.states["8x"]
        with self.assertRaisesRegex(ValueError,"STATE_BIND_CHECKPOINT_DIGEST"): self.v()
        self.states["8x"],self.states["12x"]=self.states["12x"],self.states["8x"]
        self.audit["price_manifest_sha256"]="a"*64
        with self.assertRaisesRegex(ValueError,"STATE_BIND_UNPINNED_TRAINING"): self.v()
    def test_digest_even_matching_cannot_hide_wrong_clock(self):
        self.states["12x"]["absolute_index"]+=1
        d=digest_state(self.states["12x"])
        record=self.audit["scenarios"]["12x"]
        record["checkpoint_sha256"]=d;record["straight"]["carry_sha256"]=d
        record["two_processes"][-1]["carry_sha256"]=d
        with self.assertRaisesRegex(ValueError,"STATE_BIND_CHECKPOINT_TIME"): self.v()

if __name__=="__main__": unittest.main()
