"""Export five independently checked C27 training snapshots only.
No future-data access; no source/validation/holdout attestation or promotion.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .v98_c27_independent_continuation_audit_20261224 import (
    ASSETS,SCALES,PIN_PRICE,PIN_FUND,N,PIN_CARRY,checkpoint_from_prefix,digest_state)
from .v98_phase243_training_reader import load,START_MS
from .v98_c27_authenticated_runner import replay
from .v98_c27_training_checkpoint import build_checkpoint

def export(prices,manifest,funding,receipt,out):
    p=Path(receipt)
    data=load(prices,manifest,funding)
    if data["hours"]!=N or data["holdout_accessed"] is not False or data["price_manifest_sha256"]!=PIN_PRICE or data["funding_manifest_sha256"]!=PIN_FUND:
        raise ValueError("EXPORT_SOURCE_NOT_PINNED")
    r=json.loads(p.read_bytes())
    if (r.get("status")!="C27_FIXED_TRAINING_AUDIT_NOT_VALIDATION" or r.get("holdout_accessed") is not False or
        r.get("promotion_eligible") is not False or r.get("price_manifest_sha256")!=PIN_PRICE or r.get("funding_manifest_sha256")!=PIN_FUND
        or set(r.get("scenarios",{}))!={f"{int(x)}x" for x in SCALES}):
        raise ValueError("EXPORT_TRAINING_AUDIT_INVALID")
    rates={a:{(t-START_MS)//3600000:v for t,v in data["funding"][a].items()} for a in ASSETS}
    files={}
    for scale in SCALES:
        key=f"{int(scale)}x"; audit=r["scenarios"][key]
        if audit["straight"]["checked_hours"]!=15048 or audit["straight"]["independent_accounting_reconciled"] is not True or [i["checked_hours"] for i in audit["two_processes"]]!=[6000,9048]:
            raise ValueError("EXPORT_INCOMPLETE_AUDIT")
        summary,full=replay(data["bars"],rates,scale)
        st=build_checkpoint(data["bars"],full)
        h=digest_state(st)
        if (h!=digest_state(checkpoint_from_prefix(data["bars"],full,N)) or
            h!=audit["checkpoint_sha256"] or h!=audit["straight"]["carry_sha256"] or
            h!=audit["two_processes"][-1]["carry_sha256"] or
            (key in PIN_CARRY and h!=PIN_CARRY[key]) or summary["final_equity"]!=audit["training_final_equity"]):
            raise ValueError("EXPORT_ATTESTATION_MISMATCH_"+key)
        files[key]=(json.dumps(st,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    root=Path(out).resolve()
    if "v98_independent" not in root.parts or root.exists():
        raise ValueError("EXPORT_OUTPUT_NAMESPACE_OR_EXISTS")
    root.mkdir(parents=True)
    result={"status":"FIVE_TRAINING_CARRIES_RECONCILED_NOT_VALIDATION",
            "holdout_accessed":False,"promotion_eligible":False,"absolute_index":N,
            "opening_boundary_utc":"2026-01-01T00:00:00Z",
            "audit_receipt_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
            "price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND,"scenarios":{}}
    for key,payload in files.items():
        dest=root/(key+"_checkpoint.json");dest.write_bytes(payload)
        result["scenarios"][key]={"path":dest.name,"sha256":hashlib.sha256(payload).hexdigest()}
    (root/"checkpoint_manifest.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","audit","output"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    if any("v98_independent" not in x.resolve().parts for x in (a.prices,a.manifest,a.funding,a.audit,a.output)):
        raise ValueError("EXPORT_NAMESPACE")
    print(json.dumps(export(a.prices,a.manifest,a.funding,a.audit,a.output),sort_keys=True))
