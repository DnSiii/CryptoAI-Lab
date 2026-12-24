"""Three-bundle read-only independent native source chain audit. No economics."""
import hashlib,json,sys
from pathlib import Path
from research.tools import v99_r106_dot_native_bundle_gate as bundle
from research.tools import v99_r106_dot_native_bundle_continuity as pair
from research.tools import v99_r106_okx_multihour_continuity as candles
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_dot_funding_mark_observation as marks
from research.tools import v99_r106_okx_prospective_receipt as okx
RUNS=("51626696100","51630251103","51639675998")
EXPECTED=("2026-12-24T16","2026-12-24T17","2026-12-24T18")
def main(root,out):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    paths=[root/r for r in RUNS];bs=[];hashes=[];markets=[];rates=[];mrks=[]
    for i,p in enumerate(paths):
        b=bundle.audit(p);assert b==json.loads((p/"bundle_manifest.json").read_text())
        assert b["capture_bucket_utc"]==EXPECTED[i]
        bs.append(b);hashes.append(hashlib.sha256((p/"bundle_manifest.json").read_bytes()).hexdigest())
        markets.append(candles.load(p/"market"));rates.append(native.audit(p/"native"));mrks.append(marks.audit(p/"native",p/"marks"))
    pairs=[]
    for j in (1,2):
        q=pair.compare(paths[j-1],paths[j],RUNS[j-1],RUNS[j])
        assert q==json.loads((paths[j]/"continuity.json").read_text())
        assert q["previous_bundle_manifest_sha256"]==hashes[j-1] and q["current_bundle_manifest_sha256"]==hashes[j]
        pairs.append(q)
    # Cross-verify all common observations directly across three original bundles;
    # no inference of events outside source coverage or absent hours.
    bar_count=rate_count=mark_count=0
    for inst in okx.INSTS:
        bar_maps=[m["instruments"][inst]["confirmed_bars"] for m in markets]
        common=set.intersection(*(set(m) for m in bar_maps));assert common and all(a[k]==bar_maps[0][k] for a in bar_maps for k in common)
        bar_count+=len(common)
        rm=[{x["funding_time_utc"]:x["actual_public_rate"] for x in n["symbols"][inst]["actual_rates"]} for n in rates]
        common=set.intersection(*(set(m) for m in rm));assert common and all(a[k]==rm[0][k] for a in rm for k in common)
        rate_count+=len(common)
        ev=[m["symbols"][inst] for m in mrks]
        if len({x["event"]["funding_time_utc"] for x in ev})==1:
            assert all(x["mark"]==ev[0]["mark"] for x in ev);mark_count+=1
    report=dict(status="DATA_ONLY_THREE_CONSECUTIVE_NATIVE_SOURCE_BUNDLES_OBSERVED",run_ids=list(RUNS),capture_buckets=list(EXPECTED),bundle_manifest_sha256=hashes,
                pair_continuity_reports_reproduced=len(pairs),three_way_stable_market_observations=bar_count,three_way_stable_actual_public_rate_observations=rate_count,
                three_way_stable_repeated_funding_mark_minute_events=mark_count,
                latest_source_close_utc=bs[-1]["latest_market_close_utc"],earliest_future_decision_utc=bs[-1]["earliest_future_decision_utc"],
                exchange_sequence_continuity_proven=False,native_account_fee_tier_authenticated=False,position_funding_cashflow_authenticated=False,
                exact_settlement_mark_authenticated=False,executed_fills_authenticated=False,economic_trials=0,new_financial_epoch_created=False,holdout_accessed=False,
                promotion_authorized=False,paper_publication_authorized=False,real_orders_enabled=False)
    (out/"three_source_chain.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n");print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
