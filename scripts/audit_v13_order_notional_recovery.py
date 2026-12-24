"""Read-only audit and candidate correction sidecar for historical paper V13 order notional.

Usage:
  python scripts/audit_v13_order_notional_recovery.py LEDGER RECEIPTS > /tmp/v13-candidate.json

Does not write, replace, or approve any historical ledger. Candidate values are not
a new economic replay. A separate reviewed publication process is required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

HEX = re.compile(r"^[0-9a-f]{40}$")


def git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def fail(message: str) -> None:
    raise ValueError(message)


def audit(raw: bytes, evidence: dict) -> dict:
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
        receipts[t] = r

    rows = []
    total = 0
    for d_index, decision in enumerate(ledger["decisions"]):
        timestamp = decision["timestamp"]
        for a_index, a in enumerate(decision["adjustments"]):
            total += 1
            value = a.get("order_value_brl_unrounded")
            displayed = float(a["order_value_brl"])
            if not math.isfinite(displayed) or displayed < 0:
                fail("invalid historical display")
            if value is None:
                if displayed <= 0:
                    fail("legacy adjustment with neither positive notional nor raw proof")
                continue
            raw_notional = float(value)
            if not math.isfinite(raw_notional) or raw_notional <= 0:
                fail("invalid historical raw notional")
            if round(raw_notional, 2) == displayed:
                continue
            receipt = receipts.get(timestamp)
            if receipt is None:
                fail(f"missing publication evidence for {timestamp}")
            factor = receipt["cutoff_capital_brl"] / receipt["base_capital_brl"]
            # Reproduce the old documented merge function exactly. Matching is an audit
            # condition, not a search for a factor selected to force reconciliation.
            legacy = round(round(raw_notional, 2) * factor, 2)
            if legacy != displayed:
                fail(f"archived display is not explained by legacy merge: {timestamp} {a['symbol']}")
            candidate_raw = raw_notional * factor
            candidate_display = round(candidate_raw, 2)
            if not math.isfinite(candidate_raw) or candidate_raw <= 0 or candidate_display < 0:
                fail("invalid candidate")
            rows.append({
                "decision_index": d_index,
                "adjustment_index": a_index,
                "timestamp": timestamp,
                "symbol": a["symbol"],
                "previous_commit": receipt["previous_commit"],
                "next_commit": receipt["next_commit"],
                "cutoff": receipt["cutoff"],
                "factor": factor,
                "old": {"order_value_brl_unrounded": value, "order_value_brl": displayed},
                "candidate": {"order_value_brl_unrounded": candidate_raw, "order_value_brl": candidate_display},
            })
    if total != ledger["summary"]["position_adjustments"] or total != evidence["expected_adjustments"]:
        fail("unexpected adjustment count")
    if len(rows) != evidence["expected_mismatches"] or set(r["timestamp"] for r in rows) != set(receipts):
        fail("incomplete/not exact mismatch coverage")
    display_changes = [r for r in rows if r["old"]["order_value_brl"] != r["candidate"]["order_value_brl"]]
    return {
        "status": "AUDITED_CANDIDATE_ONLY_NOT_PUBLISHED",
        "scope": "historical order notional fields only; P&L and equity unchanged",
        "published_ledger_blob": evidence["published_ledger_blob"],
        "published_through": evidence["published_through"],
        "total_adjustments": total,
        "explained_mismatches": len(rows),
        "display_changes": len(display_changes),
        "display_sum_delta_brl": round(sum(r["candidate"]["order_value_brl"] - r["old"]["order_value_brl"] for r in rows), 2),
        "max_display_delta_brl": round(max((abs(r["candidate"]["order_value_brl"] - r["old"]["order_value_brl"]) for r in rows), default=0), 2),
        "proposed_adjustment_sidecar": rows,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("receipts", type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.ledger.read_bytes(), json.loads(args.receipts.read_text())), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
