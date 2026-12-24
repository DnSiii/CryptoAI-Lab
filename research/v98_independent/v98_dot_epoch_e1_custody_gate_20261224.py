"""V98-only production custody firewall. Metadata and signatures ONLY.

No network, market-file paths, data download, replay, final opener or trade.
Production trust anchors are intentionally absent. Synthetic test helpers do
not authorize a production release. Caller-supplied fingerprints never become
production trust anchors.
"""
from __future__ import annotations
import calendar
import hashlib
import json
import math
import subprocess
import tempfile
from datetime import datetime,timezone,timedelta
from pathlib import Path

PIN_PROTOCOL="fd03102da99f86bda7f891c04317ddee17b69ce7f10a5f0f0750c11a9512db5c"
APPROVED_TRUST=None  # Only separately authorized, reviewed and frozen trust anchors can change this.
ASSETS=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCALES=("1x","2x","4x","8x","12x")
C27_BOUNDARY="2026-01-01T00:00:00Z"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=False).encode("utf-8")

def strict_load(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d: raise ValueError("CUSTODY_DUPLICATE_JSON_KEY")
            d[k]=v
        return d
    def invalid(_): raise ValueError("CUSTODY_NONFINITE_JSON")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)

def utc(x):
    if not isinstance(x,str) or not x.endswith("Z"):
        raise ValueError("CUSTODY_EXPLICIT_UTC")
    t=datetime.fromisoformat(x[:-1]+"+00:00")
    if t.utcoffset()!=timedelta(0): raise ValueError("CUSTODY_UTC")
    return t

def hexstr(v,length):
    return isinstance(v,str) and len(v)==length and all(c in "0123456789abcdef" for c in v)

def finite(x):
    return type(x) in (int,float) and math.isfinite(x)
def nonnegative(x): return finite(x) and x>=0
def positive(x): return finite(x) and x>0
def req(test,why):
    if not test: raise ValueError("CUSTODY_"+why)

def disposition_c27(protocol,start_utc,end_utc):
    """Existing C27 cannot be validated from its original carry, even if hashes bind."""
    start,end=utc(start_utc),utc(end_utc)
    req(end>start,"WINDOW_ORDER")
    carry=utc(protocol["c27_disposition"]["carry_open_utc"])
    if start<carry:
        reason="BEFORE_FROZEN_TRAINING_CUTOFF"
    else:
        # No direct scoring or unscored bridging through a consumed/reserved period.
        intervals=protocol["forbidden_windows"]
        blockers=[d["reason"] for d in intervals
                  if max(carry,utc(d["start_utc"]))<min(end,utc(d["end_utc"]))]
        reason=("CONTINUOUS_CARRY_CROSSES_CONSUMED_OR_RESERVED_WINDOW" if blockers
                else "NO_APPROVED_CONTIGUOUS_VALIDATION_CONTRACT")
    return {"candidate":"C27","status":"BLOCKED_NOT_VALIDATED","reason":reason,
            "carry_open_utc":C27_BOUNDARY,"future_market_read":False,
            "economic_replay_allowed":False,"promotion_eligible":False}


C27_EXPECTED_CARRIES={
    "1x":"d04974233e5ffcd7bd02d7f066ae334fdcbf1a9afd80ab0385f186d33d135a85",
    "2x":"4929795df61116fd74f2d3701e944dc621eb8f34a4f3c6a6c7fca415bedf26fb",
    "4x":"45ebd09a40bbb2d8c628b1b932b3f9f27d30a19421c4360b5b73699020b004b1",
    "8x":"07b73ae0f5facf7973a373c3c3f4caef239c838afbfa5fc27836b46bfa54a3a5",
    "12x":"46abc5af72c09d0ebde46606d76e1843b5ef94d9d83eb26b1d6051f125099cae"}
C27_CARRY_ARTIFACT_SHA256="079fcee7c635a5bfeb3f866c88921fd037c5748372acc16f64c6f0655d605a50"
C27_AUDIT_RECEIPT_SHA256="49c1116c21231a18ebe20910918041e72903feccb14e06cc77f5e05a9e514fe8"

