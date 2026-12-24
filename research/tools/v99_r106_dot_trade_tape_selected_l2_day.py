"""Bounded official public trade tape availability, selected L2 day only.

No strategy or fills. The two UTC+8 dates cover UTC 2023-08-12; no
validation/holdout or price/outcome selection. No paid source.
"""
import hashlib,io,json,sys,zipfile,gzip,tarfile
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen
from urllib.error import HTTPError
HOST="https://www.okx.com/api/v5/public/market-data-history"
DATES=("2023-08-12","2023-08-13")
ZONE=timezone(timedelta(hours=8))
CAP=25_000_000
TOTAL_CAP=40_000_000
def sha(b):return hashlib.sha256(b).hexdigest()
def ms(d):return str(int(datetime.fromisoformat(d).replace(tzinfo=ZONE).timestamp()*1000))
def main(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    q={"module":"1","instType":"SPOT","instIdList":"ETH-USDT","dateAggrType":"daily","begin":ms(DATES[0]),"end":ms(DATES[1])}
    url=HOST+"?"+urlencode(q)
    report=dict(status="TRADE_SOURCE_NOT_PROVEN",source_query=url,listed_files=[],downloaded_files=[],selected_day_utc="2023-08-12",
                source_listing_dates_utc_plus_8=list(DATES),economic_trials=0,validation_opened=False,holdout_accessed=False,
                fills_of_strategy_proven=False,orders_enabled=False,promotion_authorized=False)
    try:
        with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/json"}),timeout=20) as r:
            if r.status!=200 or r.geturl()!=url:raise ValueError("noncanonical listing")
            raw=r.read(500_001)
        if not raw or len(raw)>500_000:raise ValueError("metadata cap")
        (out/"trade_daily_listing.raw.json").write_bytes(raw);report["listing_sha256"]=sha(raw)
        p=json.loads(raw)
        if p.get("code")!="0":raise ValueError("provider listing veto: "+str(p))
        files={}
        for group in p["data"]:
            if group["dateAggrType"]!="daily":raise ValueError("unexpected listing granularity")
            for d in group["details"]:
                if d["instType"]!="SPOT" or d["instId"]!="ETH-USDT":raise ValueError("foreign instrument")
                for item in d["groupDetails"]:
                    date=datetime.fromtimestamp(int(item.get("dateTs",item.get("dataTs")))/1000,ZONE).strftime("%Y-%m-%d")
                    u=urlsplit(item["url"]);name=item["filename"];size=Decimal(item["sizeMB"])
                    if date not in DATES or date in files or u.scheme!="https" or u.hostname!="static.okx.com" or Path(name).name!=name or not size.is_finite() or size<0:raise ValueError("foreign or invalid source listing")
                    files[date]=item
        report["listed_files"]=list(files.values())
        if set(files)!=set(DATES):raise ValueError("two fully interior local source dates not both listed")
        if any(Decimal(v["sizeMB"])>23 for v in files.values()) or sum(Decimal(v["sizeMB"]) for v in files.values())>36:raise ValueError("bounded source size veto before download")
        total=0
        for date,item in sorted(files.items()):
            with urlopen(Request(item["url"],headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/octet-stream"}),timeout=40) as r:
                if r.status!=200 or urlsplit(r.geturl()).hostname!="static.okx.com":raise ValueError("noncanonical source")
                if r.headers.get("Content-Length") and int(r.headers["Content-Length"])>min(CAP,TOTAL_CAP-total):raise ValueError("actual source cap")
                raw=r.read(min(CAP,TOTAL_CAP-total)+1)
            if not raw or len(raw)>min(CAP,TOTAL_CAP-total):raise ValueError("trade source bytes cap")
            total+=len(raw);name=item["filename"]
            (out/name).write_bytes(raw)
            report["downloaded_files"].append(dict(local_date=date,filename=name,bytes=len(raw),sha256=sha(raw)))
        report["status"]="DATA_ONLY_TWO_OFFICIAL_NATIVE_TRADE_ARCHIVES_OBSERVED"
    except HTTPError as e:
        raw=e.read(4097)
        if len(raw)<=4096:(out/"provider_veto.raw.json").write_bytes(raw)
        report.update(status="HTTP_PROVIDER_VETO",error=str(e),provider_error=raw.decode(errors="replace")[:300])
    except Exception as e:report.update(status="TRADE_SOURCE_UNAVAILABLE_OR_VETO",error=str(e)[:300])
    (out/"trade_tape_source_receipt.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main(sys.argv[1])
