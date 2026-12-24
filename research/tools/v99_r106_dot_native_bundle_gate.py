"""One same-run OKX prospective source bundle; no journal, PnL, or trades.

Integrates authentic raw price and contract metadata with public actual-rate,
quote and mark-window receipts. No receipts are appended to official histories.
"""
import argparse,hashlib,json
from datetime import timedelta
from pathlib import Path
from research.tools import v99_r106_okx_prospective_receipt as okx
from research.tools import v99_r106_receipt_append as market_store
from research.tools import v99_r106_terms_append as terms_store
from research.tools import v99_r106_atomic_source_pair as pair
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_dot_funding_mark_observation as marks

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def audit(root):
    base_market=root/"market"
    base_terms=root/"terms"
    bucket=pair.verify(base_market,base_terms)
    m=market_store.verify_source(base_market)
    t=terms_store.validate(base_terms)
    n=native.audit(root/"native")
    e=marks.audit(root/"native",root/"marks")
    if any(set(s)!=set(okx.INSTS) for s in (m["instruments"],t["contracts"],n["symbols"],e["symbols"])):
        raise ValueError("five native instrument universes disagree")
    times=[m["last_received_utc"],t["acquisition_last_utc"],
           n["source_capture_end_utc"],e["receipt_end_utc"]]
    parsed=[okx.as_utc(x) for x in times]
    if parsed!=sorted(parsed) or any(x.strftime("%Y-%m-%dT%H")!=bucket for x in parsed):
        raise ValueError("across-hour or nonmonotonic receipt bundle")
    first=okx.as_utc(m["first_received_utc"])
    if parsed[-1]-first>timedelta(seconds=180):raise ValueError("bundle receipt acquisition >180s")
    expected=okx.safe_eligibility(times[-1])
    eligibility=(m["earliest_candidate_decision_utc"],t["earliest_safe_decision_utc"],
                 n["first_eligible_utc"],e["earliest_future_decision_utc"])
    if any(okx.as_utc(x)!=okx.as_utc(expected) for x in eligibility):
        raise ValueError("bundle availability boundary mismatch")
    # Public realized funding rate must not be reclassified as an account
    # cash flow, exact mark, or authenticated execution. The gap in these
    # input types is explicit: never emit a financial event or journal here.
    for inst in okx.INSTS:
        if t["contracts"][inst]["funding_notice"]["settled_cashflow_authenticated"] is not False:
            raise ValueError("funding projection promoted")
        if n["symbols"][inst]["book_snapshot"]["executed_fill_authenticated"] is not False:
            raise ValueError("public orderbook promoted to fill")
        if e["symbols"][inst]["mark"]["exact_settlement_mark_authenticated"] is not False:
            raise ValueError("minute range promoted to exact mark")
    for manifest in (m,t,n,e):
        if manifest.get("economic_trials")!=0 or any(manifest.get(k) is not False for k in
             ("paper_publication_authorized","promotion_authorized","real_orders_enabled","holdout_accessed")):
            raise ValueError("unexpected financial authorization")
    # Hash all source manifests and raw originals in the bundle. Their
    # provenance is observed first-party HTTP, not independently exchange signed.
    files={}
    for directory in ("market","terms","native","marks"):
        for f in sorted((root/directory).iterdir()):
            if not f.is_file() or f.is_symlink():raise ValueError("non-original source path")
            files[directory+"/"+f.name]=digest(f)
    return dict(status="DATA_ONLY_SAME_RUN_NATIVE_SOURCE_BUNDLE",
                mode="DATA_ONLY",venue="OKX_NOT_BINANCE",
                capture_bucket_utc=bucket,capture_end_utc=times[-1],
                earliest_future_decision_utc=expected,
                latest_market_close_utc=next(iter({x["latest_confirmed_close_utc"] for x in m["instruments"].values()})),
                native_instruments=5,actual_public_rate_observations=sum(len(n["symbols"][i]["actual_rates"]) for i in okx.INSTS),
                public_funding_event_mark_minute_pairs=5,
                raw_manifest_file_hashes=files,source_pairs_consecutive_hours_proven=False,
                public_native_fee_tier_authenticated=False,position_funding_cashflows_authenticated=False,
                exact_settlement_mark_authenticated=False,executed_fills_authenticated=False,
                missing_economic_inputs=["TWO_CONSECUTIVE_INDEPENDENT_SOURCE_HOURS","ORIGINAL_NATIVE_FEE_TIER",
                                         "EXECUTABLE_POSITION_AND_EXECUTION_EVIDENCE",
                                         "EXACT_SETTLEMENT_MARK_AND_POSITION_CASHFLOW",
                                         "INDEPENDENT_NATIVE_ARCHITECTURE_NO_BINANCE_TRANSFER"],
                first_party_http_not_exchange_signed=True,new_financial_epoch_created=False,
                paper_publication_authorized=False,promotion_authorized=False,
                economic_trials=0,real_orders_enabled=False,holdout_accessed=False)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,required=True)
    arg=ap.parse_args()
    report=audit(arg.root)
    (arg.root/"bundle_manifest.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="raw_manifest_file_hashes"},sort_keys=True))
if __name__=="__main__":main()
