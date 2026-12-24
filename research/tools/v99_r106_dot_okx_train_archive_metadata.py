"""Read-only official OKX archive metadata census for one sealed TRAIN interval.

No download of market payloads, no economics, no validation or holdout rows.
Dates follow documented UTC+8 for trade/funding and UTC for orderbook.
"""
import argparse,hashlib,json,time
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen

HOST="https://www.okx.com"
PATH="/api/v5/public/market-data-history"
KINDS={"spot_trades":("1","SPOT","instIdList","+8"),
       "spot_l2":("4","SPOT","instIdList","+0"),
       "swap_trades":("1","SWAP","instFamilyList","+8"),
       "swap_l2":("4","SWAP","instFamilyList","+0"),
       "swap_funding":("3","SWAP","instFamilyList","+8")}
WINDOWS=(("2021-12-01","2022-08-31"),("2022-09-01","2023-05-31"),("2023-06-01","2023-09-30"))
ASSETS=("BTC-USDT","ETH-USDT")
EXPECTED=[f"{y:04d}-{m:02d}" for y,m in [(2021,12)]+[(2022,i) for i in range(1,13)]+[(2023,i) for i in range(1,10)]]

def tz(kind):
    return timezone(timedelta(hours=int(KINDS[kind][-1])))
def ms(date,zone):
    return str(int(datetime.fromisoformat(date).replace(tzinfo=zone).timestamp()*1000))
def month(stamp,zone):
    if not isinstance(stamp,str) or not stamp.isdecimal():raise ValueError("invalid source dateTs")
    return datetime.fromtimestamp(int(stamp)/1000,zone).strftime("%Y-%m")
def query(kind,w):
    spec=KINDS[kind];a,b=WINDOWS[w];zone=tz(kind)
    params={"module":spec[0],"instType":spec[1],spec[2]:",".join(ASSETS),"dateAggrType":"monthly",
            "begin":ms(a,zone),"end":ms(b,zone)}
    return HOST+PATH+"?"+urlencode(params)
def distinct(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate JSON field")
        d[k]=v
    return d
def invalid(x):raise ValueError("nonfinite JSON number")
def parse(data,kind,w):
    payload=json.loads(data,object_pairs_hook=distinct,parse_constant=invalid)
    if payload.get("code")!="0" or not isinstance(payload.get("data"),list):
        return {"status":"PROVIDER_RESPONSE_NOT_SUCCESS","provider_code":str(payload.get("code")),
                "provider_message":str(payload.get("msg"))[:200],"files":[]}
    rows=payload["data"];zone=tz(kind);begin,end=WINDOWS[w]
    files=[];seen=set()
    for group in rows:
        if group.get("dateAggrType")!="monthly" or not isinstance(group.get("details"),list):
            raise ValueError("unexpected archive listing shape")
        for d in group["details"]:
            typ=KINDS[kind][1]
            if d.get("instType")!=typ:raise ValueError("foreign instrument type")
            ident=d.get("instId") if typ=="SPOT" else d.get("instFamily")
            if ident not in ASSETS:raise ValueError("foreign instrument")
            for item in d["groupDetails"]:
                stamp=item.get("dateTs",item.get("dataTs"))
                if "dateTs" in item and "dataTs" in item and item["dateTs"]!=item["dataTs"]:
                    raise ValueError("conflicting source date fields")
                m=month(stamp,zone)
                if m<begin[:7] or m>end[:7]:raise ValueError("manifest outside frozen TRAIN month window")
                u=urlsplit(item["url"])
                if u.scheme!="https" or u.hostname!="static.okx.com" or u.username or u.password:
                    raise ValueError("nonofficial archive host")
                filename=item["filename"];size=Decimal(item["sizeMB"])
                if not isinstance(filename,str) or Path(filename).name!=filename or not size.is_finite() or size<0:
                    raise ValueError("invalid archive metadata")
                key=(ident,m,filename)
                if key in seen:raise ValueError("duplicate archive listing")
                seen.add(key);files.append(dict(instrument=ident,month=m,filename=filename,size_mb=str(size)))
    return dict(status="LISTING_OBSERVED_ONLY",files=files)
def main(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    records={}; coverage={k:{} for k in KINDS}
    for kind in KINDS:
        for w in range(len(WINDOWS)):
            name=f"{kind}_{w}";url=query(kind,w)
            start=datetime.now(timezone.utc)
            try:
                with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-TRAIN-metadata","Accept":"application/json"}),timeout=20) as rsp:
                    if rsp.status!=200 or rsp.geturl()!=url:raise ValueError("unexpected official response")
                    raw=rsp.read(1000001)
                if not raw or len(raw)>1000000:raise ValueError("metadata response size limit")
                (root/(name+".raw.json")).write_bytes(raw)
                result=parse(raw,kind,w)
                records[name]={"url":url,"requested_utc":start.isoformat(),"received_utc":datetime.now(timezone.utc).isoformat(),
                    "raw_sha256":hashlib.sha256(raw).hexdigest(),**result}
            except Exception as exc:
                record={"url":url,"requested_utc":start.isoformat(),"received_utc":datetime.now(timezone.utc).isoformat(),
                        "status":"SOURCE_METADATA_UNAVAILABLE","error":str(exc)[:200],"files":[]}
                if hasattr(exc,"read"):
                    failure=exc.read(4097)
                    if len(failure)<=4096:
                        (root/(name+".error.raw.json")).write_bytes(failure)
                        record["original_error_sha256"]=hashlib.sha256(failure).hexdigest()
                        record["original_error_body"]=failure.decode(errors="replace")[:300]
                elif (root/(name+".raw.json")).is_file():
                    record["raw_sha256"]=hashlib.sha256((root/(name+".raw.json")).read_bytes()).hexdigest()
                records[name]=record
            time.sleep(.55)
        allfiles=[f for name,r in records.items() if name.startswith(kind+"_") for f in r["files"]]
        for inst in ASSETS:
            rows=[f for f in allfiles if f["instrument"]==inst]
            observed={x["month"] for x in rows}
            coverage[kind][inst]={"listed_months":len(observed),"missing_months":[m for m in EXPECTED if m not in observed],
                "files_listed":len(rows),"aggregate_reported_mb":str(sum((Decimal(x["size_mb"]) for x in rows),Decimal(0)))}
    report=dict(status="DATA_ONLY_TRAIN_ARCHIVE_METADATA_CENSUS",records=records,coverage=coverage,expected_months=len(EXPECTED),
                boundary_note="TRADE/FUNDING UTC+8 calendar: Oct1 local file intentionally excluded to avoid validation boundary; metadata only, December includes some prewarmup days.",
                payload_downloaded=False,historical_quotes_authenticated=False,executed_fills_authenticated=False,native_fee_tier_authenticated=False,
                position_funding_cashflow_authenticated=False,economic_trials=0,validation_opened=False,holdout_accessed=False,orders_enabled=False,promotion_authorized=False)
    (root/"metadata_census.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"status":report["status"],"coverage":coverage,"request_status":{k:v["status"] for k,v in records.items()},
                    "errors":{k:v.get("original_error_body",v.get("error",v.get("provider_message",""))) for k,v in records.items() if v["status"]!="LISTING_OBSERVED_ONLY"},
                    "payload_downloaded":False,"economic_trials":0,"promotion_authorized":False}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path)
    main(p.parse_args().out)
