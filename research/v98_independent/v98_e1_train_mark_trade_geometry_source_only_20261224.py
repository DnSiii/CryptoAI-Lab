"""Actual authorized TRAIN dual-source geometry only; no execution, orders or cashflows.

This module does not import ANY strategy or physical replay. The authentic
mark candle and native-rate source can close calendar/identity/interval gates,
never exact event mark origin or executable fill evidence.
"""
import argparse,csv,datetime as dt,hashlib,json,math
from decimal import Decimal
from pathlib import Path
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
START=1669852800000;END=1767225600000;H=3600000;SCORE=1672531200000
P_PRICE="01e7bdeb8bcaf34ee898e322cf20f4479c0e25a9066b40f8cd2446286259f8a8"
P_FUND="f33094dfc065aa862a529d46f36e15f8a418ab085780214a0423488d2ff49622"
P_ENV="f757c6a64afda6d3f5938b335e45e864ec11a2f57722df3bffc5ae599c4ccf67"
def sha(x):return hashlib.sha256(x).hexdigest()
def verified_read(path,digest):
    raw=Path(path).read_bytes()
    if sha(raw)!=digest:raise ValueError("SOURCE_HASH_"+Path(path).name)
    return raw
def read_rows(path,digest):
    import io
    return list(csv.DictReader(io.StringIO(verified_read(path,digest).decode())))
def geometry(v):
    if len(v)!=4 or not all(x.is_finite() and x>0 for x in v):raise ValueError("OHLC_NONFINITE_OR_NONPOSITIVE")
    op,hi,lo,cl=v
    if not lo<=min(op,cl)<=max(op,cl)<=hi:raise ValueError("OHLC_GEOMETRY")
def percentile(values,p):
    if not values:raise ValueError("EMPTY_DISTRIBUTION")
    ordered=sorted(values);return float(ordered[max(0,math.ceil(len(ordered)*p)-1)])
def widths(xs):
    return {"p50":percentile(xs,.50),"p95":percentile(xs,.95),"p99":percentile(xs,.99),"max":float(max(xs))}
def exact_gate(n_exact=0):
    # The actual source type is mark candle bounds. No caller flag or interval
    # degeneracy can establish authoritative event origin.
    if n_exact!=0:raise ValueError("UNTRUSTED_EXACT_ORIGIN_ASSERTION")
    return {"status":"BLOCKED_EXACT_SETTLEMENT_MARK_ORIGIN","expected_native_events":13524,
            "exact_exchange_mark_events_attested":0,"source_gate_pass":False,
            "candle_bounds_authenticated":True,"candidate_execution_allowed":False}
