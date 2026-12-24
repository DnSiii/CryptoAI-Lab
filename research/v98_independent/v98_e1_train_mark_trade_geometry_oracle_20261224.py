"""Independent source-only crosswalk verifier; no replay or strategy imports."""
import argparse,csv,datetime,hashlib,io,json,math
from pathlib import Path
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
START=1669852800000;END=1767225600000;H=3600000;SCORE=1672531200000
def sha(s):return hashlib.sha256(s).hexdigest()
def rows(p,want):
    data=p.read_bytes()
    if sha(data)!=want:raise ValueError("ORACLE_RAW_HASH")
    return list(csv.DictReader(io.StringIO(data.decode())))
def q(v,p):return sorted(v)[math.ceil(len(v)*p)-1]
def stats(v):return {"p50":q(v,.50),"p95":q(v,.95),"p99":q(v,.99),"max":max(v)}
def close(a,b):
    if isinstance(a,dict):
        if not isinstance(b,dict) or set(a)!=set(b):raise ValueError("ORACLE_KEYS")
        for k in a:close(a[k],b[k])
    elif isinstance(a,list):
        if a!=b:raise ValueError("ORACLE_LIST")
    elif isinstance(a,(bool,str,int)):
        if type(a)!=type(b) or a!=b:raise ValueError("ORACLE_LABEL")
    elif not math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8):raise ValueError("ORACLE_NUMBER")
