"""Read-only historical paper order notional audit, never a publication action.

Normal legacy scale receipts prove the visible mismatches. Additional explicit
receipts cover coincident rounding and independently repeated historic raw
reconstruction. Default invocation still fails closed on missing raw proof.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

HEX = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
RAW = "order_value_brl_unrounded"
DISPLAY = "order_value_brl"


def git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def fail(message: str) -> None:
    raise ValueError(message)


def verify_receipt(r: dict, curve: dict, ledger: dict) -> None:
    t = r["timestamp"]
    for k in ("previous_commit", "next_commit", "previous_ledger_blob", "next_ledger_blob"):
        if not HEX.fullmatch(r[k]):
            fail(f"malformed immutable receipt {k} for {t}")
    if r["previous_commit"] == r["next_commit"]:
        fail("receipt requires distinct publication commits")
    if not (r["cutoff"] < t <= r["through"] <= ledger["latest_data_timestamp"]):
        fail(f"receipt does not bracket {t}")
    for timestamp, capital in ((r["cutoff"], r["cutoff_capital_brl"]),
                               (r["through"], r["through_capital_brl"])):
        if curve.get(timestamp) != capital:
            fail(f"receipt capital does not match immutable equity at {timestamp}")
    if r["base_capital_brl"] != ledger["base_capital_brl"]:
        fail("receipt base inconsistent with the verified segment generator")
    if not math.isfinite(r["cutoff_capital_brl"]) or r["cutoff_capital_brl"] <= 0:
        fail("invalid cutoff capital")


def recovered_rows(proof: dict | None, ledger: dict, evidence: dict) -> dict:
    if proof is None:
        return {}
    if (proof.get("status") != "REPEATED_EXACT_REPLAY_CONFIRMED"
            or proof.get("engine") != "v16" or ledger.get("track") != "v16"
            or proof.get("source_published_ledger_blob") != evidence["published_ledger_blob"]):
        fail("missing confirmed repeated V16 replay evidence for immutable ledger")
    first, repeat = proof["first_replay"], proof["second_replay"]
    if (not first.get("successful") or not repeat.get("successful") or not repeat.get("matched_first_proof")
            or first["run_id"] == repeat["run_id"] or first["job_id"] == repeat["job_id"]
            or not HEX.fullmatch(first["head_commit"]) or not HEX.fullmatch(repeat["head_commit"])):
        fail("two distinct successful source replays are required")
    originals = {(r["timestamp"], r["symbol"]): r for r in proof["original_rows"]}
    if len(originals) != 3 or len(proof["original_rows"]) != 3:
        fail("exact three V16 first-publication missing-raw rows required")
    out = {}
    if set(proof["cases"]) != {"sept", "oct"}:
        fail("expected two replay case proofs")
    for c in proof["cases"].values():
        for key in ("source","previous","previous_blob","previous_state_blob","published","published_blob","sync_blob"):
            if not HEX.fullmatch(c[key]):
                fail(f"invalid replay source receipt {key}")
        if (not SHA256.fullmatch(c["dataset_manifest_sha256"]) or c["dataset_file_count"] != 96
                or c["equity_rows_verified"] <= 0 or c["decision_rows_verified"] <= 0):
            fail("invalid replay data manifest or coverage")
        for replay_row in c["unrounded_candidates"]:
            key=(replay_row["timestamp"],replay_row["symbol"])
            row=originals.get(key)
            if row is None or key in out:
                fail("unknown or duplicated replay candidate")
            if (replay_row["source"]!=c["source"] or replay_row["original_publication"]!=c["published"]
                    or row["first_publication_commit"]!=c["published"]
                    or row["first_ledger_blob"]!=c["published_blob"]
                    or row["previous_publication_commit"]!=c["previous"]
                    or row["previous_ledger_blob"]!=c["previous_blob"]
                    or row["first_through"]!=c["through"]
                    or not row["previous_through"]<key[0]<=row["first_through"]):
                fail("replay does not match immutable original publication receipt")
            precise=replay_row["candidate_raw_brl"]
            if (not math.isfinite(precise) or not 0<precise<0.005
                    or round(precise,2)!=0 or replay_row["archived_display_brl"]!=0):
                fail("recovered raw does not satisfy the original strict sub-cent gate")
            out[key]={"row":row,"precise":precise,"case":c}
    if set(out)!=set(originals):
        fail("repeated exact replay did not cover exactly the three missing raws")
    return out


def audit(raw: bytes, evidence: dict, *, known_unresolved: dict | None = None,
          known_resolved: dict | None = None, known_coincident: dict | None = None) -> dict:
    if git_blob_sha(raw) != evidence["published_ledger_blob"]:
        fail("published ledger bytes do not match the audited immutable blob")
    ledger = json.loads(raw)
    if ledger.get("mode") != "PAPER_ONLY" or ledger.get("schema_version") != 4:
        fail("unexpected ledger schema/mode")
    if ledger.get("candidate") != evidence["candidate"]:
        fail("wrong candidate")
    if ledger["latest_data_timestamp"] != evidence["published_through"]:
        fail("wrong final publication cutoff")
    curve = {}
    for row in ledger["equity_curve"]:
        stamp = row["timestamp"]
        if stamp in curve:
            fail("duplicated equity timestamp")
        curve[stamp] = float(row["capital_brl"])
    receipts = {}
    for r in evidence["receipts"]:
        t = r["timestamp"]
        if t in receipts:
            fail("duplicated receipt for decision hour")
        verify_receipt(r,curve,ledger)
        receipts[t] = r

    if known_unresolved is not None and known_resolved is not None:
        fail("ambiguous unresolved and proven raw receipt selection")
    resolved = recovered_rows(known_resolved,ledger,evidence)
    allowed = {}
    if known_unresolved is not None:
        if (known_unresolved.get("status") != "UNRESOLVED_LEGACY_RAW_NOTIONAL_NO_FABRICATION"
                or known_unresolved.get("engine") != "v16" or ledger.get("track") != "v16"):
            fail("wrong unresolved V16 evidence")
        for row in known_unresolved["rows"]:
            key = (row["timestamp"], row["symbol"])
            if key in allowed:
                fail("duplicate unresolved evidence")
            allowed[key] = row

    coincident = {}
    if known_coincident is not None:
        if known_coincident["published_ledger_blob"]!=evidence["published_ledger_blob"]:
            fail("coincident raw proof refers to a different ledger")
        for row in known_coincident["rows"]:
            key=(row["timestamp"],row["symbol"])
            if key in coincident:
                fail("duplicate coincident scale row")
            verify_receipt(row["receipt"],curve,ledger)
            if row["receipt"]["timestamp"]!=key[0]:
                fail("coincident receipt refers to a different decision hour")
            if key[0] in receipts and row["receipt"]!=receipts[key[0]]:
                fail("conflicting publication receipt for coincident row")
            coincident[key]=row

    rows, unresolved = [], []
    scaled_hours, covered_coincident, covered_resolved = set(), set(), set()
    mismatch_count=total=0
    for d_index, decision in enumerate(ledger["decisions"]):
        timestamp = decision["timestamp"]
        for a_index, a in enumerate(decision["adjustments"]):
            total += 1
            key=(timestamp,a["symbol"])
            value = a.get(RAW)
            displayed = float(a[DISPLAY])
            if not math.isfinite(displayed) or displayed < 0:
                fail("invalid historical display")
            if value is None:
                if displayed <= 0:
                    candidate = resolved.get(key)
                    receipt = candidate["row"] if candidate is not None else allowed.get(key)
                    if (receipt is None or receipt["displayed_brl"] != displayed
                            or receipt["previous_weight"] != a["previous_weight"]
                            or receipt["new_weight"] != a["new_weight"] or RAW in a):
                        fail("legacy adjustment with neither positive notional nor raw proof")
                    if candidate:
                        covered_resolved.add(key)
                        c=candidate["case"]
                        rows.append({
                            "decision_index":d_index,"adjustment_index":a_index,
                            "timestamp":timestamp,"symbol":a["symbol"],
                            "patch_kind":"REPEATED_EXACT_LEGACY_RAW_REPLAY",
                            "previous_commit":c["previous"],"next_commit":c["published"],
                            "source":c["source"],"dataset_manifest_sha256":c["dataset_manifest_sha256"],
                            "old":{DISPLAY:displayed},"old_missing_fields":[RAW],
                            "candidate":{RAW:candidate["precise"],DISPLAY:0.0},
                        })
                    else:
                        unresolved.append({"timestamp":timestamp,"symbol":a["symbol"],
                                           "reason":"historic raw notional absent: no value inferred"})
                continue
            raw_notional = float(value)
            if not math.isfinite(raw_notional) or raw_notional <= 0:
                fail("invalid historical raw notional")
            if round(raw_notional, 2) == displayed:
                extra=coincident.get(key)
                if extra is None:
                    continue
                if extra["old_raw_brl"]!=value or extra["old_display_brl"]!=displayed:
                    fail("rounding-coincident old row differs")
                receipt=extra["receipt"]
                covered_coincident.add(key)
                kind="ROUNDING_COINCIDENT_LEGACY_SCALE"
            else:
                receipt = receipts.get(timestamp)
                if receipt is None:
                    fail(f"missing publication evidence for {timestamp}")
                mismatch_count+=1
                scaled_hours.add(timestamp)
                kind="VISIBLE_LEGACY_SCALE_MISMATCH"
            factor = receipt["cutoff_capital_brl"] / receipt["base_capital_brl"]
            # Reproduce the old documented merge exactly from a separately observed
            # publication factor. Never infer or choose a factor from target display.
            legacy = round(round(raw_notional, 2) * factor, 2)
            if legacy != displayed:
                fail(f"archived display not explained: {timestamp} {a['symbol']}")
            candidate_raw = raw_notional * factor
            candidate_display = round(candidate_raw, 2)
            if not math.isfinite(candidate_raw) or candidate_raw <= 0 or candidate_display < 0:
                fail("invalid candidate")
            rows.append({
                "decision_index": d_index, "adjustment_index": a_index,
                "timestamp": timestamp, "symbol": a["symbol"],"patch_kind":kind,
                "previous_commit": receipt["previous_commit"],"next_commit": receipt["next_commit"],
                "cutoff": receipt["cutoff"],"factor": factor,
                "old": {RAW: value, DISPLAY: displayed}, "old_missing_fields":[],
                "candidate": {RAW: candidate_raw, DISPLAY: candidate_display},
            })
    if total != ledger["summary"]["position_adjustments"] or total != evidence["expected_adjustments"]:
        fail("unexpected adjustment count")
    if mismatch_count != evidence["expected_mismatches"] or scaled_hours != set(receipts):
        fail("incomplete/not exact visible mismatch coverage")
    if {(r["timestamp"], r["symbol"]) for r in unresolved} != set(allowed):
        fail("unresolved historical evidence coverage changed")
    if covered_resolved!=set(resolved) or covered_coincident!=set(coincident):
        fail("recovered/coincident historical evidence coverage changed")
    display_changes = [r for r in rows if r["old"][DISPLAY] != r["candidate"][DISPLAY]]
    return {
        "status": ("INCOMPLETE_CANDIDATE_UNRESOLVED_LEGACY_RAW_NOT_PUBLISHED" if unresolved else
                   "AUDITED_CANDIDATE_ONLY_NOT_PUBLISHED"),
        "unresolved_legacy_raw": unresolved,
        "scope": "historical order notional fields only; P&L and equity unchanged",
        "published_ledger_blob": evidence["published_ledger_blob"],
        "published_through": evidence["published_through"],
        "total_adjustments": total,
        "explained_mismatches": mismatch_count,
        "rounding_coincident_scale_rows": len(covered_coincident),
        "recovered_legacy_zero_raw_rows": len(covered_resolved),
        "patch_rows":len(rows),
        "display_changes": len(display_changes),
        "display_sum_delta_brl": round(sum(r["candidate"][DISPLAY] - r["old"][DISPLAY] for r in rows), 2),
        "max_display_delta_brl": round(max((abs(r["candidate"][DISPLAY] - r["old"][DISPLAY]) for r in rows), default=0), 2),
        "proposed_adjustment_sidecar": rows,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("receipts", type=Path)
    p.add_argument("--coincident-proof",type=Path)
    p.add_argument("--recovered-proof",type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.ledger.read_bytes(), json.loads(args.receipts.read_text()),
                           known_coincident=json.loads(args.coincident_proof.read_text()) if args.coincident_proof else None,
                           known_resolved=json.loads(args.recovered_proof.read_text()) if args.recovered_proof else None),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
