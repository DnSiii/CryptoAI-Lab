"""Source-only alignment of public native tape against STRICTLY prior archived L2 quote.

No hypothetical order, execution price claim, simulated fill, slippage, returns,
or strategy. Source streams can be asynchronous; crossing prior quote does not
prove archive error or availability to a historical trading decision.
"""
import csv,hashlib,json,sys,tarfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
from research.verification.independent_v99_r106_dot_native_l2_archive_replay import Side,distinct
def percentile(v,p):
    a=sorted(v);return a[(len(a)-1)*p//100] if a else None
def main(book,tape,out):
    book=Path(book);tape=Path(tape);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    receipt=json.loads((book/"native_l2_payload_receipt.json").read_bytes())
    tr=json.loads((tape/"trade_candle_reconcile.json").read_bytes())
    assert receipt["status"]=="DATA_ONLY_ONE_NATIVE_L2_ORIGINAL_PAYLOAD_OBSERVED" and tr["status"]=="DATA_ONLY_ORIGINAL_PUBLIC_TRADE_TAPE_CANDLE_RECONCILIATION"
    assert tr["hours_with_exact_ohlc"]==24 and tr["economic_trials"]==0
    archive=book/receipt["selected"]["filename"];assert hashlib.sha256(archive.read_bytes()).hexdigest()==receipt["archive_sha256"]
    with (tape/"original_selected_day_normalized_trades.csv").open(newline="") as f:
        trade=[(int(r["source_timestamp_ms"]),int(r["source_trade_id"]),Decimal(r["price"]),Decimal(r["size"]),r["source_side"]) for r in csv.DictReader(f)]
    assert sorted(trade)==trade and len(trade)==tr["source_rows_selected_utc_day"] and len({r[1] for r in trade})==len(trade)
    bid=Side(-1);ask=Side(1);prev_ts=None;k=0;total_rows=0;lag=[];matches=Counter();side_location=Counter()
    bins=Counter();same_event_time=0;unmatched=0
    def consume(t,ident,p,qty,side,next_ts=None):
        nonlocal same_event_time,unmatched
        if next_ts is not None and t==next_ts:same_event_time+=1
        if prev_ts is None or bid.top() is None or ask.top() is None:
            unmatched+=1;return
        assert prev_ts<t
        b=bid.top()[0];a=ask.top()[0];assert b<a
        d=t-prev_ts;lag.append(d)
        location=("below_previous_bid" if p<b else "at_previous_bid" if p==b else "inside_previous_spread" if p<a else "at_previous_ask" if p==a else "above_previous_ask")
        matches[location]+=1;side_location[side+":"+location]+=1
        bins["<=10ms" if d<=10 else "11-50ms" if d<=50 else "51-100ms" if d<=100 else "101-500ms" if d<=500 else "501-1000ms" if d<=1000 else ">1000ms"]+=1
    with tarfile.open(archive,mode="r:gz") as tar:
        mem=tar.getmembers();assert len(mem)==1 and mem[0].isfile()
        with tar.extractfile(mem[0]) as f:
            for line in f:
                obj=json.loads(line,object_pairs_hook=distinct);ts=int(obj["ts"]);assert obj["instId"]=="ETH-USDT"
                if prev_ts is not None:assert ts>prev_ts
                while k<len(trade) and trade[k][0]<=ts:
                    consume(*trade[k],next_ts=ts);k+=1
                snapshot=obj["action"]=="snapshot";assert snapshot or obj["action"]=="update" and prev_ts is not None
                bid.apply(obj["bids"],snapshot);ask.apply(obj["asks"],snapshot)
                prev_ts=ts;total_rows+=1
    while k<len(trade):
        consume(*trade[k]);k+=1
    assert sum(matches.values())+unmatched==len(trade)
    result=dict(status="DATA_ONLY_NATIVE_L2_PUBLIC_TRADE_STRICT_PRIOR_QUOTE_ALIGNMENT",book_original_records=total_rows,selected_native_trades=len(trade),aligned_trades=len(lag),
                no_prior_quote_count=unmatched,same_timestamp_book_record_exists_but_not_used=same_event_time,
                strict_positive_lag_min_ms=min(lag),median_lag_ms=percentile(lag,50),p95_lag_ms=percentile(lag,95),p99_lag_ms=percentile(lag,99),max_lag_ms=max(lag),
                lag_bins=dict(bins),trade_price_location_relative_to_prior_bbo=dict(matches),source_side_label_by_prior_bbo_location=dict(side_location),
                quote_execution_availability_proven=False,same_clock_and_delivery_bound_proven=False,source_sequence_ids_present=False,individual_strategy_fills_proven=False,
                hypothetical_fills_simulated=False,economic_trials=0,validation_opened=False,holdout_accessed=False,orders_enabled=False,promotion_authorized=False)
    (out/"strict_prior_quote_alignment.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
