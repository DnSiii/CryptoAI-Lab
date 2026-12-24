"""Review-only simulated activation/rollback and release-tree integrity test."""
from __future__ import annotations
import argparse,copy,hashlib,json,shutil,tempfile
from pathlib import Path
from paper_reconciled_dashboard_input import load_verified_bundle, reconciliation_metadata, _snapshot_bundle


def sha(raw):return hashlib.sha256(raw).hexdigest()


def fail_expected(fn):
    try:fn()
    except (RuntimeError,ValueError):return
    raise AssertionError("invalid reconciliation state accepted")


def main():
    p=argparse.ArgumentParser();p.add_argument("bundle",type=Path);a=p.parse_args()
    tree=a.bundle/"proposed-tree";review=json.loads((a.bundle/"release_bundle_review_manifest.json").read_text())
    assert review["status"]=="REVIEW_ONLY_RELEASE_BUNDLE_NOT_PUBLISHED"
    assert review["no_pointer_or_heartbeat_in_proposed_tree"]
    actual={str(x.relative_to(tree)):sha(x.read_bytes()) for x in tree.rglob("*") if x.is_file()}
    assert actual==review["proposed_file_sha256"]
    assert not (tree/"reports/reconciled-v1/active.json").exists()
    assert not (tree/"reports/paper_runtime_status.json").exists()
    with tempfile.TemporaryDirectory(prefix="simulated-reconciliation-pointer-never-published-") as folder:
        simulated=Path(folder)/"copy";shutil.copytree(tree,simulated)
        reports=simulated/"reports";pfile=reports/"reconciled-v1/active.json"
        # Test-only activation simulation. No official directory or Git ref is touched.
        pointer=json.loads((a.bundle/"proposed_active_pointer.json").read_text())
        assert pointer["status"]=="PROPOSED_NOT_ACTIVE"
        pfile.parent.mkdir(parents=True,exist_ok=True);pfile.write_text(json.dumps(pointer))
        fail_expected(lambda:load_verified_bundle(reports))
        pointer["status"]="ACTIVE"
        pfile.write_text(json.dumps(pointer))
        # Active pointer without official heartbeat is invalid.
        fail_expected(lambda:load_verified_bundle(reports))
        runtime={"status":"completed","reconciliation_release_id":pointer["release_id"],
                 "latest_official_timestamps":{v:pointer["candidate_through"] for v in ("v13","v14","v15","v16","v99")}}
        (reports/"paper_runtime_status.json").write_text(json.dumps(runtime))
        view=load_verified_bundle(reports)
        assert view["candidate_through"]==pointer["candidate_through"] and len(view["ledgers"])==8
        assert set(view["browser_views"])==set(view["ledgers"])
        _snapshot_bundle.cache_clear()
        metadata=reconciliation_metadata(reports,"a"*40)
        assert metadata["status"]=="ACTIVE_RECONCILED" and metadata["source_commit"]=="a"*40
        print("PASS simulated active release with all view hashes and immutable-commit metadata")
        # A rollback only suspends the reader. It never modifies any raw ledger.
        pointer["status"]="SUSPENDED";pfile.write_text(json.dumps(pointer))
        fail_expected(lambda:load_verified_bundle(reports))
        print("PASS simulated rollback pointer suspends new dashboard builds")
        pointer["status"]="ACTIVE";pfile.write_text(json.dumps(pointer))
        raw=reports/"paper_v13_ledger.json";original=raw.read_bytes();raw.write_bytes(original+b" ")
        fail_expected(lambda:load_verified_bundle(reports));raw.write_bytes(original)
        invalid=reports/"reconciled-v1/active/views/paper_v14_ledger.json"
        original=invalid.read_bytes();invalid.write_bytes(original+b" ")
        fail_expected(lambda:load_verified_bundle(reports));invalid.write_bytes(original)
        pfile.unlink()
        fail_expected(lambda:load_verified_bundle(reports))
        print("PASS simulated tampered canonical/verified view and missing active pointer reject")
    assert {str(x.relative_to(tree)):sha(x.read_bytes()) for x in tree.rglob("*") if x.is_file()}==actual
    print("Review bundle remained byte-identical; no real pointer or heartbeat staged.")


if __name__=="__main__":main()
