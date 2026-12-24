"""Prospective OKX data-only evidence: actual *public rates*, mark and L2 quote.

Funding history is availability-at-receipt, NOT per-position cash settlement.
Public books are observed quotes, NOT executed fills or exact funding-time marks.
No orders, model parameters, paper history, training, or holdout are read.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from research.tools import v99_r106_okx_prospective_receipt as okx

ENDPOINTS = {
    "rates": "/api/v5/public/funding-rate-history",
    "mark": "/api/v5/public/mark-price",
    "book": "/api/v5/market/books",
}
LIMIT = 320000
MAX_QUOTE_AGE = timedelta(seconds=60)
MAX_RATE_AGE = timedelta(hours=24)

def url(kind, inst):
    if kind not in ENDPOINTS or inst not in okx.INSTS:
        raise ValueError("unapproved source")
    p={"instId":inst}
    if kind == "rates": p["limit"]="8"
    if kind == "book": p["sz"]="5"
    if kind == "mark": p["instType"]="SWAP"
    return okx.HOST + ENDPOINTS[kind] + "?" + urlencode(p)

def get(kind, inst):
    address=url(kind,inst)
    start=okx.now()
    with urlopen(Request(address, headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only/1.0",
                    "Accept":"application/json"}), timeout=20) as response:
        if response.status!=200 or response.geturl()!=address:
            raise ValueError("untrusted response")
        data=response.read(LIMIT+1)
    end=okx.now()
    if not data or len(data)>LIMIT or end-start>timedelta(seconds=30):
        raise ValueError("invalid bounded response")
    return dict(url=address, requested_utc=okx.iso(start), received_utc=okx.iso(end),
                raw=data, sha256=hashlib.sha256(data).hexdigest(),byte_count=len(data))

def time(value):
    if not isinstance(value,str) or not value.isdecimal():
        raise ValueError("invalid epoch milliseconds")
    from datetime import datetime, timezone
    return datetime.fromtimestamp(int(value)/1000,timezone.utc)

def dec(value, positive=False):
    if not isinstance(value,str): raise ValueError("native decimal string required")
    d=okx.numeric(value)
    if positive and d<=0: raise ValueError("nonpositive price or size")
    return d

def one(reply):
    data=okx.parse(reply)
    if len(data)!=1 or not isinstance(data[0],dict):
        raise ValueError("expected one original source record")
    return data[0]

def check_quote_time(row,reply):
    ts=time(row.get("ts"))
    received=okx.as_utc(reply["received_utc"])
    if ts>received or received-ts>MAX_QUOTE_AGE:
        raise ValueError("quote source stale or future")
    return okx.iso(ts)

def rates(reply,inst):
    data=okx.parse(reply)
    if not 2<=len(data)<=8: raise ValueError("incomplete bounded rate sample")
    received=okx.as_utc(reply["received_utc"])
    seen=set(); events=[]
    for row in data:
        if not isinstance(row,dict) or row.get("instId")!=inst or row.get("instType")!="SWAP":
            raise ValueError("foreign funding instrument")
        ts=time(row.get("fundingTime"))
        if ts in seen or ts>=received: raise ValueError("duplicate or unclosed funding event")
        seen.add(ts)
        actual=dec(row.get("realizedRate"))
        forecast=dec(row.get("fundingRate"))
        if abs(actual)>1 or abs(forecast)>1: raise ValueError("invalid native rate units")
        events.append(dict(funding_time_utc=okx.iso(ts),actual_public_rate=str(actual),
                           predicted_rate=str(forecast)))
    # These are actual *public rate observations*, not cashflows. The latest
    # source receipt time, not fundingTime, governs admissibility for decisions.
    if received-max(seen)>MAX_RATE_AGE: raise ValueError("stale actual-rate history")
    return sorted(events,key=lambda row:row["funding_time_utc"])

def mark(reply,inst):
    row=one(reply)
    if row.get("instId")!=inst or row.get("instType")!="SWAP":
        raise ValueError("foreign mark instrument")
    return dict(mark_price=str(dec(row.get("markPx"),True)),
                source_utc=check_quote_time(row,reply),
                exact_funding_timestamp_mark_authenticated=False)

def book(reply,inst):
    row=one(reply)
    # OKX books endpoint is instrument-specific; the raw response does not
    # necessarily repeat instId, so bind the exact request URL in audit().
    if row.get("instId",inst)!=inst: raise ValueError("foreign orderbook")
    out={}
    for side in ("asks","bids"):
        entries=row.get(side)
        if not isinstance(entries,list) or not 1<=len(entries)<=5:
            raise ValueError("empty/oversized L2 quote")
        levels=[]
        for level in entries:
            if not isinstance(level,list) or len(level)<2: raise ValueError("malformed book")
            levels.append((dec(level[0],True),dec(level[1],True)))
        for a,b in zip(levels,levels[1:]):
            if side=="asks" and b[0]<=a[0] or side=="bids" and b[0]>=a[0]:
                raise ValueError("book levels not strictly ordered")
        out[side]=[[str(p),str(q)] for p,q in levels]
    if Decimal(out["bids"][0][0])>=Decimal(out["asks"][0][0]):
        raise ValueError("crossed or locked public quotes")
    return dict(**out,source_utc=check_quote_time(row,reply),
                native_size_unit="contracts",executed_fill_authenticated=False)

def envelope(reply):
    return {k:v for k,v in reply.items() if k!="raw"}

def validate_payloads(receipts):
    before=receipts["clock_before"]; after=receipts["clock_after"]
    names=[(kind,inst) for inst in okx.INSTS for kind in ENDPOINTS]
    if set(receipts)!={"clock_before","clock_after",*(k+"_"+i for k,i in names)}:
        raise ValueError("receipt set mismatch")
    for name,reply in receipts.items():
        if hashlib.sha256(reply["raw"]).hexdigest()!=reply["sha256"] or len(reply["raw"])!=reply["byte_count"]:
            raise ValueError("original raw bytes mismatch")
        if name.startswith("clock_") and reply["url"]!=okx.HOST+okx.TIME:
            raise ValueError("wrong clock source")
        if okx.as_utc(reply["requested_utc"])>okx.as_utc(reply["received_utc"]):
            raise ValueError("invalid receipt times")
    clock=okx.corroborate(before,after,[receipts[k+"_"+i] for k,i in names])
    summaries={}
    for inst in okx.INSTS:
        by={k:receipts[k+"_"+inst] for k in ENDPOINTS}
        for kind,r in by.items():
            if r["url"]!=url(kind,inst): raise ValueError("request URL/instrument mismatch")
        summaries[inst]={"actual_rates":rates(by["rates"],inst),
                         "mark_snapshot":mark(by["mark"],inst),
                         "book_snapshot":book(by["book"],inst)}
    return dict(status="PROSPECTIVE_OKX_PUBLIC_SOURCE_DATA_ONLY",
                mode="DATA_ONLY",venue="OKX_NOT_BINANCE",
                server_clock=clock,
                first_eligible_utc=okx.safe_eligibility(after["received_utc"]),
                source_capture_end_utc=after["received_utc"],
                symbols=summaries,receipts={k:envelope(v) for k,v in receipts.items()},
                actual_public_rates_not_position_cashflows=True,
                native_fee_tier_authenticated=False,
                position_settlements_authenticated=False,
                exact_funding_time_mark_authenticated=False,
                executed_fills_authenticated=False,
                economic_trials=0,paper_publication_authorized=False,
                promotion_authorized=False,real_orders_enabled=False,holdout_accessed=False)

def acquire():
    receipts={"clock_before":okx.fetch(okx.TIME)}
    for inst in okx.INSTS:
        for kind in ENDPOINTS:
            receipts[kind+"_"+inst]=get(kind,inst)
    receipts["clock_after"]=okx.fetch(okx.TIME)
    return validate_payloads(receipts),receipts

def audit(root):
    manifest=json.loads((root/"manifest.json").read_text())
    receipts={key:{**r,"raw":(root/(key+".raw.json")).read_bytes()}
              for key,r in manifest["receipts"].items()
              if key in {"clock_before","clock_after",*(k+"_"+i for i in okx.INSTS for k in ENDPOINTS)}}
    # Reparse raw originals, including native semantics. No reliance on
    # manifest-derived prices, rates, or assertions of financial performance.
    if validate_payloads(receipts)!=manifest:
        raise ValueError("original bytes do not reproduce capture manifest")
    return manifest

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path)
    ap.add_argument("--audit",type=Path)
    a=ap.parse_args()
    if bool(a.out)==bool(a.audit): raise ValueError("exactly one acquire/audit mode")
    if a.out:
        manifest,originals=acquire()
        a.out.mkdir(parents=True,exist_ok=False)
        for name,reply in originals.items():
            (a.out/(name+".raw.json")).write_bytes(reply["raw"])
        (a.out/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n")
        audit(a.out)
    else:
        manifest=audit(a.audit)
    print(json.dumps({"status":manifest["status"],
                      "symbols":len(manifest["symbols"]),
                      "actual_public_rate_observations":sum(len(v["actual_rates"]) for v in manifest["symbols"].values()),
                      "raw_objects":len(manifest["receipts"]),
                      "earliest_future_decision_utc":manifest["first_eligible_utc"],
                      "position_settlements_authenticated":False,
                      "executed_fills_authenticated":False,
                      "promotion_authorized":False,"economic_trials":0}))
if __name__=="__main__": main()