def check(prices,manifest,funding,mark,receipt,out):
    prices,manifest,funding,mark,receipt,out=map(Path,(prices,manifest,funding,mark,receipt,out))
    if any("v98_independent" not in p.resolve().parts for p in (prices,manifest,funding,mark,receipt,out)):raise ValueError("ORACLE_NAMESPACE")
    prraw=manifest.read_bytes();fnraw=(funding/"funding_manifest.json").read_bytes()
    if sha(prraw)!="01e7bdeb8bcaf34ee898e322cf20f4479c0e25a9066b40f8cd2446286259f8a8" or sha(fnraw)!="f33094dfc065aa862a529d46f36e15f8a418ab085780214a0423488d2ff49622":raise ValueError("ORACLE_SOURCE_PIN")
    pr=json.loads(prraw);fn=json.loads(fnraw);mr=json.loads((mark/"source-receipt.json").read_bytes());summary=json.loads(receipt.read_bytes())
    if any(summary[k] is not False for k in ("pnl_computed","cashflows_computed","orders_simulated","holdout_accessed","candidate_promotion_eligible","trade_open_is_verified_fill","mark_candle_is_exact_settlement")):raise ValueError("ORACLE_NO_EXECUTION")
    gate={"status":"BLOCKED_EXACT_SETTLEMENT_MARK_ORIGIN","expected_native_events":13524,"exact_exchange_mark_events_attested":0,"source_gate_pass":False,"candle_bounds_authenticated":True,"candidate_execution_allowed":False}
    close(gate,summary["origin_gate"])
    calendar=set(range(START,END,H));source_entries=pr.get("assets") or pr["prices"];native={};marks={};gaps_all=[];zeros={};metrics={}
    for a in A:
        t_rows=rows(prices/f"{a}_1h.csv",source_entries[a]["canonical_sha256"])
        m_rows=rows(mark/f"{a}_mark_1h.csv",mr["mark_csv_sha256"][a])
        trade={}
        for r in t_rows:
            utc=datetime.datetime.fromisoformat(r["open_time"].replace("Z","+00:00"))
            if utc.utcoffset()!=datetime.timedelta(0):raise ValueError("ORACLE_UTC")
            t=int(utc.timestamp()*1000)
            if t in trade:raise ValueError("ORACLE_DUPLICATE_TRADE")
            trade[t]=(float(r["open"]),float(r["quote_volume"]))
        mbook={}
        for r in m_rows:
            t=int(r["open_time_ms"]);values=tuple(float(r[k]) for k in ("open","high","low","close"))
            if t in mbook or not all(math.isfinite(v) and v>0 for v in values) or not values[2]<=min(values[0],values[3])<=max(values[0],values[3])<=values[1]:raise ValueError("ORACLE_MARK_ROW")
            mbook[t]=values
        if set(trade)!=calendar or set(mbook)!=calendar:raise ValueError("ORACLE_ALIGNMENT")
        a_gaps=[];zeros[a]=[]
        for t in sorted(calendar):
            op,v=trade[t];m=mbook[t][0]
            if not (math.isfinite(op) and op>0 and math.isfinite(v) and v>=0):raise ValueError("ORACLE_QUOTE")
            a_gaps.append(abs(op-m)/m*1e4)
            if v==0:zeros[a].append(t)
        gaps_all.extend(a_gaps);metrics[a]={"aligned_hours":len(a_gaps),"distinct_open_count":sum(v>0 for v in a_gaps),"absolute_open_mark_vs_trade_gap_bps":stats(a_gaps)}
        marks[a]=mbook
        for r in rows(funding/f"{a}_native_funding.csv",fn["assets"][a]["sha256"]):
            raw=int(r["funding_time_ms"]);hour=raw//H*H
            if (a,hour) in native or not START<=hour<END or raw-hour>=1000:raise ValueError("ORACLE_NATIVE_ID")
            native[a,hour]=(raw,r["funding_rate"])
    event_digest="f757c6a64afda6d3f5938b335e45e864ec11a2f57722df3bffc5ae599c4ccf67"
    env=rows(mark/"funding-mark-envelope.csv",event_digest)
    seen=set();width=[];warm=left=offset=pre=equal=maxoff=0
    for r in env:
        a=r["asset"];t=int(r["funding_time_ms"]);raw=int(r["raw_funding_time_ms"]);k=(a,t)
        if k in seen or native[k]!=(raw,r["native_rate"]):raise ValueError("ORACLE_EVENT_NATIVE")
        seen.add(k)
        low,high=map(float,(r["mark_lower"],r["mark_upper"]))
        pair=[marks[a][t]] if t==START else [marks[a][t-H],marks[a][t]]
        if low!=min(v[2] for v in pair) or high!=max(v[1] for v in pair):raise ValueError("ORACLE_INTERVAL")
        if r["left_censored"]!=str(t==START).lower() or r["preceding_hour_ms"]!=("" if t==START else str(t-H)):raise ValueError("ORACLE_BOUNDARY")
        width.append((high-low)/low*1e4);warm+=int(t<SCORE);left+=int(t==START);offset+=int(raw!=t);maxoff=max(maxoff,raw-t);pre+=int(t<1698796800000);equal+=int(high==low)
    if seen!=set(native) or len(seen)!=13524:raise ValueError("ORACLE_EVENT_COUNT")
    expected={"asset_hours":len(gaps_all),"native_events":len(seen),"warmup_events":warm,"scored_events":len(seen)-warm,
        "left_censored_events":left,"raw_subsecond_offset_events":offset,"max_offset_ms":maxoff,
        "pre_2023_11_01_schema_date_events":pre,"equal_bound_events":equal,"envelope_width_bps":stats(width),
        "absolute_open_mark_vs_trade_gap_bps":stats(gaps_all),"assets":metrics,"zero_quote_volume_hours":zeros}
    for k,v in expected.items():close(v,summary[k])
    result={"status":"INDEPENDENT_SOURCE_GEOMETRY_ORACLE_PASS_EXACT_ORIGIN_BLOCKED","asset_hours":len(gaps_all),"native_events":len(seen),"exact_marks_attested":0,
        "pnl_computed":False,"cashflows_computed":False,"orders_simulated":False,"holdout_accessed":False,"promotion_eligible":False}
    out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n");print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","mark","receipt","out"):p.add_argument("--"+k,required=True)
    x=p.parse_args();check(x.prices,x.manifest,x.funding,x.mark,x.receipt,x.out)