def check(prices,manifest,funding,mark):
    paths=list(map(Path,(prices,manifest,funding,mark)))
    if any("v98_independent" not in p.resolve().parts for p in paths):raise ValueError("SOURCE_NAMESPACE")
    prices,manifest,funding,mark=paths
    pr=json.loads(verified_read(manifest,P_PRICE));fn=json.loads(verified_read(funding/"funding_manifest.json",P_FUND))
    mr=json.loads((mark/"source-receipt.json").read_bytes());oracle=json.loads((mark/"independent-source-receipt.json").read_bytes())
    if (mr["exact_settlement_mark"] is not False or mr["pnl_computed"] is not False or mr["holdout_accessed"] is not False
        or mr["promotion_eligible"] is not False or oracle["status"]!="SOURCE_ONLY_INDEPENDENT_RAW_ARCHIVE_ORACLE_PASS"
        or oracle["event_csv_sha256"]!=P_ENV or oracle["exact_settlement_mark"] is not False or mr["event_csv_sha256"]!=P_ENV):
        raise ValueError("MARK_SOURCE_SCOPE")
    if pr["holdout_accessed"] is not False or fn["holdout_accessed"] is not False:raise ValueError("TRAIN_SCOPE")
    entries=pr.get("assets") or pr["prices"];markdict={};funddict={};allgaps=[];asset_summary={};zero_volume={}
    expected_calendar=list(range(START,END,H))
    for a in A:
        trade=read_rows(prices/(a+"_1h.csv"),entries[a]["canonical_sha256"])
        marks=read_rows(mark/(a+"_mark_1h.csv"),mr["mark_csv_sha256"][a])
        if len(trade)!=27048 or len(marks)!=27048:raise ValueError("SOURCE_HOURS")
        markdict[a]={};gaps=[];zero_volume[a]=[]
        for i,(t,b) in enumerate(zip(trade,marks)):
            stamp=dt.datetime.fromisoformat(t["open_time"].replace("Z","+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset()!=dt.timedelta(0):raise ValueError("TRADE_UTC")
            t0=int(stamp.timestamp()*1000);t1=int(b["open_time_ms"])
            if t0!=t1 or t0!=expected_calendar[i]:raise ValueError("MARK_TRADE_ALIGNMENT")
            ohlc=tuple(Decimal(t[k]) for k in ("open","high","low","close"));m=tuple(Decimal(b[k]) for k in ("open","high","low","close"))
            geometry(ohlc);geometry(m);vol=Decimal(t["quote_volume"])
            if not vol.is_finite() or vol<0:raise ValueError("QUOTE_VOLUME")
            gap=abs(ohlc[0]/m[0]-1)*10000;gaps.append(gap);markdict[a][t0]=m
            if vol==0:zero_volume[a].append(t0)
        allgaps.extend(gaps)
        asset_summary[a]={"aligned_hours":len(gaps),"distinct_open_count":sum(v!=0 for v in gaps),"absolute_open_mark_vs_trade_gap_bps":widths(gaps)}
        records=read_rows(funding/(a+"_native_funding.csv"),fn["assets"][a]["sha256"]);funddict[a]={}
        for row in records:
            raw=int(row["funding_time_ms"]);time=raw-raw%H;rate=Decimal(row["funding_rate"])
            if raw-time>=1000 or not START<=time<END or time in funddict[a] or not rate.is_finite() or abs(rate)>1:raise ValueError("FUNDING_EVENT_IDENTITY")
            funddict[a][time]=(raw,row["funding_rate"])
        if set(funddict[a])!=set(range(START,END,8*H)):raise ValueError("NATIVE_CALENDAR")
    events=read_rows(mark/"funding-mark-envelope.csv",P_ENV);seen=set();left=warmup=scored=offsets=0;maxoff=0;gap_width=[];pre_schema=0;equal_bounds=0
    for r in events:
        a=r["asset"];t=int(r["funding_time_ms"]);key=(a,t)
        if a not in A or key in seen or t not in funddict[a]:raise ValueError("ENVELOPE_EVENT_KEY")
        raw,rate=funddict[a][t]
        if raw!=int(r["raw_funding_time_ms"]) or rate!=r["native_rate"]:raise ValueError("ENVELOPE_NATIVE_IDENTITY")
        current=markdict[a][t]
        candles=[current] if t==START else [markdict[a][t-H],current]
        lo=min(k[2] for k in candles);hi=max(k[1] for k in candles)
        if lo!=Decimal(r["mark_lower"]) or hi!=Decimal(r["mark_upper"]):raise ValueError("ENVELOPE_ORIGIN")
        if r["preceding_hour_ms"]!=("" if t==START else str(t-H)) or r["left_censored"]!=str(t==START).lower():raise ValueError("BOUNDARY_FLAG")
        left+=int(t==START);warmup+=int(t<SCORE);scored+=int(t>=SCORE);offsets+=int(raw!=t);maxoff=max(maxoff,raw-t)
        gap_width.append((hi/lo-1)*10000);equal_bounds+=int(lo==hi)
        pre_schema+=int(t<1698796800000) # 2023-11-01 00 UTC, schema date only
        seen.add(key)
    if len(seen)!=13524 or left!=4 or warmup!=372 or scored!=13152:raise ValueError("SOURCE_EVENT_COVERAGE")
    return {"status":"AUTHENTIC_TRAIN_SOURCE_GEOMETRY_ONLY","price_manifest_sha256":P_PRICE,"funding_manifest_sha256":P_FUND,"mark_event_csv_sha256":P_ENV,
        "asset_hours":len(allgaps),"native_events":len(seen),"warmup_events":warmup,"scored_events":scored,"left_censored_events":left,
        "raw_subsecond_offset_events":offsets,"max_offset_ms":maxoff,"pre_2023_11_01_schema_date_events":pre_schema,
        "equal_bound_events":equal_bounds,"envelope_width_bps":widths(gap_width),"absolute_open_mark_vs_trade_gap_bps":widths(allgaps),
        "assets":asset_summary,"zero_quote_volume_hours":zero_volume,"trade_open_is_verified_fill":False,"mark_candle_is_exact_settlement":False,
        "origin_gate":exact_gate(),"holdout_accessed":False,"pnl_computed":False,"cashflows_computed":False,"orders_simulated":False,
        "candidate_promotion_eligible":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","mark","out"):p.add_argument("--"+k,required=True,type=Path)
    x=p.parse_args()
    if "v98_independent" not in x.out.resolve().parts:raise ValueError("OUTPUT_NAMESPACE")
    result=check(x.prices,x.manifest,x.funding,x.mark);x.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("V98_AUTHENTIC_SOURCE_GEOMETRY",json.dumps(result,sort_keys=True))
