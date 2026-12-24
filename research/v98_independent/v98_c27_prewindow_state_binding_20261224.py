"""Bind frozen C27 training carry to prospective opening metadata, no market reads.

Closes an important integration gap: the older verified-kernel wrapper accepts
an arbitrary caller-supplied state digest and does not bind absolute_index to
the start UTC in the source receipt. This gate still DOES NOT authenticate the
future source, replace a signed independent precommit, or authorize validation.
"""
from datetime import datetime,timezone
import hashlib
import json
import math
from .v98_c27_independent_continuation_audit_20261224 import (
    ASSETS, PIN_PRICE, PIN_FUND, PIN_CARRY, N, digest_state)

BOUNDARY="2026-01-01T00:00:00Z"
START="2022-12-01T00:00:00Z"
BASELINE="6c609dacde9f197ba58ed23546bd14fda968a035"
SCALES=("1x","2x","4x","8x","12x")

def _parse(utc):
    x=datetime.fromisoformat(utc.replace("Z","+00:00"))
    if x.utcoffset() is None or x.utcoffset().total_seconds()!=0:
        raise ValueError("STATE_BIND_NON_UTC")
    return x

def verify_opening_metadata(source_receipt, training_audit, scenario_states):
    """Operate exclusively on provided metadata and already-attested training states.

    A future market file MUST NOT be passed here. Independent artifact/run and
    data-custodian verification remain distinct external prerequisites. No
    alternate future start is accepted until an audited chronological bridge
    exists; phase083_used=False and a precommit string are only assertions.
    """
    if (source_receipt.get("candidate_commit")!=BASELINE or
        source_receipt.get("mode")!="V98_C27_PROSPECTIVE_SOURCE_ONLY" or
        source_receipt.get("exchange")!="Binance" or source_receipt.get("product")!="USD-M"
        or source_receipt.get("interval")!="1h" or source_receipt.get("phase083_used") is not False
        or source_receipt.get("fitting_allowed") is not False
        or set(source_receipt.get("assets",{}))!=set(ASSETS)):
        raise ValueError("STATE_BIND_SOURCE_METADATA")
    start=_parse(source_receipt["start_utc"])
    end=_parse(source_receipt["end_utc"])
    if start!=_parse(BOUNDARY) or end<=start or end.minute or end.second or end.microsecond:
        raise ValueError("STATE_BIND_UNATTESTED_GAP_OR_WINDOW")
    if (source_receipt.get("window_precommitted") is not True or
        not source_receipt.get("precommit_reference")):
        raise ValueError("STATE_BIND_MISSING_PRECOMMIT_CLAIM")
    if (training_audit.get("status")!="C27_FIXED_TRAINING_AUDIT_NOT_VALIDATION" or
        training_audit.get("holdout_accessed") is not False or
        training_audit.get("promotion_eligible") is not False or
        training_audit.get("price_manifest_sha256")!=PIN_PRICE or
        training_audit.get("funding_manifest_sha256")!=PIN_FUND):
        raise ValueError("STATE_BIND_UNPINNED_TRAINING")
    records=training_audit.get("scenarios",{})
    if set(records)!=set(SCALES) or set(scenario_states)!=set(SCALES):
        raise ValueError("STATE_BIND_MISSING_COST_PATH")
    start_index=int((start-_parse(START)).total_seconds()/3600)
    if start_index!=N:
        raise ValueError("STATE_BIND_CLOCK")
    hashes={}
    for scale in SCALES:
        record=records[scale]
        st=scenario_states[scale]
        h=digest_state(st)
        straight=record.get("straight",{})
        stitched=record.get("two_processes",[])
        if (straight.get("checked_hours")!=15048 or
            straight.get("independent_accounting_reconciled") is not True or
            len(stitched)!=2 or [x.get("checked_hours") for x in stitched]!=[6000,9048] or
            any(x.get("independent_accounting_reconciled") is not True for x in stitched)):
            raise ValueError("STATE_BIND_INCOMPLETE_AUDIT_"+scale)
        if (h!=record.get("checkpoint_sha256") or h!=straight.get("carry_sha256") or
              h!=stitched[-1].get("carry_sha256") or (scale in PIN_CARRY and h!=PIN_CARRY[scale])):
            raise ValueError("STATE_BIND_CHECKPOINT_DIGEST_"+scale)
        if st.get("absolute_index")!=start_index or set(st.get("histories",{}))!=set(ASSETS) or any(len(st["histories"][a])!=start_index for a in ASSETS):
            raise ValueError("STATE_BIND_CHECKPOINT_TIME_"+scale)
        hashes[scale]=h
    return {"status":"METADATA_AND_TRAINING_CARRY_BOUND_NOT_SOURCE_ATTESTED",
            "start_utc":source_receipt["start_utc"],"absolute_index":start_index,
            "scenario_checkpoint_hashes":hashes,"future_market_read":False,
            "economic_replay_allowed":False,"promotion_eligible":False,
            "remaining":["independent_artifact_and_custodian_attestation",
                         "exact_signed_validation_contract",
                         "complete_native_funding_and_exchange_source_provenance",
                         "independent_economic_validation_and_unopened_holdout"]}
