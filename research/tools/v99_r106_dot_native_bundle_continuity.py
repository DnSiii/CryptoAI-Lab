"""Independent continuity of two original same-run DATA_ONLY bundles."""
import argparse,hashlib,json
from pathlib import Path
from datetime import timedelta
from research.tools import v99_r106_dot_native_bundle_gate as bundle
from research.tools import v99_r106_okx_multihour_continuity as candles
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_dot_funding_mark_observation as marks
from research.tools import v99_r106_okx_prospective_receipt as okx

def compare(previous,current,prior_run,current_run):
    if (not str(prior_run).isdigit() or not str(current_run).isdigit() or
            str(prior_run)==str(current_run)):
        raise ValueError("two distinct workflow runs required")
    a=bundle.audit(previous);b=bundle.audit(current)
    # Current and previous artifacts both carry their own closed first-party
    # source observations. The saved bundle manifest must be reproducible.
    for root,x in ((previous,a),(current,b)):
        if json.loads((root/"bundle_manifest.json").read_text())!=x:
            raise ValueError("raw bundle manifest mismatch")
    t0=okx.as_utc(a["capture_bucket_utc"]+":00:00+00:00")
    t1=okx.as_utc(b["capture_bucket_utc"]+":00:00+00:00")
    if t1-t0!=timedelta(hours=1):
        raise ValueError("capture hours not independently consecutive")
    if okx.as_utc(b["latest_market_close_utc"])-okx.as_utc(a["latest_market_close_utc"])!=timedelta(hours=1):
        raise ValueError("confirmed source candle did not advance exactly one hour")
    witness=candles.evaluate(candles.load(previous/"market"),candles.load(current/"market"))
    if witness["status"]!="SOURCE_CONTINUITY_OBSERVED_ONLY" or witness["revised_confirmed_hours"] or any(v["overlap_hours"]<=0 for v in witness["instruments"].values()):
        raise ValueError("market overlap not stable across all five instruments")
    p=native.audit(previous/"native");c=native.audit(current/"native")
    pmarks=marks.audit(previous/"native",previous/"marks")
    cmarks=marks.audit(current/"native",current/"marks")
    overlap=0; repeated_mark_events=0
    for i in okx.INSTS:
        left={v["funding_time_utc"]:v["actual_public_rate"] for v in p["symbols"][i]["actual_rates"]}
        right={v["funding_time_utc"]:v["actual_public_rate"] for v in c["symbols"][i]["actual_rates"]}
        common=set(left)&set(right)
        if not common or any(left[k]!=right[k] for k in common):
            raise ValueError("actual public funding history revised or no overlap")
        overlap+=len(common)
        pm=pmarks["symbols"][i];cm=cmarks["symbols"][i]
        if pm["event"]["funding_time_utc"]==cm["event"]["funding_time_utc"]:
            if pm["mark"]!=cm["mark"]:
                raise ValueError("same-event closed mark minute observation revised")
            repeated_mark_events+=1
    return dict(status="DATA_ONLY_TWO_CONSECUTIVE_NATIVE_SOURCE_BUNDLES_OBSERVED",
                previous_run_id=str(prior_run),current_run_id=str(current_run),
                previous_capture_bucket_utc=a["capture_bucket_utc"],current_capture_bucket_utc=b["capture_bucket_utc"],
                latest_market_close_utc=b["latest_market_close_utc"],
                earliest_future_decision_utc=b["earliest_future_decision_utc"],
                stable_confirmed_market_overlaps=witness["overlap_observations"],
                stable_actual_public_rate_overlaps=overlap,
                stable_repeated_funding_mark_event_observations=repeated_mark_events,
                previous_bundle_manifest_sha256=hashlib.sha256((previous/"bundle_manifest.json").read_bytes()).hexdigest(),
                current_bundle_manifest_sha256=hashlib.sha256((current/"bundle_manifest.json").read_bytes()).hexdigest(),
                first_party_http_not_exchange_signed=True,
                native_fee_tier_authenticated=False,position_funding_cashflows_authenticated=False,
                exact_settlement_mark_authenticated=False,executed_fills_authenticated=False,
                economic_trials=0,new_financial_epoch_created=False,holdout_accessed=False,real_orders_enabled=False,
                promotion_authorized=False,paper_publication_authorized=False)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--previous",type=Path,required=True)
    p.add_argument("--current",type=Path,required=True)
    p.add_argument("--previous-run",required=True)
    p.add_argument("--current-run",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();result=compare(a.previous,a.current,a.previous_run,a.current_run)
    a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
