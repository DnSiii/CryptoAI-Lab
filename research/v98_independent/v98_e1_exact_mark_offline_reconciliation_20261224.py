"""V98 offline exact-mark evidence compatibility adapter for restored TRAIN.

No network, no source acquisition, no order/candidate execution. Even complete
schema/hash/event verification cannot establish exchange origin on its own.
"""
import argparse,csv,datetime as dt,hashlib,json,re
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
START=1669852800000;END=1767225600000;H=3600000
PIN="f757c6a64afda6d3f5938b335e45e864ec11a2f57722df3bffc5ae599c4ccf67"
def digest(raw):return hashlib.sha256(raw).hexdigest()
def expected_events(path):
    raw=Path(path).read_bytes()
    if digest(raw)!=PIN:raise ValueError("EXACT_EVENT_EXPECTATION_PIN")
    import io
    events={}
    for r in csv.DictReader(io.StringIO(raw.decode())):
        a=r["asset"];t=int(r["raw_funding_time_ms"]);normalized=int(r["funding_time_ms"])
        if a not in A or t-normalized not in range(1000) or not START<=t<END or (a,t) in events:raise ValueError("EXACT_EXPECTED_EVENT_IDENTITY")
        events[a,t]=(Decimal(r["native_rate"]),Decimal(r["mark_lower"]),Decimal(r["mark_upper"]))
    if len(events)!=13524:raise ValueError("EXACT_EXPECTATION_COUNT")
    return events
def decimal_value(v):
    if type(v) not in (str,int,float):raise ValueError("EXACT_BAD_NUMBER")
    x=Decimal(str(v))
    if not x.is_finite():raise ValueError("EXACT_BAD_NUMBER")
    return x
def entry_scope(entry):
    required={"symbol","file","sha256","source_url","retrieved_at_utc","http_status","response_headers"}
    if set(entry)!=required:raise ValueError("EXACT_CUSTODY_SCHEMA")
    a=entry["symbol"]
    if a not in A:raise ValueError("EXACT_ASSET")
    u=urlsplit(entry["source_url"])
    if u.scheme!="https" or u.netloc!="fapi.binance.com" or u.path!="/fapi/v1/fundingRate" or u.fragment:raise ValueError("EXACT_UNOFFICIAL_URL")
    q=parse_qs(u.query,keep_blank_values=True)
    if set(q)!={"symbol","startTime","endTime","limit"} or q["symbol"]!=[a] or any(len(v)!=1 for v in q.values()):raise ValueError("EXACT_EXPLICIT_QUERY")
    t0,t1,lim=int(q["startTime"][0]),int(q["endTime"][0]),int(q["limit"][0])
    if not START<=t0<=t1<END or not 1<=lim<=1000:raise ValueError("EXACT_TRAIN_QUERY_BOUNDARY")
    if type(entry["http_status"]) is not int or entry["http_status"]!=200:raise ValueError("EXACT_HTTP_STATUS")
    if not isinstance(entry["response_headers"],dict):raise ValueError("EXACT_HEADERS")
    hdr={str(k).lower():v for k,v in entry["response_headers"].items()}
    if len(hdr)!=len(entry["response_headers"]) or "json" not in str(hdr.get("content-type","")).lower():raise ValueError("EXACT_HEADERS")
    when=dt.datetime.fromisoformat(entry["retrieved_at_utc"].replace("Z","+00:00"));server=parsedate_to_datetime(hdr["date"])
    if when.tzinfo is None or when.utcoffset()!=dt.timedelta(0) or server.tzinfo is None or abs((server-when).total_seconds())>600 or when>dt.datetime.now(dt.timezone.utc):raise ValueError("EXACT_TIME_METADATA")
    return a,t0,t1,lim
def reconcile(root,captures,expected):
    root=Path(root).resolve();seen={};files=set()
    for entry in captures:
        a,t0,t1,lim=entry_scope(entry)
        name=Path(entry["file"])
        if name.is_absolute() or ".." in name.parts or name.suffix!=".json":raise ValueError("EXACT_PATH")
        file=(root/name).resolve()
        if not file.is_relative_to(root) or file in files:raise ValueError("EXACT_PATH_OR_DUPLICATE")
        files.add(file);raw=file.read_bytes()
        if not re.fullmatch("[0-9a-f]{64}",entry["sha256"]) or digest(raw)!=entry["sha256"]:raise ValueError("EXACT_HASH")
        def unique(pairs):
            v={}
            for k,x in pairs:
                if k in v:raise ValueError("EXACT_JSON_DUPLICATE_KEY")
                v[k]=x
            return v
        rows=json.loads(raw,object_pairs_hook=unique)
        if not isinstance(rows,list) or not 1<=len(rows)<=lim:raise ValueError("EXACT_PAGE_COUNT")
        prior=None
        for row in rows:
            if not isinstance(row,dict) or not {"symbol","fundingTime","fundingRate","markPrice"}<=set(row) or row["symbol"]!=a or type(row["fundingTime"]) is not int:raise ValueError("EXACT_ROW_SCHEMA")
            t=row["fundingTime"];key=(a,t)
            if not t0<=t<=t1 or (prior is not None and t<=prior) or key in seen or key not in expected:raise ValueError("EXACT_RAW_TIMESTAMP_OR_DUPLICATE")
            prior=t
            r=decimal_value(row["fundingRate"]);m=decimal_value(row["markPrice"]);rr,lo,hi=expected[key]
            if r!=rr or m<=0 or not lo<=m<=hi:raise ValueError("EXACT_RATE_MARK_CONFLICT_REQUIRES_SOURCE_INVESTIGATION")
            seen[key]=(r,m)
    if set(seen)!=set(expected):raise ValueError("EXACT_MISSING_EVENTS")
    # Explicitly no claim of origin from self-asserted URL/headers/schema.
    return {"status":"SCHEMA_HASH_EVENT_RECONCILED_ORIGIN_NOT_INDEPENDENTLY_ATTESTED",
            "events_reconciled":len(seen),"captures":len(captures),
            "transport_origin_independently_authenticated":False,"exact_source_gate_pass":False,
            "candidate_execution_allowed":False,"promotion_eligible":False,"pnl_computed":False,"holdout_accessed":False}
def run(capture_dir,expected_path):
    root=Path(capture_dir).resolve();expected=expected_events(expected_path)
    manifest=json.loads((root/"custody_manifest.json").read_bytes())
    if set(manifest)!={"captures"} or not isinstance(manifest["captures"],list):raise ValueError("EXACT_MANIFEST_SCHEMA")
    return reconcile(root,manifest["captures"],expected)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--capture-dir",required=True);p.add_argument("--expected",required=True);x=p.parse_args()
    # No real capture path is configured in this repository or any CI.
    result=run(x.capture_dir,x.expected);print(json.dumps(result,sort_keys=True))
