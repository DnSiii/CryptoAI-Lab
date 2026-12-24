"""Stage an append-only paper reconciliation candidate in a disposable namespace.

The official verifier source and canonical ledger copies are never rewritten. The
continuity verifier runs on the canonical input before any candidate projection.
The candidate projection changes only the two historical notional fields covered
by independently observed publication receipts. No market refresh or publishing.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from audit_v13_order_notional_recovery import audit, git_blob_sha
from verify_published_paper_history import verify as verify_published_prefix

ENGINES = ("v13", "v14", "v15", "v16")
ALL_TRACKS = (*ENGINES, "v99", "core_comparison_v1", "opportunity_v1", "combined_v1")
VERIFIERS = ("verify_paper_cycle_v13.py", "verify_opportunity_cycle_v1.py",
             "verify_v14_cycle.py", "verify_v15_cycle.py", "verify_v16_cycle.py", "verify_v99_cycle.py")
HISTORY_VERIFIER = "verify_published_paper_history.py"
CONFIGS = ("candidate_v13_circuit_breaker.json", "candidate_v14_max_capture.json",
           "candidate_v15_adaptive_capture.json", "candidate_v16_experimental_balanced_relaxed.json",
           "candidate_v99_asymmetric.json")
# Exact immutable blobs from main a078210, before any reconciliation work.
ORIGINAL_VERIFIER_BLOBS = {
    "verify_paper_cycle_v13.py": "22ca6fdc5b1e5b14fca4985e0b2975e7c5a5e7d1",
    "verify_opportunity_cycle_v1.py": "b36ceb52a2e4f6c475fce2c36c06e819572de26f",
    "verify_v14_cycle.py": "780c40258a0790170e782d5eb6ec0041af8eb81e",
    "verify_v15_cycle.py": "f64b2ab091e96305f85cf5b5449f67f90b04f202",
    "verify_v16_cycle.py": "c670d2bbcc8ec7d0f86f2479b54ff4ae567dab0d",
    "verify_v99_cycle.py": "f6882041655f826e1f24f758ffb52f46718449b3",
    "verify_published_paper_history.py": "b370f3f7cf2d9fd3a56ed0f61614cd54df6618f9"
}
FROZEN_CONFIG_BLOBS = {
    "candidate_v13_circuit_breaker.json": "31acfa71cd980065e05a198d8247625ae8721f66",
    "candidate_v14_max_capture.json": "c8a8729887cb45a7c7f7ab8442b9aa777b305f00",
    "candidate_v15_adaptive_capture.json": "5a5e9c37982a9408e712e7de8aad24765b0eba98",
    "candidate_v16_experimental_balanced_relaxed.json": "119afa6cae048d55523fd73980052880fa44999a",
    "candidate_v99_asymmetric.json": "3928108ba18a0ffa501fe88887fcf2bff417170e"
}
DATA = [f"reports/paper_{v}_ledger.json" for v in ALL_TRACKS]
DATA += [f"reports/paper_{v}_snapshot.json" for v in ALL_TRACKS]
DATA += [f"state/paper_{v}_state.json" for v in (*ENGINES, "v99", "opportunity_v1")]
DATA += ["state/paper_v15_universe.json", "reports/paper_data_sync_v13.json",
         "reports/paper_data_sync_v15.json", "reports/paper_comparison_v1.json"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_new_notionals(old: dict, new: dict) -> None:
    for d in new["decisions"][len(old["decisions"]):]:
        if d["timestamp"] <= old["latest_data_timestamp"]:
            raise ValueError("appended decision timestamp crosses published cutoff")
        for a in d["adjustments"]:
            identity = f"{d['timestamp']} {a['symbol']}"
            displayed = a["order_value_brl"]
            precise = a.get("order_value_brl_unrounded")
            delta = float(a["new_weight"]) - float(a["previous_weight"])
            if not math.isfinite(delta) or delta == 0:
                raise ValueError(f"invalid appended weight change: {identity}")
            if a.get("order_side") != ("buy" if delta > 0 else "sell"):
                raise ValueError(f"invalid appended order side: {identity}")
            if precise is None or not math.isfinite(precise) or precise <= 0:
                raise ValueError(f"appended raw amount missing or invalid: {identity}")
            if not math.isfinite(displayed) or displayed < 0 or round(precise, 2) != displayed:
                raise ValueError(f"appended raw/display mismatch: {identity}")
            if displayed == 0 and not precise < 0.005:
                raise ValueError(f"invalid appended sub-cent order: {identity}")


def verify_historical_view_notionals(view: dict) -> None:
    """Check every projected order against the original monetary invariant."""
    for d in view["decisions"]:
        for a in d["adjustments"]:
            identity=f"{d['timestamp']} {a['symbol']}"
            displayed=a["order_value_brl"]
            raw=a.get("order_value_brl_unrounded")
            if not math.isfinite(displayed) or displayed<0:
                raise ValueError(f"invalid projected display: {identity}")
            if raw is not None and (not math.isfinite(raw) or raw<=0 or round(raw,2)!=displayed):
                raise ValueError(f"invalid projected raw/display: {identity}")
            if displayed==0:
                delta=float(a["new_weight"])-float(a["previous_weight"])
                if (raw is None or not 0<raw<0.005 or not math.isfinite(delta) or delta==0
                        or a.get("order_side")!=("buy" if delta>0 else "sell")):
                    raise ValueError(f"projected zero notional lacks strict raw proof: {identity}")


def build_view(old_raw: bytes, new_raw: bytes, evidence: dict, *, recovered: dict | None = None,
               coincident: dict | None = None) -> tuple[dict, dict]:
    old, new = json.loads(old_raw), json.loads(new_raw)
    verify_published_prefix(old, new)  # unchanged official verifier function
    strict_new_notionals(old, new)
    sidecar = audit(old_raw, evidence, known_resolved=recovered, known_coincident=coincident)
    view = copy.deepcopy(new)
    for row in sidecar["proposed_adjustment_sidecar"]:
        di, ai = row["decision_index"], row["adjustment_index"]
        decision = view["decisions"][di]
        adj = decision["adjustments"][ai]
        if (decision["timestamp"] != row["timestamp"] or adj["symbol"] != row["symbol"]
                or any(adj[k] != val for k, val in row["old"].items())
                or any(k in adj for k in row["old_missing_fields"])):
            raise ValueError("candidate prefix differs from audited row")
        adj.update(row["candidate"])
    # Independent reversible diff check: nothing outside the audited two fields
    # can differ; in particular original equity, P&L, positions and append are exact.
    undo = copy.deepcopy(view)
    for row in sidecar["proposed_adjustment_sidecar"]:
        old_adj=undo["decisions"][row["decision_index"]]["adjustments"][row["adjustment_index"]]
        for key in row["old_missing_fields"]:
            old_adj.pop(key)
        old_adj.update(row["old"])
    if undo != new:
        raise ValueError("projection changed unaudited data")
    if view["decisions"][len(old["decisions"]):] != new["decisions"][len(old["decisions"]):]:
        raise ValueError("candidate append was altered")
    verify_historical_view_notionals(view)
    return view, sidecar


def write_copy(stage: Path, name: str, content: bytes) -> None:
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def run_verifier(stage: Path, name: str) -> dict:
    run = subprocess.run([sys.executable, str(stage / "scripts" / name)],
                         cwd=stage, capture_output=True, text=True, check=False)
    return {"verifier": name, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}


def stage_recovery(code: Path, baseline: Path, candidate: Path, evidence_dir: Path,
                   sidecar_output: Path | None = None) -> dict:
    # Pin inputs before staging; never pass original checkout paths to an output API.
    base_ledgers = {v: (baseline/f"reports/paper_{v}_ledger.json").read_bytes() for v in ALL_TRACKS}
    original = {p: (candidate/p).read_bytes() for p in DATA}
    configs = {p: (code/"config"/p).read_bytes() for p in CONFIGS}
    verifier_sources = {p: (code/"scripts"/p).read_bytes() for p in (*VERIFIERS, HISTORY_VERIFIER)}
    for p,content in verifier_sources.items():
        if git_blob_sha(content)!=ORIGINAL_VERIFIER_BLOBS[p]:
            raise RuntimeError(f"official verifier bytes differ from frozen source: {p}")
    for p,content in configs.items():
        if git_blob_sha(content)!=FROZEN_CONFIG_BLOBS[p]:
            raise RuntimeError(f"frozen configuration differs from original: {p}")
    cutoffs={v:json.loads(original[f"reports/paper_{v}_ledger.json"])["latest_data_timestamp"] for v in ALL_TRACKS}
    if len(set(cutoffs.values()))!=1:
        raise RuntimeError("candidate track cutoffs diverge")
    evidence = {v: json.loads((evidence_dir/f"{v}_publication_receipts.json").read_text()) for v in ENGINES}
    resolved = json.loads((evidence_dir/"v16_recovered_zero_receipts.json").read_text())
    coincident_proof = json.loads((evidence_dir/"rounding_coincident_scale_receipts.json").read_text())
    if coincident_proof.get("status")!="AUDITED_ROUNDING_COINCIDENT_SCALE_ROWS_NOT_PUBLISHED":
        raise RuntimeError("unexpected rounding-coincident proof status")
    projections = {}
    sidecars = {}
    for v in ENGINES:
        path = f"reports/paper_{v}_ledger.json"
        projections[path], sidecars[v] = build_view(base_ledgers[v], original[path], evidence[v],
                                                 recovered=resolved if v=="v16" else None,
                                                 coincident=coincident_proof["engines"][v])

    with tempfile.TemporaryDirectory(prefix="paper-reconciliation-candidate-") as folder:
        stage = Path(folder)
        for name, content in original.items():
            write_copy(stage, name, content)
        for p, content in verifier_sources.items():
            write_copy(stage, f"scripts/{p}", content)
        for p, content in configs.items():
            write_copy(stage, f"config/{p}", content)
        for v, content in base_ledgers.items():
            write_copy(stage, f"reports/published_baseline/paper_{v}_ledger.json", content)

        # Original canonical branch and append remain intact: the real continuity
        # checker must pass before staging the separate, labelled candidate view.
        history = run_verifier(stage, HISTORY_VERIFIER)
        if history["exit_code"] != 0:
            raise RuntimeError(f"canonical history did not pass: {history}")
        # Show the old verifier still rejects the uncorrected archival V13 view.
        canonical_v13 = run_verifier(stage, VERIFIERS[0])
        if canonical_v13["exit_code"] == 0 or "valor bruto não reconcilia com valor exibido" not in canonical_v13["stderr"]:
            raise RuntimeError(f"expected known original V13 defect did not reproduce: {canonical_v13}")

        for name, view in projections.items():
            write_copy(stage, name, (json.dumps(view, ensure_ascii=False, indent=2) + "\n").encode())
        checks = [run_verifier(stage, name) for name in VERIFIERS]

        for p, content in verifier_sources.items():
            if sha((stage/"scripts"/p).read_bytes()) != sha(content):
                raise RuntimeError("staged official verifier bytes changed")

    for p, content in original.items():
        if sha((candidate/p).read_bytes()) != sha(content):
            raise RuntimeError("canonical candidate input was changed")
    for v, content in base_ledgers.items():
        if sha((baseline/f"reports/paper_{v}_ledger.json").read_bytes()) != sha(content):
            raise RuntimeError("published baseline input was changed")

    verified = all(c["exit_code"] == 0 for c in checks)
    unresolved_total = sum(len(v["unresolved_legacy_raw"]) for v in sidecars.values())
    patch_total=sum(s["patch_rows"] for s in sidecars.values())
    if patch_total!=2006 or sum(s["rounding_coincident_scale_rows"] for s in sidecars.values())!=34 or sum(s["recovered_legacy_zero_raw_rows"] for s in sidecars.values())!=3:
        raise RuntimeError("unexpected reconciled patch coverage: require 1969 + 34 + 3")
    archived_only=all(original[f"reports/paper_{v}_ledger.json"]==base_ledgers[v] for v in ALL_TRACKS)
    output_receipts={}
    if sidecar_output is not None:
        dest=sidecar_output.resolve()
        if any(dest==root.resolve() or dest.is_relative_to(root.resolve()) for root in (code,baseline,candidate)):
            raise RuntimeError("sidecar output must be separate from code and canonical checkouts")
        if not verified or unresolved_total:
            raise RuntimeError("cannot materialize sidecars from incomplete verification")
        dest.mkdir(parents=True,exist_ok=False)
        for v,s in sidecars.items():
            name=f"{v}_historical_notional_correction_sidecar.json"
            body=dict(s, status="AUDITED_CANDIDATE_ONLY_NOT_PUBLISHED",
                      canonical_candidate_sha256=sha(original[f"reports/paper_{v}_ledger.json"]),
                      projected_candidate_sha256=sha(json.dumps(projections[f"reports/paper_{v}_ledger.json"],sort_keys=True,separators=(",",":"),allow_nan=False).encode()),
                      candidate_through=projections[f"reports/paper_{v}_ledger.json"]["latest_data_timestamp"])
            content=(json.dumps(body,indent=2,allow_nan=False)+"\n").encode()
            write_copy(dest,name,content)
            output_receipts[name]=sha(content)
        manifest={"status":"CANDIDATE_SIDECARS_ONLY_NOT_PUBLISHED","patch_rows":patch_total,
                  "unresolved_historical_raw_count":unresolved_total,"source_through":json.loads(base_ledgers["v13"])["latest_data_timestamp"],
                  "candidate_through":json.loads(original["reports/paper_v13_ledger.json"])["latest_data_timestamp"],
                  "canonical_candidate_ledger_sha256":{v:sha(original[f"reports/paper_{v}_ledger.json"]) for v in ALL_TRACKS},
                  "sidecar_sha256":output_receipts}
        write_copy(dest,"manifest.json",(json.dumps(manifest,indent=2,allow_nan=False)+"\n").encode())
    return {
        "status": "CANDIDATE_CHECKED_NOT_PUBLISHED",
        "candidate_gate_passed": verified and unresolved_total==0 and not archived_only,
        "historical_patch_rows":patch_total,
        "sidecar_sha256":output_receipts,
        "official_candidate_checks_passed": verified,
        "published_history_preserved": True,
        "unchanged_verifier_blobs": ORIGINAL_VERIFIER_BLOBS,
        "unchanged_frozen_config_blobs": FROZEN_CONFIG_BLOBS,
        "all_candidate_track_cutoffs": cutoffs,
        "original_v13_defect_reproduced": True,
        "complete_historical_notional_integrity": verified and unresolved_total == 0,
        "unresolved_historical_raw_count": unresolved_total,
        "source_baseline_through": json.loads(base_ledgers["v13"])["latest_data_timestamp"],
        "candidate_through": json.loads(original["reports/paper_v13_ledger.json"])["latest_data_timestamp"],
        "archived_only": archived_only,
        "history_verifier": history,
        "verifiers": checks,
        "sidecars": {v: {k: value for k, value in s.items() if k != "proposed_adjustment_sidecar"} for v,s in sidecars.items()},
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--code-root", type=Path, required=True)
    p.add_argument("--baseline-root", type=Path, required=True)
    p.add_argument("--candidate-root", type=Path, required=True)
    p.add_argument("--evidence-root", type=Path, required=True)
    p.add_argument("--sidecar-output", type=Path, help="Separate scratch directory, never overwrite canonical files")
    p.add_argument("--expect-verified-archive", action="store_true",
                   help="Audit-only archived fixture, never a fresh release gate")
    args = p.parse_args()
    result = stage_recovery(args.code_root, args.baseline_root, args.candidate_root, args.evidence_root,args.sidecar_output)
    print(json.dumps(result, indent=2, allow_nan=False))
    if args.expect_verified_archive:
        if not (result["archived_only"] and result["official_candidate_checks_passed"]
                and result["unresolved_historical_raw_count"] == 0
                and result["complete_historical_notional_integrity"] and not result["candidate_gate_passed"]):
            raise SystemExit(2)
        return
    # A production-quality candidate gate still rejects archived-only or unresolved data.
    if not result["candidate_gate_passed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
