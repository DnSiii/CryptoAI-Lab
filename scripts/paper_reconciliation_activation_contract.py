"""Reviewable activation/rollback transaction contract; no filesystem or Git writes.

The caller must have explicit owner authorization for first activation or
reactivation after suspension, and handle any actual worktree/commit/push.
This pure contract returns the two final documents only for a currently fresh,
fully validated review bundle whose official canonical baseline remains exact.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from paper_reconciled_dashboard_input import load_verified_bundle
from stage_paper_recovery_projection import ALL_TRACKS,ENGINES,DATA,ORIGINAL_VERIFIER_BLOBS,FROZEN_CONFIG_BLOBS
from verify_published_paper_history import verify

POINTER="reports/reconciled-v1/active.json"
HEARTBEAT="reports/paper_runtime_status.json"
ACTIVE_DIR="reports/reconciled-v1/active"


def sha(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
def jbytes(value:dict)->bytes:return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()


def activation_documents(bundle: Path, official: Path, *,
                         approval_mode: str, approval_run_id: str, now: datetime,
                         allow_automatic_continuation: bool = False) -> dict[str,bytes]:
    """Return proposed exact pointer and heartbeat bytes after authorization, without writing."""
    if approval_mode not in {"MANUAL_OWNER_AUTHORIZED_ACTIVATION","EXISTING_ACTIVE_RELEASE_CONTINUATION"}:
        raise RuntimeError("explicit owner-authorized activation or verified active continuation is required")
    if not approval_run_id or not approval_run_id.isdigit():
        raise RuntimeError("record public workflow run ID for activation")
    review=json.loads((bundle/"release_bundle_review_manifest.json").read_text())
    if review.get("status")!="REVIEW_ONLY_RELEASE_BUNDLE_NOT_PUBLISHED" or review.get("strict_candidate_gate_passed") is not True:
        raise RuntimeError("unverified review bundle")
    if not review.get("no_pointer_or_heartbeat_in_proposed_tree"):
        raise RuntimeError("review tree contains an active document")
    tree=bundle/"proposed-tree"
    if (tree/POINTER).exists() or (tree/HEARTBEAT).exists():
        raise RuntimeError("review tree contains pointer or heartbeat")
    gate_bytes=(bundle/"candidate_gate.json").read_bytes()
    pointer_bytes=(bundle/"proposed_active_pointer.json").read_bytes()
    heartbeat_bytes=(bundle/"proposed_heartbeat.json").read_bytes()
    rollback_bytes=(bundle/"proposed_rollback.json").read_bytes()
    for raw,name in ((gate_bytes,"candidate_gate_sha256"),(pointer_bytes,"pointer_proposal_sha256"),(heartbeat_bytes,"heartbeat_proposal_sha256"),(rollback_bytes,"rollback_proposal_sha256")):
        if sha(raw)!=review[name]:
            raise RuntimeError(f"review proposal hash mismatch: {name}")
    gate=json.loads(gate_bytes)
    if not (gate.get("candidate_gate_passed") and gate.get("official_candidate_checks_passed")
            and gate.get("published_history_preserved") and gate.get("complete_historical_notional_integrity")
            and gate.get("unresolved_historical_raw_count")==0 and gate.get("historical_patch_rows")==2006
            and gate.get("unchanged_verifier_blobs")==ORIGINAL_VERIFIER_BLOBS
            and gate.get("unchanged_frozen_config_blobs")==FROZEN_CONFIG_BLOBS):
        raise RuntimeError("candidate gate not fully verified")
    cutoff=review["preflight"]["candidate_through"]
    latest=now.astimezone(timezone.utc).replace(minute=0,second=0,microsecond=0)-timedelta(hours=1)
    if datetime.fromisoformat(cutoff)!=latest or gate["candidate_through"]!=cutoff:
        raise RuntimeError("review has crossed a newer UTC market close; revalidate latest artifact before any apply")
    expected_files=set(DATA)|{f"{ACTIVE_DIR}/manifest.json"}|{f"{ACTIVE_DIR}/sidecars/{v}_historical_notional_correction_sidecar.json" for v in ENGINES}|{f"{ACTIVE_DIR}/views/paper_{v}_ledger.json" for v in ENGINES}
    actual={str(f.relative_to(tree)):sha(f.read_bytes()) for f in tree.rglob("*") if f.is_file()}
    if actual!=review["proposed_file_sha256"] or set(actual)!=expected_files:
        raise RuntimeError("release file allowlist or content hashes differ from verified review")
    # Current official raw ledgers may be fetched at a newer dashboard-only Git
    # commit; their exact bytes and prefix must still match the reviewed baseline.
    for v in ALL_TRACKS:
        path=f"reports/paper_{v}_ledger.json"
        old=(official/path).read_bytes();new=(tree/path).read_bytes()
        if sha(old)!=review["preflight"]["official_baseline_sha256"][v]:
            raise RuntimeError(f"official canonical baseline advanced or changed: {v}")
        verify(json.loads(old),json.loads(new))
    official_pointer=official/POINTER
    rollback=json.loads(rollback_bytes)
    if (official_pointer.is_file()!=rollback["prior_active_pointer_present"]
            or (official_pointer.is_file() and sha(official_pointer.read_bytes())!=rollback["prior_active_pointer_sha256"])):
        raise RuntimeError("active pointer changed during review; do not override a newer activation or suspension")
    prior=json.loads(official_pointer.read_text()) if official_pointer.is_file() else {}
    if approval_mode=="EXISTING_ACTIVE_RELEASE_CONTINUATION":
        if load_verified_bundle(official/"reports") is None or prior.get("automatic_continuation_owner_authorized") is not True:
            raise RuntimeError("automatic continuation requires a verified active release with ongoing owner authorization")
        allow_automatic_continuation=True
    elif official_pointer.exists():
        status=prior.get("status")
        if status=="ACTIVE":
            load_verified_bundle(official/"reports")
        elif status!="SUSPENDED":
            raise RuntimeError("existing pointer is invalid; cannot activate blindly")
    pointer=json.loads(pointer_bytes);proposal=json.loads(heartbeat_bytes)
    if pointer.get("status")!="PROPOSED_NOT_ACTIVE" or proposal.get("status")!="PROPOSED_NOT_PUBLISHED":
        raise RuntimeError("review proposal is not inactive")
    manifest_raw=(tree/pointer["manifest_path"]).read_bytes()
    manifest=json.loads(manifest_raw)
    if (sha(manifest_raw)!=pointer["manifest_sha256"] or manifest["release_id"]!=pointer["release_id"]
            or manifest["candidate_through"]!=cutoff or proposal["reconciliation_release_id"]!=pointer["release_id"]):
        raise RuntimeError("release manifest/proposal binding differs")
    pointer.update(status="ACTIVE",activation_mode=approval_mode,activation_workflow_run_id=approval_run_id,
                   activated_at_utc=now.astimezone(timezone.utc).isoformat(),
                   automatic_continuation_owner_authorized=allow_automatic_continuation is True,
                   note="Verified reconciled paper read view. Canonical original history remains append only.")
    heartbeat={"schema_version":1,"status":"completed",
               "heartbeat_at_utc":now.astimezone(timezone.utc).isoformat(),
               "workflow_run_id":approval_run_id,"workflow_run_attempt":"1",
               "latest_official_timestamps":proposal["latest_candidate_timestamps"],
               "reconciliation_release_id":pointer["release_id"],
               "reconciliation_manifest_sha256":pointer["manifest_sha256"],
               "note":"Paper-only status; retrospective gap data remains retrospective. No real orders."}
    return {POINTER:jbytes(pointer),HEARTBEAT:jbytes(heartbeat)}


def suspension_document(active: dict, *, reason: str, owner_authorized: bool, workflow_run_id: str) -> bytes:
    """Return new SUSPENDED pointer bytes after explicit authorization; never revert paper history."""
    if owner_authorized is not True or not reason.strip() or not workflow_run_id.isdigit():
        raise RuntimeError("rollback requires explicit owner authorization and a recorded workflow run")
    if active.get("status")!="ACTIVE":
        raise RuntimeError("only an existing active pointer can be suspended")
    p=dict(active,status="SUSPENDED",suspension_reason=reason,
           suspension_workflow_run_id=workflow_run_id,
           note="Stop reconciled dashboard activation; retain all canonical ledger and heartbeat history.")
    return jbytes(p)