def verify_c27_carry_manifest_metadata(manifest,artifact_digest,protocol):
    """Bind only metadata to the exact prior successful V98 training-export proof.

    A caller claiming an artifact digest is not a download verification. This
    corroborates receipt identity but can NEVER open validation; the previous
    CI verified the artifacts separately, and the forbidden-window gate remains.
    """
    req(artifact_digest==C27_CARRY_ARTIFACT_SHA256 and
        manifest.get("status")=="FIVE_TRAINING_CARRIES_RECONCILED_NOT_VALIDATION" and
        manifest.get("absolute_index")==27048 and type(manifest["absolute_index"])==int and
        manifest.get("opening_boundary_utc")==C27_BOUNDARY and manifest.get("holdout_accessed") is False and
        manifest.get("promotion_eligible") is False and
        manifest.get("audit_receipt_sha256")==C27_AUDIT_RECEIPT_SHA256 and
        manifest.get("price_manifest_sha256")==protocol["clean_training"]["price_manifest_sha256"] and
        manifest.get("funding_manifest_sha256")==protocol["clean_training"]["funding_manifest_sha256"],
        "C27_TRAINING_CARRY_IDENTITY")
    records=manifest.get("scenarios",{})
    req(set(records)==set(SCALES),"C27_MISSING_CARRY")
    for scale,pin in C27_EXPECTED_CARRIES.items():
        req(records[scale].get("sha256")==pin and records[scale].get("path")==scale+"_checkpoint.json",
            "C27_SWAPPED_OR_WRONG_CARRY_"+scale)
    return {"status":"TRAINING_CARRY_METADATA_MATCH_ONLY","artifact_id":17784823446,
            "carry_open_utc":C27_BOUNDARY,"absolute_index":27048,
            "scenario_checkpoint_sha256":dict(C27_EXPECTED_CARRIES),"future_market_read":False,
            "economic_replay_allowed":False,"promotion_eligible":False}

def _verify_sig(payload,key_pem,signature,expected_key_hash):
    req(hexstr(expected_key_hash,64) and sha(key_pem)==expected_key_hash,"UNAPPROVED_SIGNER_KEY")
    req(isinstance(signature,bytes) and len(signature)==64,"ED25519_SIGNATURE_LENGTH")
    # Public-key identity and algorithm are bound; no symmetric self-selected token.
    with tempfile.TemporaryDirectory(prefix="v98_custody_metadata_") as d:
        root=Path(d); key=root/"key.pem"; msg=root/"message.json"; sig=root/"signature.bin"
        key.write_bytes(key_pem); msg.write_bytes(canonical(payload)); sig.write_bytes(signature)
        info=subprocess.run(["openssl","pkey","-pubin","-in",str(key),"-text","-noout"],capture_output=True,timeout=10)
        req(info.returncode==0 and b"ED25519 Public-Key" in info.stdout,"UNAPPROVED_KEY_TYPE")
        p=subprocess.run(["openssl","pkeyutl","-verify","-pubin","-inkey",str(key),
                          "-rawin","-in",str(msg),"-sigfile",str(sig)],capture_output=True,timeout=10)
        req(p.returncode==0,"BAD_SIGNATURE")

def _month_bounds(m):
    year,month=map(int,m.split("-"))
    lo=datetime(year,month,1,tzinfo=timezone.utc)
    hi=datetime(year+(month==12),(month%12)+1,1,tzinfo=timezone.utc)
    return lo,hi

