"""Render an explicitly audited, separate reconciled read view to stdout.

This function is not a publication or exchange action. It reads exact canonical
candidate bytes and a candidate sidecar, verifies both identities, reconstructs
only the allowed historical order-notional fields, reverses the diff as an
independent guard, and prints a labelled read view for a separate consumer.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

RAW="order_value_brl_unrounded"
DISPLAY="order_value_brl"
KINDS={"VISIBLE_LEGACY_SCALE_MISMATCH","ROUNDING_COINCIDENT_LEGACY_SCALE","REPEATED_EXACT_LEGACY_RAW_REPLAY"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalized_sha(value: dict) -> str:
    return sha(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode())


def render(canonical: bytes, sidecar: dict) -> dict:
    if sidecar.get("status")!="AUDITED_CANDIDATE_ONLY_NOT_PUBLISHED":
        raise ValueError("unexpected candidate sidecar status")
    if sidecar.get("unresolved_legacy_raw")!=[]:
        raise ValueError("cannot render incomplete historical notional view")
    if sha(canonical)!=sidecar["canonical_candidate_sha256"]:
        raise ValueError("canonical candidate bytes do not match sidecar")
    original=json.loads(canonical)
    if original.get("mode")!="PAPER_ONLY" or original.get("latest_data_timestamp")!=sidecar["candidate_through"]:
        raise ValueError("candidate mode/cutoff differs from sidecar")
    view=copy.deepcopy(original)
    rows=sidecar["proposed_adjustment_sidecar"]
    if len(rows)!=sidecar["patch_rows"]:
        raise ValueError("sidecar patch count differs")
    seen=set()
    for r in rows:
        di,ai=r["decision_index"],r["adjustment_index"]
        if type(di) is not int or type(ai) is not int or di<0 or ai<0 or (di,ai) in seen:
            raise ValueError("invalid duplicated patch index")
        seen.add((di,ai))
        d=view["decisions"][di];a=d["adjustments"][ai]
        if (d["timestamp"]!=r["timestamp"] or a["symbol"]!=r["symbol"]
                or r["timestamp"]>sidecar["published_through"] or r["patch_kind"] not in KINDS):
            raise ValueError("patch identity or historical boundary invalid")
        missing=set(r["old_missing_fields"])
        if (set(r["candidate"])!={RAW,DISPLAY} or set(r["old"])|missing!={RAW,DISPLAY}
                or set(r["old"])&missing or (missing and r["patch_kind"]!="REPEATED_EXACT_LEGACY_RAW_REPLAY")
                or len(r["old_missing_fields"])!=len(missing)):
            raise ValueError("unexpected scope of historical field change")
        if any(a[k]!=v for k,v in r["old"].items()) or any(k in a for k in missing):
            raise ValueError("canonical order differs from recorded original fields")
        raw=r["candidate"][RAW];display=r["candidate"][DISPLAY]
        if not math.isfinite(raw) or raw<=0 or not math.isfinite(display) or display<0 or round(raw,2)!=display:
            raise ValueError("invalid reconciled monetary amount")
        if display==0:
            delta=float(a["new_weight"])-float(a["previous_weight"])
            if not (0<raw<0.005 and math.isfinite(delta) and delta!=0
                    and a.get("order_side")==("buy" if delta>0 else "sell")):
                raise ValueError("zero display lacks strict positive sub-cent proof")
        a.update(r["candidate"])
    undo=copy.deepcopy(view)
    for r in rows:
        a=undo["decisions"][r["decision_index"]]["adjustments"][r["adjustment_index"]]
        for field in r["old_missing_fields"]:
            a.pop(field)
        a.update(r["old"])
    if undo!=original:
        raise ValueError("view changed canonical non-patched fields")
    if normalized_sha(view)!=sidecar["projected_candidate_sha256"]:
        raise ValueError("projection does not match independently verified view hash")
    return view


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("canonical",type=Path)
    p.add_argument("sidecar",type=Path)
    args=p.parse_args()
    result=render(args.canonical.read_bytes(),json.loads(args.sidecar.read_text()))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
