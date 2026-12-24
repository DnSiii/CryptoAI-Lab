"""Independent actual spot public trade-tape source daily OHLCV reconciliation.
Trade tape is public venue transactions, not strategy orders/fills. No PnL.
"""
import csv,hashlib,io,json,sys,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from pathlib import Path
from research.verification.independent_d1_native_train_receipts import verify
START=int(datetime(2023,8,12,tzinfo=timezone.utc).timestamp()*1000)
END=START+86400000
TRAIN_START=int(datetime(2021,12,9,tzinfo=timezone.utc).timestamp()*1000)
TRAIN_END=int(datetime(2023,10,1,tzinfo=timezone.utc).timestamp()*1000)
LOC=timezone(timedelta(hours=8))
def sha(b):return hashlib.sha256(b).hexdigest()
def stamp(s):
    if s.isdecimal() and len(s)==13:return int(s)
    try:d=datetime.fromisoformat(s.replace("Z","+00:00"))
    except ValueError:raise ValueError("unrecognized timestamp field:"+repr(s))
    if d.tzinfo is None:raise ValueError("unbound source timezone")
    return int(d.timestamp()*1000)
def schema(fields):
    names={
      "instrument":("instrument_name","instId","instrument_id","symbol"),
      "id":("trade_id","tradeId","id"),
      "price":("price","px","trade_price"),
      "size":("size","sz","qty","trade_size"),
      "time":("created_time","ts","trade_time","timestamp","time"),
      "side":("side","trade_side")
    }
    d={}
    for k,opts in names.items():
        present=[x for x in opts if x in fields]
        if len(present)!=1:raise ValueError("ambiguous/unknown schema "+k+"; headers "+repr(fields))
        d[k]=present[0]
    if len(set(d.values()))!=len(d):raise ValueError("schema overlap")
    return d
def main(trades,ohlc,out):
    trades=Path(trades);ohlc=Path(ohlc);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    r=json.loads((trades/"trade_tape_source_receipt.json").read_bytes())
    assert r["status"]=="DATA_ONLY_TWO_OFFICIAL_NATIVE_TRADE_ARCHIVES_OBSERVED"
    assert sha((trades/"trade_daily_listing.raw.json").read_bytes())==r["listing_sha256"]
    records={};side=Counter();schema_seen=[];all_source_rows=0;time_mismatch=0; source_files=[]
    for item in r["downloaded_files"]:
        raw=(trades/item["filename"]).read_bytes();assert sha(raw)==item["sha256"]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=[i for i in z.infolist() if not i.is_dir()]
            assert len(infos)==1 and infos[0].file_size<=100_000_000
            b=z.read(infos[0])
        rd=csv.DictReader(io.StringIO(b.decode("utf-8-sig")))
        print(json.dumps({"original_header":rd.fieldnames,"archive":item["filename"]}))
        d=schema(rd.fieldnames);schema_seen.append(d);n=0
        for row in rd:
            if row[d["instrument"]]!="ETH-USDT":raise ValueError("foreign instrument")
            t=stamp(row[d["time"]]);ident=row[d["id"]]
            if not ident.isdecimal():raise ValueError("non-numeric trade id")
            ident=int(ident);p=Decimal(row[d["price"]]);q=Decimal(row[d["size"]]);s=row[d["side"]]
            if t<TRAIN_START or t>=TRAIN_END or not p.is_finite() or not q.is_finite() or min(p,q)<=0:raise ValueError("non-TRAIN or invalid trade")
            if datetime.fromtimestamp(t/1000,LOC).strftime("%Y-%m-%d")!=item["local_date"]:time_mismatch+=1
            if ident in records:raise ValueError("duplicate source trade id")
            records[ident]=(t,p,q,s);n+=1
        all_source_rows+=n
        source_files.append(dict(file=item["filename"],member_sha256=sha(b),rows=n))
    # Sort exact source timestamps, then documented numeric trade ID as an explicit
    # tie-break hypothesis (intra-ms order not independently certified).
    selected=sorted([(t,ident,p,q,s) for ident,(t,p,q,s) in records.items() if START<=t<END])
    groups=defaultdict(list)
    for t,ident,p,q,s in selected:
        groups[(t-START)//3600000].append((t,ident,p,q,s));side[s]+=1
    if verify(ohlc)["status"]!="INDEPENDENT_FOUR_LEG_TRAIN_SOURCE_COMPLETE_NO_ECONOMICS":raise ValueError("original candle source veto")
    hours={}
    manifest=json.loads((ohlc/"manifest.json").read_bytes())
    for item in manifest["instruments"]["ETH-USDT"]["pages"]:
        for row in json.loads((ohlc/"ETH-USDT"/item["file"]).read_bytes())["data"]:
            t=int(row[0])
            if START<=t<END:
                assert row[8]=="1" and t not in hours
                hours[t]=list(map(Decimal,[row[i] for i in (1,2,3,4,5,7)]))
    assert len(hours)==24
    diagnostics=[]
    for i in range(24):
        rows=groups[i];assert rows
        p=[x[2] for x in rows];q=[x[3] for x in rows]
        obs=[p[0],max(p),min(p),p[-1],sum(q),sum(x*y for x,y in zip(p,q))]
        ref=hours[START+i*3600000]
        diagnostics.append(dict(hour=i,trades=len(rows),observed=[str(v) for v in obs],original_candle=[str(v) for v in ref],delta=[str(a-b) for a,b in zip(obs,ref)],
                                exact_ohlc_match=obs[:4]==ref[:4],exact_base_volume_match=obs[4]==ref[4],exact_quote_volume_match=obs[5]==ref[5]))
    result=dict(status="DATA_ONLY_ORIGINAL_PUBLIC_TRADE_TAPE_CANDLE_RECONCILIATION",source_files=source_files,source_rows_all_local_dates=all_source_rows,source_rows_selected_utc_day=len(selected),
                local_date_mismatch_count=time_mismatch,side_field_counts=dict(side),side_aggressor_semantics_certified=False,
                first_trade_utc=datetime.fromtimestamp(selected[0][0]/1000,timezone.utc).isoformat(),last_trade_utc=datetime.fromtimestamp(selected[-1][0]/1000,timezone.utc).isoformat(),
                hours_with_exact_ohlc=sum(d["exact_ohlc_match"] for d in diagnostics),hours_with_exact_base_volume=sum(d["exact_base_volume_match"] for d in diagnostics),
                hours_with_exact_quote_volume=sum(d["exact_quote_volume_match"] for d in diagnostics),hourly=diagnostics,
                exchange_sequence_certified=False,strategy_fills_proven=False,economic_trials=0,validation_opened=False,holdout_accessed=False,orders_enabled=False,promotion_authorized=False)
    (out/"trade_candle_reconcile.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="hourly"},sort_keys=True))
    print(json.dumps({"hourly_nonzero_deltas":[d for d in diagnostics if any(Decimal(x)!=0 for x in d["delta"])]},sort_keys=True))
    # Preserve selected UTC tape normalized without filling or synthetic aggregate.
    with (out/"original_selected_day_normalized_trades.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("source_timestamp_ms","source_trade_id","price","size","source_side"))
        w.writerows(selected)
if __name__=="__main__":main(*sys.argv[1:])