def _archive_receipts(custody,protocol):
    """Verify complete signed metadata, NOT provider bytes or event observations."""
    months=("2027-01","2027-02","2027-03")
    expected={(a,k,m) for a in ASSETS for k in ("price","funding") for m in months}
    rows=custody.get("archive_receipts")
    req(isinstance(rows,list) and len(rows)==len(expected),"ARCHIVE_COUNT")
    seen=set(); raw_hashes=set()
    for x in rows:
        a,k,m=x.get("asset"),x.get("kind"),x.get("month")
        key=(a,k,m)
        req(key in expected and key not in seen,"ARCHIVE_OUTSIDE_WINDOW_OR_DUPLICATE")
        seen.add(key)
        if k=="price":
            name=f"{a}-1h-{m}.zip"
            url=f"https://data.binance.vision/data/futures/um/monthly/klines/{a}/1h/{name}"
        else:
            name=f"{a}-fundingRate-{m}.zip"
            url=f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{a}/{name}"
        req(x.get("url")==url and x.get("checksum_url")==url+".CHECKSUM","PROVIDER_URL")
        raw=x.get("archive_sha256")
        req(hexstr(raw,64) and raw not in raw_hashes and hexstr(x.get("checksum_receipt_sha256"),64)
            and x.get("provider_checksum_verified") is True,"ARCHIVE_PROVENANCE")
        raw_hashes.add(raw)
        lo,hi=_month_bounds(m)
        first,last=utc(x["first_utc"]),utc(x["last_utc"])
        n=x.get("rows")
        req(type(n)==int and n>0 and lo<=first<=last<hi,"ARCHIVE_CLOCK")
        if k=="price":
            req(n==int((hi-lo).total_seconds()/3600) and first==lo and last==hi-timedelta(hours=1)
                and x.get("exact_contiguous_hours") is True,"PRICE_COVERAGE")
        else:
            # A signed independent native-schedule proof must cover every expected
            # event, including changes, not just maximum observed time gaps.
            req(hexstr(x.get("native_schedule_receipt_sha256"),64) and
                hexstr(x.get("settlement_events_sha256"),64) and
                x.get("complete_native_schedule") is True and
                x.get("expected_events")==n and type(x["expected_events"])==int and
                finite(x.get("max_event_gap_hours")) and 0<x["max_event_gap_hours"]<=24
                and first-lo<=timedelta(hours=24) and hi-last<=timedelta(hours=24)
                and x.get("boundary_event_reconciled") is True,"NATIVE_FUNDING_COVERAGE")
    req(seen==expected,"ARCHIVE_COVERAGE")

def _metric_cell(x,hours,*,scale,base_pf,base_days,overall,regime_gate):
    req(isinstance(x,dict),"METRIC_CELL")
    # Calendar-day denominators and exact coverage are explicit (not activated-day win rate).
    days=hours//24
    req(type(x.get("hours"))==int and x["hours"]==hours and
        type(x.get("calendar_days"))==int and x["calendar_days"]==days and
        type(x.get("positive_days"))==int and 0<=x["positive_days"]<=days,"METRIC_COVERAGE")
    for name in ("return","compounded_cagr","max_drawdown","daily_pf","daily_payoff",
                 "daily_win_rate_including_flat","turnover","fees","native_funding",
                 "p01","p05","worst_day","concentration_hhi","max_asset_abs_weight",
                 "max_gross","initial_equity","final_equity"):
        req(finite(x.get(name)),"METRIC_NONFINITE_"+name.upper())
    req(positive(x["initial_equity"]) and positive(x["final_equity"]) and
        math.isclose(x["final_equity"]/x["initial_equity"]-1,x["return"],rel_tol=1e-9,abs_tol=1e-10),
        "METRIC_CAPITAL_RECONCILIATION")
    expected_cagr=(x["final_equity"]/x["initial_equity"])**(365.2425/days)-1
    req(math.isclose(x["compounded_cagr"],expected_cagr,rel_tol=1e-9,abs_tol=1e-10),"METRIC_CAGR_RECONCILIATION")
    req(x["ruin"] is False and x.get("hard_cap_breaches")==0 and type(x["hard_cap_breaches"])==int
        and x.get("unaudited_rows")==0 and type(x["unaudited_rows"])==int,"METRIC_RISK_OR_AUDIT")
    req(0<=x["max_drawdown"]<=.35 and 0<=x["max_gross"]<=1+1e-10 and
        0<=x["max_asset_abs_weight"]<=.4+1e-10 and 0<=x["concentration_hhi"]<=1,
        "METRIC_DRAWDOWN_EXPOSURE")
    req(0<=x["daily_win_rate_including_flat"]<=1 and
        math.isclose(x["daily_win_rate_including_flat"],x["positive_days"]/days,abs_tol=1e-10)
        and x["daily_pf"]>=0 and x["daily_payoff"]>=0 and nonnegative(x["turnover"]) and
        nonnegative(x["fees"]) and -1<x["worst_day"]<=x["p01"]<=x["p05"],"METRIC_DIAGNOSTIC")
    req(x["return"]>0 if overall or scale in ("1x","2x","4x") else x["return"]>-1,
        "METRIC_NONPOSITIVE_RETURN")
    if overall: req(x["turnover"]>1e-12,"METRIC_NO_TRADES")
    if scale=="1x":
        req(x["daily_pf"]>base_pf and x["positive_days"]/days>base_days,"METRIC_BASE_PF_OR_POSITIVE_DAYS")
    elif scale in ("2x","4x"):
        req(x["daily_pf"]>1,"METRIC_SEVERE_PF")
    reports=x.get("regime_reports")
    req(isinstance(reports,dict) and set(reports)=={"BULL","BEAR","SIDEWAYS"},"METRIC_REGIME_REPORT")
    n=0
    for v in reports.values():
        req(type(v.get("hours"))==int and v["hours"]>=0 and finite(v.get("return"))
            and v["return"]>-1,"METRIC_REGIME_SHAPE")
        n+=v["hours"]
        if regime_gate and scale=="4x":
            req(v["hours"]>=168 and v["return"]>0,"METRIC_UNDERCOVERED_OR_NEGATIVE_REGIME")
    req(n==hours,"METRIC_REGIME_HOURS")
    regime_factor=math.prod(1+v["return"] for v in reports.values())
    req(math.isclose(regime_factor,1+x["return"],rel_tol=1e-9,abs_tol=1e-10),"METRIC_REGIME_RETURN_RECONCILIATION")

