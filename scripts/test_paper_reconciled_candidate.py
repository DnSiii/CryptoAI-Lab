"""Adversarial audit tests for separately staged historical notional projection."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path

from audit_v13_order_notional_recovery import audit
from stage_paper_recovery_projection import build_view, verify_historical_view_notionals


def rejection(name, fn):
    try:
        fn()
    except (ValueError, RuntimeError, KeyError) as e:
        print("PASS expected rejection", name, str(e))
    else:
        raise AssertionError(f"invalid fixture accepted: {name}")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args()
    raw=(a.baseline/"reports/paper_v16_ledger.json").read_bytes()
    receipts=json.loads((a.evidence/"v16_publication_receipts.json").read_text())
    proof=json.loads((a.evidence/"v16_recovered_zero_receipts.json").read_text())
    coincident=json.loads((a.evidence/"rounding_coincident_scale_receipts.json").read_text())["engines"]["v16"]
    rejection("default still rejects missing historical raw",lambda:audit(raw,receipts))
    def bad(key, mutate):
        x=copy.deepcopy(proof);mutate(x)
        rejection(key,lambda:audit(raw,receipts,known_resolved=x,known_coincident=coincident))
    bad("pending repeat",lambda x:x.update(status="PENDING_REPEAT_EXACT_REPLAY"))
    bad("same run repeated",lambda x:x["second_replay"].update(run_id=x["first_replay"]["run_id"]))
    bad("no independent proof",lambda x:x["second_replay"].update(matched_first_proof=False))
    bad("missing reconstructed row",lambda x:x["cases"]["oct"]["unrounded_candidates"].pop())
    bad("invalid reconstructed subcent",lambda x:x["cases"]["sept"]["unrounded_candidates"][0].update(candidate_raw_brl=0.005))
    bad("wrong original proof blob",lambda x:x["cases"]["oct"].update(published_blob="0"*40))
    bad("wrong missing raw historical row",lambda x:x["original_rows"][0].update(previous_weight=0.0))
    x=copy.deepcopy(coincident);x["rows"][0]["receipt"]["cutoff_capital_brl"]+=0.01
    rejection("coincident receipt altered",lambda:audit(raw,receipts,known_resolved=proof,known_coincident=x))
    rejection("canonical ledger modified",lambda:audit(raw+b" ",receipts,known_resolved=proof,known_coincident=coincident))
    view,sidecar=build_view(raw,raw,receipts,recovered=proof,coincident=coincident)
    assert sidecar["explained_mismatches"]==525 and sidecar["rounding_coincident_scale_rows"]==25
    assert sidecar["recovered_legacy_zero_raw_rows"]==3 and sidecar["patch_rows"]==553
    assert not sidecar["unresolved_legacy_raw"]
    row=next(x for x in sidecar["proposed_adjustment_sidecar"] if x["patch_kind"]=="REPEATED_EXACT_LEGACY_RAW_REPLAY")
    d=view["decisions"][row["decision_index"]]["adjustments"][row["adjustment_index"]]
    del d["order_value_brl_unrounded"]
    rejection("projected zero without proof",lambda:verify_historical_view_notionals(view))
    print("11 adversarial rejections and full V16 projection PASS")


if __name__=="__main__":
    main()
