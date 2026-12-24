"""Cross-engine read-only diagnosis of the historic order notional scaling defect.

Uses V13's observed paper-results publication cutoffs as a common workflow timeline,
with independently pinned final ledgers and a subset of actual V14-16 headers.
This is an arithmetic diagnosis, not approval to rewrite or publish any ledger.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path


def git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def diagnose(ledgers: dict[str, bytes], evidence: dict) -> dict:
    result = {}
    timeline = {r["timestamp"]: r for r in evidence["publication_timeline"]}
    if len(timeline) != len(evidence["publication_timeline"]):
        raise ValueError("duplicate timeline")
    for engine, raw in ledgers.items():
        expected = evidence["ledgers"][engine]
        if git_blob_sha(raw) != expected["blob"]:
            raise ValueError(f"{engine}: unexpected final ledger bytes")
        ledger = json.loads(raw)
        if ledger.get("mode") != "PAPER_ONLY" or ledger.get("schema_version") != 4:
            raise ValueError(f"{engine}: unexpected schema")
        if ledger["latest_data_timestamp"] != evidence["published_through"]:
            raise ValueError(f"{engine}: unexpected final cutoff")
        curve = {r["timestamp"]: r["capital_brl"] for r in ledger["equity_curve"]}
        for s in evidence["sampled_headers"][engine]:
            if curve.get(s["cutoff"]) != s["capital_brl"] or s["base_capital_brl"] != ledger["base_capital_brl"]:
                raise ValueError(f"{engine}: sampled published capital mismatch")
        total = explained = changed = 0
        delta = max_delta = 0.0
        for decision in ledger["decisions"]:
            t = decision["timestamp"]
            for a in decision["adjustments"]:
                total += 1
                raw_order = a.get("order_value_brl_unrounded")
                shown = a["order_value_brl"]
                if not math.isfinite(shown) or shown < 0:
                    raise ValueError(f"{engine}: bad display")
                if raw_order is None:
                    continue
                if not math.isfinite(raw_order) or raw_order <= 0:
                    raise ValueError(f"{engine}: bad raw")
                if round(raw_order, 2) == shown:
                    continue
                r = timeline.get(t)
                if not r or not r["cutoff"] < t <= r["through"]:
                    raise ValueError(f"{engine}: missing valid shared publication cutoff at {t}")
                cap = curve.get(r["cutoff"])
                if cap is None or not math.isfinite(cap) or cap <= 0:
                    raise ValueError(f"{engine}: invalid immutable cutoff capital at {t}")
                factor = cap / ledger["base_capital_brl"]
                if round(round(raw_order, 2) * factor, 2) != shown:
                    raise ValueError(f"{engine}: unexplained mismatch at {t} {a['symbol']}")
                explained += 1
                new_display = round(raw_order * factor, 2)
                changed += new_display != shown
                delta += new_display - shown
                max_delta = max(max_delta, abs(new_display - shown))
        if total != expected["total"] or total != ledger["summary"]["position_adjustments"] or explained != expected["bad"]:
            raise ValueError(f"{engine}: unexpected totals")
        result[engine] = {"adjustments": total, "explained": explained,
                          "display_changes": changed, "display_sum_delta_brl": round(delta, 2),
                          "max_display_delta_brl": round(max_delta, 2),
                          "independently_sampled_headers": len(evidence["sampled_headers"][engine])}
    return {"status": "DIAGNOSIS_ONLY_NOT_PUBLISHED", "total_explained": sum(v["explained"] for v in result.values()),
            "engines": result}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    for engine in ("v13", "v14", "v15", "v16"):
        p.add_argument(engine, type=Path)
    args = p.parse_args()
    print(json.dumps(diagnose({v: getattr(args,v).read_bytes() for v in ("v13","v14","v15","v16")},
                             json.loads(args.evidence.read_text())), indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