def check_economic_gate(metrics,protocol,kind):
    """Pure signed-summary gate; this does not itself reproduce market economics."""
    if kind=="training":
        p=protocol["clean_training"]; start=p["score_start_utc"]; end=p["end_utc"]; boundaries=p["folds"]
    elif kind=="validation":
        p=protocol["next_epoch"]["validation"]; start=p["start_utc"]; end=p["end_utc"]; boundaries=p["folds"]
    elif kind=="final":
        p=protocol["next_epoch"]["final_holdout"]; start=p["start_utc"]; end=p["end_utc"]; boundaries=[]
    else: raise ValueError("CUSTODY_UNKNOWN_METRIC_STAGE")
    req(metrics.get("stage")==kind and metrics.get("start_utc")==start and metrics.get("end_utc")==end
        and metrics.get("no_fitting_or_retune") is True and metrics.get("deterministic_ledger_replay") is True and
        metrics.get("native_source_reconciled") is True and metrics.get("independent_audit") is True,
        "METRIC_SCOPE_OR_ATTESTATION")
    req(hexstr(metrics.get("ledger_receipt_sha256"),64) and hexstr(metrics.get("native_source_receipt_sha256"),64),
        "METRIC_MISSING_RECEIPTS")
    scenarios=metrics.get("overall",{})
    folds=metrics.get("folds",[])
    req(set(scenarios)==set(SCALES) and isinstance(folds,list) and len(folds)==len(boundaries),"METRIC_COST_OR_FOLDS")
    hours=int((utc(end)-utc(start)).total_seconds()/3600)
    for k in SCALES:
        x=scenarios[k]
        _metric_cell(x,hours,scale=k,base_pf=1.02,base_days=.5,overall=True,regime_gate=kind!="final")
        if kind in ("training","validation"):
            req(math.isclose(x["initial_equity"],10000.,abs_tol=1e-10),"METRIC_INITIAL_CAPITAL")
    for i,(lo,hi) in enumerate(boundaries):
        f=folds[i]; req(f.get("start_utc")==lo and f.get("end_utc")==hi and set(f.get("scenarios",{}))==set(SCALES),"METRIC_FOLD_CLOCK")
        h=int((utc(hi)-utc(lo)).total_seconds()/3600)
        for k in SCALES:
            x=f["scenarios"][k]
            _metric_cell(x,h,scale=k,base_pf=1.,base_days=.5,overall=False,regime_gate=False)
            prior=scenarios[k]["initial_equity"] if i==0 else folds[i-1]["scenarios"][k]["final_equity"]
            req(math.isclose(x["initial_equity"],prior,rel_tol=1e-10),"METRIC_FOLD_EQUITY_LINK")
            if i==len(boundaries)-1:
                req(math.isclose(x["final_equity"],scenarios[k]["final_equity"],rel_tol=1e-10),"METRIC_TERMINAL_EQUITY_LINK")
    if folds:
        for k in SCALES:
            x=scenarios[k]
            pieces=[f["scenarios"][k] for f in folds]
            req(sum(v["positive_days"] for v in pieces)==x["positive_days"],"METRIC_FOLD_POSITIVE_DAYS_RECONCILIATION")
            for field in ("turnover","fees","native_funding"):
                req(math.isclose(sum(v[field] for v in pieces),x[field],rel_tol=1e-9,abs_tol=1e-10),"METRIC_FOLD_ACCOUNTING_"+field.upper())
            req(math.isclose(max(v["max_gross"] for v in pieces),x["max_gross"],rel_tol=1e-9) and
                math.isclose(max(v["max_asset_abs_weight"] for v in pieces),x["max_asset_abs_weight"],rel_tol=1e-9),
                "METRIC_FOLD_EXPOSURE_RECONCILIATION")
    return {"stage":kind,"economic_gate_pass":True,"promotion_eligible":False,
            "summary_sha256":sha(canonical(metrics)),"scope":"SIGNED_SUMMARY_GATE_ONLY_NOT_REPLAY"}

