"""Read-only dashboard integration for an authorized reconciled paper pointer.

Absent pointer keeps pre-activation legacy behavior only if no active heartbeat
exists. Suspended, inconsistent or unverifiable pointers fail closed. A dashboard
payload binds operations to the exact restored Git commit, never a mutable
paper-results raw path once the reconciled view is active.
"""
from __future__ import annotations

import functools
import hashlib
import json
import re
from pathlib import Path

from render_reconciled_read_view import render, normalized_sha

ENGINES=("v13","v14","v15","v16")
ALL_TRACKS=(*ENGINES,"v99","core_comparison_v1","opportunity_v1","combined_v1")
POINTER="reconciled-v1/active.json"
MANIFEST="reports/reconciled-v1/active/manifest.json"
HEX40=re.compile(r"^[0-9a-f]{40}$")
HEX64=re.compile(r"^[0-9a-f]{64}$")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def report_path(reports: Path, rel: str) -> Path:
    if not rel.startswith("reports/"):
        raise RuntimeError("unexpected reconciled path")
    p=(reports/rel[len("reports/"):]).resolve()
    if not p.is_relative_to(reports.resolve()):
        raise RuntimeError("reconciled path escapes reports")
    return p


def load_verified_bundle(reports: Path) -> dict | None:
    pointer_file=reports/POINTER
    runtime_file=reports/"paper_runtime_status.json"
    runtime=json.loads(runtime_file.read_text()) if runtime_file.exists() else {}
    if not pointer_file.is_file():
        if runtime.get("reconciliation_release_id"):
            raise RuntimeError("active reconciliation heartbeat has no active pointer")
        return None
    pointer=json.loads(pointer_file.read_text())
    if pointer.get("status")=="SUSPENDED":
        raise RuntimeError("reconciled paper view suspended by rollback; do not publish mixed dashboard data")
    if pointer.get("schema_version")!=1 or pointer.get("status")!="ACTIVE":
        raise RuntimeError("paper reconciliation pointer is not an authorized ACTIVE pointer")
    if pointer.get("manifest_path")!=MANIFEST or not HEX64.fullmatch(pointer.get("manifest_sha256","")):
        raise RuntimeError("invalid reconciliation manifest identity")
    raw_manifest=report_path(reports,MANIFEST).read_bytes()
    if sha(raw_manifest)!=pointer["manifest_sha256"]:
        raise RuntimeError("reconciliation manifest hash mismatch")
    m=json.loads(raw_manifest)
    if (m.get("schema_version")!=1 or m.get("status")!="VERIFIED_RECONCILED_VIEW"
            or m.get("release_id")!=pointer.get("release_id")
            or m.get("candidate_through")!=pointer.get("candidate_through")
            or m.get("historical_patch_rows")!=2006 or m.get("unresolved_historical_raw_count")!=0
            or m.get("official_candidate_checks_passed") is not True
            or m.get("published_history_preserved") is not True):
        raise RuntimeError("manifest is not the complete verified release referenced by pointer")
    if runtime.get("reconciliation_release_id")!=m["release_id"]:
        raise RuntimeError("reconciled pointer and official heartbeat release ID differ")
    times=runtime.get("latest_official_timestamps",{})
    if set(times)!=set((*ENGINES,"v99")) or set(times.values())!={m["candidate_through"]}:
        raise RuntimeError("reconciled pointer and official heartbeat cutoff differ")
    raw={}
    if set(m["canonical_candidate_ledger_sha256"])!=set(ALL_TRACKS):
        raise RuntimeError("manifest does not bind all eight canonical tracks")
    for v in ALL_TRACKS:
        raw[v]=(reports/f"paper_{v}_ledger.json").read_bytes()
        if sha(raw[v])!=m["canonical_candidate_ledger_sha256"][v]:
            raise RuntimeError(f"canonical ledger hash differs from active reconciliation: {v}")
        ledger=json.loads(raw[v])
        if ledger.get("mode")!="PAPER_ONLY" or ledger.get("latest_data_timestamp")!=m["candidate_through"]:
            raise RuntimeError(f"canonical ledger cutoff or mode invalid: {v}")
    if set(m["views"])!=set(ENGINES):
        raise RuntimeError("manifest does not cover all four reconciled views")
    verified={}
    browser={}
    for v in ENGINES:
        meta=m["views"][v]
        if meta["view_path"]!=f"reports/reconciled-v1/active/views/paper_{v}_ledger.json":
            raise RuntimeError("unexpected reconciled view path")
        if meta["sidecar_path"]!=f"reports/reconciled-v1/active/sidecars/{v}_historical_notional_correction_sidecar.json":
            raise RuntimeError("unexpected reconciliation sidecar path")
        sidecar=report_path(reports,meta["sidecar_path"]).read_bytes()
        view=report_path(reports,meta["view_path"]).read_bytes()
        if sha(sidecar)!=meta["sidecar_sha256"] or sha(view)!=meta["view_file_sha256"]:
            raise RuntimeError(f"active reconciled artifact hash mismatch: {v}")
        verified[v]=render(raw[v],json.loads(sidecar))
        if (normalized_sha(verified[v])!=meta["view_normalized_sha256"]
                or json.loads(view)!=verified[v]):
            raise RuntimeError(f"published view differs from independently rendered sidecar: {v}")
        browser[v]={"path":meta["view_path"],"sha256":meta["view_file_sha256"]}
    for v in set(ALL_TRACKS)-set(ENGINES):
        verified[v]=json.loads(raw[v])
        browser[v]={"path":f"reports/paper_{v}_ledger.json","sha256":m["canonical_candidate_ledger_sha256"][v]}
    return {"release_id":m["release_id"],"candidate_through":m["candidate_through"],
            "manifest_sha256":pointer["manifest_sha256"],"ledgers":verified,"browser_views":browser}


@functools.lru_cache(maxsize=1)
def _snapshot_bundle(reports: Path) -> dict | None:
    # Dashboard invokes this only after restoring a single immutable source
    # commit to its disposable checkout. Tests use the uncached loader.
    return load_verified_bundle(reports)


def paper_ledger(reports: Path,engine: str) -> dict:
    bundle=_snapshot_bundle(reports.resolve())
    if bundle is not None:
        return bundle["ledgers"][engine]
    path=reports/f"paper_{engine}_ledger.json"
    return json.loads(path.read_text()) if path.exists() else {}


def reconciliation_metadata(reports: Path,source_commit: str | None) -> dict:
    bundle=_snapshot_bundle(reports.resolve())
    if bundle is None:
        return {"status":"LEGACY_NOT_RECONCILED"}
    if not source_commit or not HEX40.fullmatch(source_commit):
        raise RuntimeError("dashboard lacks immutable source paper-results commit identity")
    return {"status":"ACTIVE_RECONCILED","release_id":bundle["release_id"],
            "candidate_through":bundle["candidate_through"],"source_commit":source_commit,
            "manifest_sha256":bundle["manifest_sha256"],"views":bundle["browser_views"],
            "scope":"Historical order notional reconciliation only; paper simulation, not realized profit."}
