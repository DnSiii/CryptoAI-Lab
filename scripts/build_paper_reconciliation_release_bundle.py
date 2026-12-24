"""Build a fresh review-only reconciliation release bundle outside all source trees.

No Git write, push, merge, dashboard activation, heartbeat publication, network
trade, or deployment occurs. The proposed activation/heartbeat are deliberately
outside the proposed file tree and cannot be consumed as active pointers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

from stage_paper_recovery_projection import (ALL_TRACKS, ENGINES, DATA,
                                             stage_recovery, verify_published_prefix)
from render_reconciled_read_view import render, normalized_sha

PROOF_ARCHIVE="b4c8a6d49bef5d40ffdadf6975fdc9b76e14c03a"
ACTIVE_DIR="reports/reconciled-v1/active"
POINTER_PATH="reports/reconciled-v1/active.json"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def jbytes(value: dict) -> bytes:
    return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()


def write(root: Path, path: str, data: bytes) -> None:
    target=(root/path).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError("output path escapes review bundle")
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)


def head(root: Path) -> str:
    return subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()


def latest_closed(now: datetime) -> datetime:
    return now.astimezone(timezone.utc).replace(minute=0,second=0,microsecond=0)-timedelta(hours=1)


def verify_release_inputs(official: Path,candidate: Path,expected_head: str) -> dict:
    if head(official)!=expected_head:
        raise RuntimeError("official input checkout identity is not the expected commit")
    raw_hashes={}
    cutoffs={}
    baselines={}
    for track in ALL_TRACKS:
        name=f"paper_{track}_ledger.json"
        old=(official/"reports"/name).read_bytes()
        embedded=(candidate/"reports/published_baseline"/name).read_bytes()
        new=(candidate/"reports"/name).read_bytes()
        if old!=embedded:
            raise RuntimeError(f"failed artifact was not based on current official canonical ledger: {track}")
        old_obj,new_obj=json.loads(old),json.loads(new)
        verify_published_prefix(old_obj,new_obj)
        if new_obj["latest_data_timestamp"]<=old_obj["latest_data_timestamp"]:
            raise RuntimeError(f"candidate does not advance official cutoff: {track}")
        raw_hashes[track]=sha(new)
        baselines[track]=sha(old)
        cutoffs[track]=new_obj["latest_data_timestamp"]
    if len(set(cutoffs.values()))!=1:
        raise RuntimeError("all eight candidate tracks must have the same verified cutoff")
    official_heartbeat=json.loads((official/"reports/paper_runtime_status.json").read_text())
    official_times=official_heartbeat["latest_official_timestamps"]
    if len(set(official_times.values()))!=1 or any(
            json.loads((official/f"reports/paper_{v}_ledger.json").read_text())["latest_data_timestamp"]!=t
            for v,t in official_times.items()):
        raise RuntimeError("official heartbeat/ledger mismatch")
    cutoff=next(iter(cutoffs.values()))
    sync=json.loads((candidate/"reports/paper_data_sync_v13.json").read_text())
    if sync.get("expected_latest_closed_hour")!=cutoff or sync.get("mode")!="PUBLIC_DATA_ONLY" or sync.get("private_api_used") is not False:
        raise RuntimeError("candidate/source public-data cutoff mismatch")
    expected=latest_closed(datetime.now(timezone.utc))
    candidate_dt=datetime.fromisoformat(cutoff)
    if candidate_dt!=expected:
        raise RuntimeError(f"candidate is not the latest closed UTC hour: {candidate_dt} != {expected}")
    return {"observed_official_head":expected_head,"official_baseline_sha256":baselines,
            "canonical_candidate_ledger_sha256":raw_hashes,"candidate_through":cutoff,
            "official_through":next(iter(official_times.values())),
            "freshness_checked_at":datetime.now(timezone.utc).isoformat(),
            "expected_latest_closed_hour":expected.isoformat()}


def build_release_bundle(code: Path,proof_base: Path,official: Path,candidate: Path,
                         evidence: Path,output: Path,expected_head: str,source_run: int,source_artifact: int) -> dict:
    output=output.resolve()
    if any(output==r.resolve() or output.is_relative_to(r.resolve()) for r in (code,proof_base,official,candidate)):
        raise ValueError("review output must be outside every source tree")
    if head(proof_base)!=PROOF_ARCHIVE:
        raise RuntimeError("wrong original proof archive checkout")
    preflight=verify_release_inputs(official,candidate,expected_head)
    output.mkdir(parents=True,exist_ok=False)
    sidecars=output/"review-sidecars"
    gate=stage_recovery(code,proof_base,candidate,evidence,sidecars)
    if not (gate["candidate_gate_passed"] and gate["published_history_preserved"]
            and gate["official_candidate_checks_passed"] and gate["complete_historical_notional_integrity"]
            and gate["unresolved_historical_raw_count"]==0 and gate["historical_patch_rows"]==2006):
        raise RuntimeError("strict release candidate gate not approved by all six unchanged verifiers")
    if gate["candidate_through"]!=preflight["candidate_through"]:
        raise RuntimeError("release gate candidate cutoff differs")
    # Re-run preflight immediately after verification, preventing a stale staged
    # candidate from being accepted if a new UTC hour closed during the checks.
    after=verify_release_inputs(official,candidate,expected_head)
    for key in ("official_baseline_sha256","canonical_candidate_ledger_sha256","candidate_through"):
        if after[key]!=preflight[key]:
            raise RuntimeError(f"input changed during staging: {key}")

    tree=output/"proposed-tree"
    files={}
    for name in DATA:
        raw=(candidate/name).read_bytes()
        write(tree,name,raw)
        files[name]=sha(raw)
    raw_manifest=json.loads((sidecars/"manifest.json").read_text())
    view_bindings={}
    for v in ENGINES:
        name=f"{v}_historical_notional_correction_sidecar.json"
        side=(sidecars/name).read_bytes()
        if sha(side)!=raw_manifest["sidecar_sha256"][name]:
            raise RuntimeError(f"sidecar bytes differ: {v}")
        canonical=(candidate/f"reports/paper_{v}_ledger.json").read_bytes()
        view=render(canonical,json.loads(side))
        view_bytes=jbytes(view)
        side_rel=f"{ACTIVE_DIR}/sidecars/{name}"
        view_rel=f"{ACTIVE_DIR}/views/paper_{v}_ledger.json"
        write(tree,side_rel,side)
        write(tree,view_rel,view_bytes)
        files[side_rel]=sha(side)
        files[view_rel]=sha(view_bytes)
        view_bindings[v]={"sidecar_path":side_rel,"sidecar_sha256":sha(side),
                          "view_path":view_rel,"view_file_sha256":sha(view_bytes),
                          "view_normalized_sha256":normalized_sha(view)}
    release_id=f"reconciled-v1-{preflight['candidate_through'][:13].replace(':','').replace('-','')}-"+sha(jbytes(preflight["canonical_candidate_ledger_sha256"]))[:12]
    manifest={
        "schema_version":1,"status":"VERIFIED_RECONCILED_VIEW",
        "release_id":release_id,"candidate_through":preflight["candidate_through"],
        "proof_archive_commit":PROOF_ARCHIVE,"source_run_id":source_run,"source_artifact_id":source_artifact,
        "canonical_candidate_ledger_sha256":preflight["canonical_candidate_ledger_sha256"],
        "official_baseline_ledger_sha256":preflight["official_baseline_sha256"],
        "historical_patch_rows":gate["historical_patch_rows"],"unresolved_historical_raw_count":0,
        "official_candidate_checks_passed":True,"published_history_preserved":True,"views":view_bindings,
    }
    manifest_path=f"{ACTIVE_DIR}/manifest.json"
    manifest_bytes=jbytes(manifest)
    write(tree,manifest_path,manifest_bytes)
    files[manifest_path]=sha(manifest_bytes)

    # These are proposals, not files in the proposed publication tree. An authorized
    # apply step must create the ACTIVE pointer and official heartbeat atomically,
    # using an expected fresh paper-results head and non-force fast-forward push.
    pointer={
        "schema_version":1,"status":"PROPOSED_NOT_ACTIVE",
        "release_id":release_id,"manifest_path":manifest_path,
        "manifest_sha256":sha(manifest_bytes),"candidate_through":preflight["candidate_through"],
        "note":"Review proposal only; never accepted by the dashboard as an active pointer."
    }
    heartbeat={
        "schema_version":1,"status":"PROPOSED_NOT_PUBLISHED",
        "latest_candidate_timestamps":{v:preflight["candidate_through"] for v in (*ENGINES,"v99")},
        "reconciliation_release_id":release_id,
        "note":"Authorized publication must generate a real UTC heartbeat at commit time; this is not a published heartbeat."
    }
    rollback={
        "schema_version":1,"status":"ROLLBACK_PROPOSAL_NOT_APPLIED",
        "action":"If approval permits rollback, set active pointer SUSPENDED in a new fast-forward commit; never reverse or remove canonical append.",
        "prior_active_pointer_present":(official/POINTER_PATH).is_file(),
        "prior_active_pointer_sha256":sha((official/POINTER_PATH).read_bytes()) if (official/POINTER_PATH).is_file() else None,
        "no_canonical_writes":True,"no_force_push":True,
    }
    write(output,"proposed_active_pointer.json",jbytes(pointer))
    write(output,"proposed_heartbeat.json",jbytes(heartbeat))
    write(output,"proposed_rollback.json",jbytes(rollback))
    write(output,"candidate_gate.json",jbytes(gate))
    result={"status":"REVIEW_ONLY_RELEASE_BUNDLE_NOT_PUBLISHED","release_id":release_id,
            "preflight":preflight,"strict_candidate_gate_passed":True,
            "candidate_gate_sha256":sha(jbytes(gate)),"pointer_proposal_sha256":sha(jbytes(pointer)),
            "heartbeat_proposal_sha256":sha(jbytes(heartbeat)),"rollback_proposal_sha256":sha(jbytes(rollback)),
            "proposed_file_sha256":files,"proposed_file_count":len(files),
            "additional_authorized_writes_required":[POINTER_PATH,"reports/paper_runtime_status.json"],
            "no_pointer_or_heartbeat_in_proposed_tree":not (tree/POINTER_PATH).exists() and not (tree/"reports/paper_runtime_status.json").exists(),
            "source_run_id":source_run,"source_artifact_id":source_artifact}
    write(output,"release_bundle_review_manifest.json",jbytes(result))
    if not result["no_pointer_or_heartbeat_in_proposed_tree"]:
        raise RuntimeError("review bundle contains an active pointer or heartbeat")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("code-root","proof-baseline-root","official-root","candidate-root","evidence-root","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--expected-official-head",required=True)
    p.add_argument("--source-run",type=int,required=True)
    p.add_argument("--source-artifact",type=int,required=True)
    a=p.parse_args()
    result=build_release_bundle(a.code_root,a.proof_baseline_root,a.official_root,a.candidate_root,
                                a.evidence_root,a.output,a.expected_official_head,a.source_run,a.source_artifact)
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