def _verify_epoch_metadata(raw_protocol,custody,reviewer,keys,sigs,trust,now):
    """Private pure gate; tests inject synthetic keys/time. Production wrapper pins trust."""
    req(sha(raw_protocol)==PIN_PROTOCOL,"PROTOCOL_DIGEST")
    protocol=strict_load(raw_protocol)
    req(isinstance(trust,dict) and trust.get("protocol_sha256")==PIN_PROTOCOL
        and bool(trust.get("approval_reference")),"NO_APPROVED_TRUST")
    ch,rh=trust.get("custodian_key_sha256"),trust.get("reviewer_key_sha256")
    req(hexstr(ch,64) and hexstr(rh,64) and ch!=rh,"SIGNERS_NOT_INDEPENDENT")
    _verify_sig(custody,keys["custodian"],sigs["custodian"],ch)
    _verify_sig(reviewer,keys["reviewer"],sigs["reviewer"],rh)
    e=protocol["next_epoch"]; val=e["validation"]
    req(custody.get("schema")=="V98_E1_CUSTODY_V1" and custody.get("protocol_sha256")==PIN_PROTOCOL
        and custody.get("candidate_id")==e["candidate_id"] and custody.get("stage")=="validation"
        and custody.get("raw_start_utc")==e["warmup"]["start_utc"] and
        custody.get("raw_end_utc")==val["end_utc"] and
        custody.get("score_start_utc")==val["start_utc"] and custody.get("score_end_utc")==val["end_utc"],
        "CUSTODY_WINDOW")
    for k in ("no_prior_candidate_access","no_final_holdout_data","no_forbidden_window_data","sealed_provider_bundle","no_imputation","complete_native_funding"):
        req(custody.get(k) is True,"MISSING_CUSTODY_ATTESTATION_"+k.upper())
    req(hexstr(custody.get("sealed_bundle_sha256"),64) and hexstr(custody.get("canonical_manifest_sha256"),64),"BUNDLE_BINDING")
    req(utc(val["end_utc"])<=utc(custody["acquired_utc"])<=now,"WINDOW_NOT_ELAPSED_OR_CUSTODY_TIME")
    _archive_receipts(custody,protocol)
    req(reviewer.get("schema")=="V98_E1_REVIEW_V1" and reviewer.get("protocol_sha256")==PIN_PROTOCOL and
        reviewer.get("custody_receipt_sha256")==sha(canonical(custody)) and
        reviewer.get("approval_reference")==trust["approval_reference"] and
        reviewer.get("candidate_id")==e["candidate_id"] and
        reviewer.get("stage")=="validation_admission","REVIEW_BINDING")
    for k in ("independent_of_candidate_selection","actual_freeze_verified","distinct_architecture_verified","no_prior_future_market_access","no_external_benchmark_access","source_metadata_reviewed","no_reserved_window_query","warmup_cash_only"):
        req(reviewer.get(k) is True,"MISSING_REVIEW_ATTESTATION_"+k.upper())
    req(utc(reviewer["locked_utc"])<utc(e["candidate_lock_deadline_utc"]) and
        utc(reviewer["training_audited_utc"])<=utc(reviewer["locked_utc"]) and
        utc(custody["acquired_utc"])<=utc(reviewer["reviewed_utc"])<=now,"LOCK_OR_REVIEW_CLOCK")
    req(hexstr(reviewer.get("candidate_commit"),40) and hexstr(reviewer.get("frozen_code_sha256"),64) and
        hexstr(reviewer.get("architecture_sha256"),64) and hexstr(reviewer.get("freeze_proof_sha256"),64)
        and custody.get("candidate_commit")==reviewer["candidate_commit"],"FREEZE_IDENTITY")
    req(type(reviewer.get("max_lookback_hours"))==int and 1<=reviewer["max_lookback_hours"]<=e["max_lookback_hours"],"LOOKBACK_LIMIT")
    req(reviewer.get("initial_equity_usd")==10000 and reviewer.get("initial_positions")=={a:0 for a in ASSETS}
        and reviewer.get("initial_pending_orders")==[] and reviewer.get("uses_c27_carry") is False,"FRESH_EPOCH_STATE")
    training=reviewer.get("training_metrics",{})
    req(training.get("price_manifest_sha256")==protocol["clean_training"]["price_manifest_sha256"]
        and training.get("funding_manifest_sha256")==protocol["clean_training"]["funding_manifest_sha256"]
        and reviewer.get("training_summary_sha256")==sha(canonical(training))
        and training.get("candidate_commit")==reviewer["candidate_commit"],"TRAINING_RECEIPT_BINDING")
    result=check_economic_gate(training,protocol,"training")
    return {"status":"CUSTODY_METADATA_ADMISSION_ONLY","candidate_commit":reviewer["candidate_commit"],
            "protocol_sha256":PIN_PROTOCOL,"training_gate":result,
            "sealed_bundle_sha256":custody["sealed_bundle_sha256"],"future_market_read":False,
            "final_holdout_allowed":False,"economic_replay_executed":False,"promotion_eligible":False,
            "next_required":"Separate reviewed validation runner must independently verify bundle bytes, source hashes, native schedule and full causal ledger before scoring the exact validation window."}

