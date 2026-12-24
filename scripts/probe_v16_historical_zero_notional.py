"""Try to recover three missing V16 historical raw amounts by exact frozen replay.

Input canonical data must be reconstructed from authorized public archives, never
the current signal/engine or a new candidate. We truncate every input before
execution. If the entire archived decision and equity curves fail exact
reproduction, emit no raw amounts. Never change any published ledger.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import sys
import urllib.request
from pathlib import Path

import pandas as pd

BASE = "https://raw.githubusercontent.com/DnSiii/CryptoAI-Lab"
CASES = {
    "sept": {
        "source": "857a1cdbfa4db06e2fef22d00392eb5cec78c194",
        "previous": "e7f7135107dbbebc56e4671dffc296179c8df93f",
        "previous_blob": "a94a86e13ff48beeac3bf57280731a431c0b6c60",
        "state_blob": "43be3b4b498533b464195794b51632518eba2628",
        "published": "f7b833b5ab955e61ec44646cc08aa4c73825a279",
        "published_blob": "bf8200a93cde18948e76b9487d0017c42d9aac48",
        "sync_blob": "164f566550b9f9834c9113dbe0d6e807379fe517",
        "through": "2026-10-01T11:00:00+00:00",
        "runner": "paper_once_v16",
        "ledger_module": "paper_once_v13",
        "rows": [("2026-09-18T07:00:00+00:00", "UNIUSDT")],
    },
    "oct": {
        "source": "9771f35e9baa53d212b77458876ee3aa5f7071cc",
        "previous": "b4e07ddd9d770c56daf5565ba4f9c90eb469c606",
        "previous_blob": "724c4eddbe91c192785a923d303172dfea8eff6a",
        "state_blob": "1855aef52fc461e17d9f8d2e12e8933961074cb6",
        "published": "a2811af2ee08817156537cbf8d6ab131c928eab6",
        "published_blob": "010e4d08bb92819432f4688f99160fa8ff961b33",
        "sync_blob": "e89ccf3763fa407258ed924af491e5f53ba25896",
        "through": "2026-10-13T15:00:00+00:00",
        "runner": "paper_once_v16_incremental",
        "ledger_module": "paper_once_v13_incremental",
        "rows": [("2026-10-04T04:00:00+00:00", "BTCUSDT"),
                 ("2026-10-07T17:00:00+00:00", "ETHUSDT")],
    },
}


def blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def fetch(ref: str, path: str, expected_blob: str, archive_repo: Path | None = None) -> bytes:
    if archive_repo is not None:
        # Read exact Git objects from a repository containing the explicitly fetched
        # historical commits. Never substitute a newer branch or an approximate file.
        import subprocess
        raw=subprocess.check_output(["git","-C",str(archive_repo),"show",f"{ref}:{path}"])
    else:
        with urllib.request.urlopen(f"{BASE}/{ref}/{path}", timeout=45) as response:
            raw = response.read()
    if blob(raw) != expected_blob:
        raise RuntimeError(f"historical artifact hash mismatch: {ref} {path}")
    return raw


def write(root: Path, name: str, raw: bytes) -> None:
    out = root/name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)


def compare_exact(archived: dict, reproduced: dict) -> None:
    for key in ("candidate", "mode", "base_capital_brl", "paper_start_after_timestamp",
                "latest_data_timestamp", "opening_snapshot"):
        if archived[key] != reproduced[key]:
            raise RuntimeError(f"historical replay boundary diverges: {key}")
    for field in ("equity_curve", "decisions"):
        a, b = archived[field], reproduced[field]
        if len(a) != len(b):
            raise RuntimeError(f"historical replay {field} length differs: {len(a)} vs {len(b)}")
        for i,(left,right) in enumerate(zip(a,b)):
            if left != right:
                differing_keys = sorted(k for k in set(left)|set(right) if left.get(k)!=right.get(k))
                raise RuntimeError(f"historical replay {field} differs at {i} {left.get('timestamp')} keys={differing_keys}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=CASES)
    p.add_argument("--historical-code", type=Path, required=True)
    p.add_argument("--reconstructed-canonical", type=Path, required=True)
    p.add_argument("--expected-proof", type=Path, help="Require a second exact replay to match first observed evidence")
    p.add_argument("--archive-git-repo",type=Path,help="Read historical archive Git objects from a locally fetched checkout")
    args = p.parse_args()
    root=args.historical_code.resolve()
    source_data=args.reconstructed_canonical.resolve()
    if root == source_data or source_data.is_relative_to(root):
        raise RuntimeError("historical checkout and source dataset must be separate")
    c=CASES[args.case]
    expected = None
    if args.expected_proof:
        proof=json.loads(args.expected_proof.read_text())
        if proof.get("status") not in {"PENDING_REPEAT_EXACT_REPLAY","REPEATED_EXACT_REPLAY_CONFIRMED"}:
            raise RuntimeError("unexpected first replay receipt")
        expected = proof["cases"][args.case]
        for key, own_key in (("source","source"),("previous","previous"),("previous_blob","previous_blob"),
                             ("previous_state_blob","state_blob"),("published","published"),
                             ("published_blob","published_blob"),("sync_blob","sync_blob"),("through","through")):
            if expected[key]!=c[own_key]:
                raise RuntimeError(f"first replay provenance differs: {key}")
        import platform
        import importlib.metadata as metadata
        actual_runtime={"python":platform.python_version(), **{key:metadata.version(key) for key in ("numpy","pandas","pytz","tzdata")}}
        if expected["runtime"]!=actual_runtime:
            raise RuntimeError("historical dependency versions differ from the original successful replay")
    import subprocess
    if subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()!=c["source"]:
        raise RuntimeError("wrong historical source checkout")
    # Use historical frozen configuration and archive inputs only.
    old_raw=fetch(c["previous"],"reports/paper_v16_ledger.json",c["previous_blob"],args.archive_git_repo)
    old_state_raw=fetch(c["previous"],"state/paper_v16_state.json",c["state_blob"],args.archive_git_repo)
    final_raw=fetch(c["published"],"reports/paper_v16_ledger.json",c["published_blob"],args.archive_git_repo)
    sync_raw=fetch(c["published"],"reports/paper_data_sync_v13.json",c["sync_blob"],args.archive_git_repo)
    old, state, archived = json.loads(old_raw), json.loads(old_state_raw), json.loads(final_raw)
    write(root,"reports/published_baseline/paper_v16_ledger.json",old_raw)
    write(root,"reports/published_baseline/paper_v16_state.json",old_state_raw)
    write(root,"reports/paper_v16_ledger.json",old_raw)
    write(root,"state/paper_v16_state.json",old_state_raw)
    write(root,"reports/paper_data_sync_v13.json",sync_raw)

    cfgdir=root/"config"
    candidate=json.loads((cfgdir/"candidate_v16_experimental_balanced_relaxed.json").read_text())
    if candidate.get("real_orders") or candidate["mode"]!="PAPER_ONLY" or candidate["strict_research_gate"]!="REJECTED":
        raise RuntimeError("historical V16 real-order and research locks invalid")
    finalist=json.loads((cfgdir/candidate["frozen_core_config"]).read_text())
    base_config=json.loads((cfgdir/finalist["base_candidate_config"]).read_text())
    data_config=json.loads((cfgdir/base_config["data_config"]).read_text())
    through=pd.Timestamp(c["through"])
    dataset_receipts={}
    for symbol in data_config["symbols"]:
        for suffix in ("1h","funding"):
            name=f"{symbol}_{suffix}.csv"
            source=source_data/name
            frame=pd.read_csv(source,dtype=str,keep_default_na=False)
            timestamps=pd.to_datetime(frame["timestamp"],utc=True,format="mixed")
            frame=frame[timestamps<=through]
            dest=root/"data/canonical"/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            frame.to_csv(dest,index=False)
            dataset_receipts[name]=hashlib.sha256(dest.read_bytes()).hexdigest()
    print("Truncated input file count:",len(dataset_receipts),flush=True)
    dataset_manifest=hashlib.sha256(json.dumps(dataset_receipts,sort_keys=True).encode()).hexdigest()
    print("Truncated dataset manifest SHA256:",dataset_manifest,flush=True)
    if expected and (len(dataset_receipts)!=expected["dataset_file_count"] or dataset_manifest!=expected["dataset_manifest_sha256"]):
        raise RuntimeError("independent replay dataset manifest does not match the first proof")
    sys.path.insert(0,str(root/"scripts"));sys.path.insert(0,str(root/"src"))
    runner=importlib.import_module(c["runner"])
    ledger_module=importlib.import_module(c["ledger_module"])
    data,targets,result,diagnostics,quarantined=runner.build_v16(candidate)
    if data.close.index[-1]!=through:
        raise RuntimeError("historical execution dataset does not end at pinned cutoff")
    paper_start=pd.Timestamp(state["paper_start_after_timestamp"])
    if args.case=="oct":
        continuation=importlib.import_module("paper_continuation")
        result=continuation.continue_paper(data,targets,result,runner.LEDGER_PATH,state)
    replay=ledger_module.build_ledger(data,targets,result,paper_start,candidate["name"])
    compare_exact(archived,replay)
    # IMPORTANT: only after exact equality of the entire archived replay is established.
    norm_start = pd.Timestamp(old["latest_data_timestamp"]) if args.case=="oct" else paper_start
    base_eq=float(result.equity.loc[norm_start])
    factor=float(old["equity_curve"][-1]["capital_brl"])/float(old["base_capital_brl"]) if args.case=="oct" else 1.0
    candidates=[]
    for ts,symbol in c["rows"]:
        decision=next(d for d in archived["decisions"] if d["timestamp"]==ts)
        historical=next(a for a in decision["adjustments"] if a["symbol"]==symbol)
        if historical["order_value_brl"]!=0 or "order_value_brl_unrounded" in historical:
            raise RuntimeError("target missing-raw historical row changed")
        native=abs(float(result.asset_order_notional.loc[pd.Timestamp(ts),symbol]))
        segment=float(archived["base_capital_brl"])*native/base_eq
        actual=segment*factor
        legacy_display=round(round(segment,2)*factor,2) if args.case=="oct" else round(segment,2)
        if not math.isfinite(actual) or not 0<actual<0.005 or legacy_display!=0 or round(actual,2)!=0:
            raise RuntimeError("reproduced notional did not satisfy strict subcent gate")
        candidates.append({"timestamp":ts,"symbol":symbol,"candidate_raw_brl":actual,
                           "archived_display_brl":0,"source":c["source"],"original_publication":c["published"]})
    if expected:
        if (len(archived["equity_curve"])!=expected["equity_rows_verified"] or
                len(archived["decisions"])!=expected["decision_rows_verified"] or
                candidates!=expected["unrounded_candidates"]):
            raise RuntimeError("independent replay output differs from first proof")
        print("SECOND_EXACT_REPLAY_MATCHES_FIRST_PROVENANCE_AND_RAW", flush=True)
    print(json.dumps({"status":"EXACT_ARCHIVED_REPLAY_MATCH_CANDIDATE_ONLY",
                      "source":c["source"],"published":c["published"],
                      "dataset_manifest_sha256":dataset_manifest,
                      "dataset_file_count":len(dataset_receipts),
                      "matched_first_proof":expected is not None,
                      "equity_rows_verified":len(archived["equity_curve"]),
                      "decision_rows_verified":len(archived["decisions"]),
                      "unrounded_candidates":candidates},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
