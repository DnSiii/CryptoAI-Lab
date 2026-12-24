"""Full independently bound consecutive native-source chain, read-only, no economics."""
import hashlib,json,re,sys
from datetime import timedelta
from pathlib import Path
from research.tools import v99_r106_dot_native_bundle_gate as bundle
from research.tools import v99_r106_dot_native_bundle_continuity as pair
from research.tools import v99_r106_okx_multihour_continuity as candles
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_dot_funding_mark_observation as marks
from research.tools import v99_r106_okx_prospective_receipt as okx

def registry(path):
    x=json.loads(Path(path).read_text(),object_pairs_hook=distinct)
    assert x["schema"]=="V99_R106_DOT_NATIVE_SOURCE_CHAIN_REGISTRY_V1" and set(x)=={"schema","bundles"}
    rows=x["bundles"];assert 2<=len(rows)<=48
    times=[];runs=set();arts=set()
    for e in rows:
        assert set(e)=={"run_id","artifact_id","artifact_digest","bundle_manifest_sha256","bucket_utc"}
        assert re.fullmatch(r"[0-9]{8,15}",e["run_id"]) and re.fullmatch(r"[0-9]{8,15}",e["artifact_id"])
        assert re.fullmatch(r"sha256:[0-9a-f]{64}",e["artifact_digest"]) and re.fullmatch(r"[0-9a-f]{64}",e["bundle_manifest_sha256"])
        assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}",e["bucket_utc"])
        assert e["run_id"] not in runs and e["artifact_id"] not in arts
        runs.add(e["run_id"]);arts.add(e["artifact_id"])
        times.append(okx.as_utc(e["bucket_utc"]+":00:00+00:00"))
    assert all(b-a==timedelta(hours=1) for a,b in zip(times,times[1:]))
    return rows

def distinct(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate registry key")
        d[k]=v
    return d

def main(root,registry_path,out):
    rows=registry(registry_path);root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    runs=[x["run_id"] for x in rows];expected=[x["bucket_utc"] for x in rows]
    paths=[root/r for r in runs];bs=[];hashes=[];markets=[];rates=[];mrks=[]
    for e,p in zip(rows,paths):
        b=bundle.audit(p);assert b==json.loads((p/"bundle_manifest.json").read_text())
        assert b["capture_bucket_utc"]==e["bucket_utc"]
        actual=hashlib.sha256((p/"bundle_manifest.json").read_bytes()).hexdigest()
        assert actual==e["bundle_manifest_sha256"]
        bs.append(b);hashes.append(actual)
        markets.append(candles.load(p/"market"));rates.append(native.audit(p/"native"));mrks.append(marks.audit(p/"native",p/"marks"))
    assert all(okx.as_utc(c["capture_end_utc"])>okx.as_utc(p["capture_end_utc"]) for p,c in zip(bs,bs[1:]))
    pairs=[]
    for j in range(1,len(rows)):
        q=pair.compare(paths[j-1],paths[j],runs[j-1],runs[j])
        assert q==json.loads((paths[j]/"continuity.json").read_text())
        assert q["previous_bundle_manifest_sha256"]==hashes[j-1] and q["current_bundle_manifest_sha256"]==hashes[j]
        pairs.append(q)
    # Direct N-way overlap may naturally become empty as source windows roll.
    # No inference about events outside actual overlap. All adjacent pairs must pass.
    bar_count=rate_count=mark_count=0
    for inst in okx.INSTS:
        bm=[m["instruments"][inst]["confirmed_bars"] for m in markets]
        common=set.intersection(*(set(m) for m in bm));assert all(a[k]==bm[0][k] for a in bm for k in common)
        bar_count+=len(common)
        rm=[{x["funding_time_utc"]:x["actual_public_rate"] for x in n["symbols"][inst]["actual_rates"]} for n in rates]
        common=set.intersection(*(set(m) for m in rm));assert all(a[k]==rm[0][k] for a in rm for k in common)
        rate_count+=len(common)
        ev=[m["symbols"][inst] for m in mrks]
        if len({x["event"]["funding_time_utc"] for x in ev})==1:
            assert all(x["mark"]==ev[0]["mark"] for x in ev);mark_count+=1
    report=dict(status="DATA_ONLY_CONSECUTIVE_NATIVE_SOURCE_CHAIN_OBSERVED",run_ids=runs,capture_buckets=expected,bundle_manifest_sha256=hashes,
                original_artifact_registry_sha256=hashlib.sha256(Path(registry_path).read_bytes()).hexdigest(),
                independently_reproduced_pair_reports=len(pairs),consecutive_distinct_native_source_hours=len(rows),
                all_way_stable_market_observations=bar_count,all_way_stable_actual_public_rate_observations=rate_count,
                all_way_stable_repeated_funding_mark_minute_events=mark_count,
                latest_source_close_utc=bs[-1]["latest_market_close_utc"],earliest_future_decision_utc=bs[-1]["earliest_future_decision_utc"],
                exchange_sequence_continuity_proven=False,native_account_fee_tier_authenticated=False,position_funding_cashflow_authenticated=False,
                exact_settlement_mark_authenticated=False,executed_fills_authenticated=False,economic_trials=0,new_financial_epoch_created=False,holdout_accessed=False,
                promotion_authorized=False,paper_publication_authorized=False,real_orders_enabled=False)
    (out/"independent_source_chain_audit.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n");print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
