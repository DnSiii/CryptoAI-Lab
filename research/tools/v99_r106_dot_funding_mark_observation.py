"""DATA_ONLY realized public funding event to original minute-mark range binding.

This is an observed mark-price *interval*, not an exchange-proven settlement
mark. It never computes positions, cashflow, PnL, or accesses training/holdout.
"""
import argparse, hashlib, json
from pathlib import Path
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_okx_prospective_receipt as okx

PATH="/api/v5/market/history-mark-price-candles"
def endpoint(inst,event):
    if inst not in okx.INSTS: raise ValueError("unapproved instrument")
    stamp=okx.as_utc(event)
    ms=int(stamp.timestamp()*1000)
    if ms%60000: raise ValueError("settlement not on minute boundary")
    # Exchange documentation: after returns earlier than requested ts.
    return okx.HOST+PATH+"?"+urlencode({"instId":inst,"bar":"1m","limit":"3","after":str(ms+60000)})

def get(inst,event):
    url=endpoint(inst,event)
    start=okx.now()
    with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only/1.0","Accept":"application/json"}),timeout=20) as response:
        if response.status!=200 or response.geturl()!=url: raise ValueError("unexpected source")
        data=response.read(160001)
    finish=okx.now()
    if not data or len(data)>160000 or finish-start>timedelta(seconds=30):
        raise ValueError("invalid bounded mark response")
    return dict(url=url,requested_utc=okx.iso(start),received_utc=okx.iso(finish),
                raw=data,byte_count=len(data),sha256=hashlib.sha256(data).hexdigest())

def bracket(inst,event,reply):
    if reply["url"]!=endpoint(inst,event):
        raise ValueError("unbound event / native instrument query")
    if reply["sha256"]!=hashlib.sha256(reply["raw"]).hexdigest() or reply["byte_count"]!=len(reply["raw"]):
        raise ValueError("original mark bytes mismatch")
    received=okx.as_utc(reply["received_utc"])
    settled=okx.as_utc(event)
    if received<settled+timedelta(minutes=1):
        raise ValueError("event boundary mark candle not yet closed")
    rows=okx.parse(reply)
    if not 2<=len(rows)<=3: raise ValueError("bounded mark rows missing")
    bars={}
    for r in rows:
        if not isinstance(r,list) or len(r)!=6: raise ValueError("malformed mark candle")
        t=native.time(r[0])
        if t.second or t.microsecond or t in bars or r[-1]!="1" or t+timedelta(minutes=1)>received:
            raise ValueError("duplicate/open/nonminute native mark")
        if t>settled: raise ValueError("mark request crossed event window")
        o,h,l,c=(native.dec(x,True) for x in r[1:5])
        if l>min(o,c) or h<max(o,c) or h<l:
            raise ValueError("malformed mark OHLC")
        bars[t]=(o,h,l,c)
    prev=settled-timedelta(minutes=1)
    if prev not in bars or settled not in bars:
        raise ValueError("exact adjacent required mark minutes unavailable")
    before,at=bars[prev],bars[settled]
    lo=min(before[2],at[2]);hi=max(before[1],at[1])
    return dict(previous_closed_minute_utc=okx.iso(prev),event_minute_utc=okx.iso(settled),
                observed_mark_range_low=str(lo),observed_mark_range_high=str(hi),
                previous_minute_close=str(before[3]),event_minute_open=str(at[0]),
                exact_settlement_mark_authenticated=False,
                observed_range_is_not_a_guaranteed_settlement_bound=True)

def derive(source,receipts):
    expected={"clock_before","clock_after",*okx.INSTS}
    if set(receipts)!=expected: raise ValueError("missing/extra original marks")
    for name,reply in receipts.items():
        if reply["sha256"]!=hashlib.sha256(reply["raw"]).hexdigest() or reply["byte_count"]!=len(reply["raw"]):
            raise ValueError("raw source bytes mismatch")
        if name.startswith("clock_") and reply["url"]!=okx.HOST+okx.TIME:
            raise ValueError("clock source mismatch")
    clock=okx.corroborate(receipts["clock_before"],receipts["clock_after"],[receipts[i] for i in okx.INSTS])
    if okx.as_utc(receipts["clock_before"]["requested_utc"])<okx.as_utc(source["source_capture_end_utc"]):
        raise ValueError("cannot observe bracket before its source rate capture")
    summaries={}
    for inst in okx.INSTS:
        rate=source["symbols"][inst]["actual_rates"][-1]
        event=rate["funding_time_utc"]
        summaries[inst]={"event":rate, "mark":bracket(inst,event,receipts[inst]),
                         "public_rate_receipt_sha256":source["receipts"]["rates_"+inst]["sha256"],
                         "mark_history_receipt_sha256":receipts[inst]["sha256"]}
    return dict(status="PUBLIC_FUNDING_EVENT_MINUTE_MARK_OBSERVATIONS_ONLY",
                mode="DATA_ONLY",server_clock=clock,venue="OKX_NOT_BINANCE",
                receipt_end_utc=receipts["clock_after"]["received_utc"],
                earliest_future_decision_utc=okx.safe_eligibility(receipts["clock_after"]["received_utc"]),
                source_capture_end_utc=source["source_capture_end_utc"],
                symbols=summaries,receipts={k:native.envelope(r) for k,r in receipts.items()},
                exact_settlement_mark_authenticated=False,
                position_settled_cashflows_authenticated=False,
                executed_fills_authenticated=False,native_fee_tier_authenticated=False,
                holdout_accessed=False,economic_trials=0,real_orders_enabled=False,
                paper_publication_authorized=False,promotion_authorized=False)

def audit(src,root):
    source=native.audit(src)
    stored=json.loads((root/"manifest.json").read_text())
    receipts={name:{**record,"raw":(root/(name+".raw.json")).read_bytes()}
              for name,record in stored["receipts"].items()
              if name in {"clock_before","clock_after",*okx.INSTS}}
    if derive(source,receipts)!=stored:
        raise ValueError("original mark bytes cannot reconstruct manifest")
    return stored

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--source",type=Path,required=True)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--audit",type=Path)
    a=ap.parse_args()
    if bool(a.out)==bool(a.audit):raise ValueError("choose acquire or audit")
    if a.out:
        source=native.audit(a.source)
        originals={"clock_before":okx.fetch(okx.TIME)}
        for inst in okx.INSTS:
            originals[inst]=get(inst,source["symbols"][inst]["actual_rates"][-1]["funding_time_utc"])
        originals["clock_after"]=okx.fetch(okx.TIME)
        m=derive(source,originals)
        a.out.mkdir(parents=True,exist_ok=False)
        for name,reply in originals.items():
            (a.out/(name+".raw.json")).write_bytes(reply["raw"])
        (a.out/"manifest.json").write_text(json.dumps(m,sort_keys=True,indent=2)+"\n")
        audit(a.source,a.out)
    else:m=audit(a.source,a.audit)
    print(json.dumps({"status":m["status"],"events_with_two_closed_adjacent_mark_minutes":len(m["symbols"]),
                      "raw_objects":len(m["receipts"]), "source_capture_end_utc":m["source_capture_end_utc"],
                      "exact_settlement_mark_authenticated":False,"position_settled_cashflows_authenticated":False,
                      "promotion_authorized":False,"economic_trials":0}))
if __name__=="__main__":main()