def production_check(raw_protocol,candidate_id,requested_start_utc,requested_end_utc,*,custody=None,reviewer=None,keys=None,sigs=None,carry_manifest=None,carry_artifact_digest=None):
    """Only production entry point; no caller override of trust anchors or current clock."""
    req(sha(raw_protocol)==PIN_PROTOCOL,"PROTOCOL_DIGEST")
    protocol=strict_load(raw_protocol)
    if candidate_id=="C27":
        result=disposition_c27(protocol,requested_start_utc,requested_end_utc)
        if carry_manifest is not None:
            result["training_carry_binding"]=verify_c27_carry_manifest_metadata(carry_manifest,carry_artifact_digest,protocol)
        return result
    req(candidate_id==protocol["next_epoch"]["candidate_id"] and
        requested_start_utc==protocol["next_epoch"]["validation"]["start_utc"] and
        requested_end_utc==protocol["next_epoch"]["validation"]["end_utc"],"REQUESTED_WINDOW")
    if APPROVED_TRUST is None:
        return {"status":"DENIED_NO_APPROVED_INDEPENDENT_TRUST_ANCHORS",
                "future_market_read":False,"economic_replay_allowed":False,"promotion_eligible":False}
    return _verify_epoch_metadata(raw_protocol,custody,reviewer,keys,sigs,APPROVED_TRUST,datetime.now(timezone.utc))
