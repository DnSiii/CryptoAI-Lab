"""Official native L2 metadata full sealed TRAIN daily availability census."""
import argparse,hashlib,json,time
from collections import defaultdict
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,urlopen
from urllib.error import HTTPError
START=date(2021,12,9);END=date(2023,9,30)
SYMBOLS=("BTC-USDT","ETH-USDT")
BASE="https://www.okx.com/api/v5/public/market-data-history"

def ms(d):return str(int(datetime(d.year,d.month,d.day,tzinfo=timezone.utc).timestamp()*1000))
def fromms(s):
    if not isinstance(s,str) or not s.isdecimal():raise ValueError("invalid timestamp")
    return datetime.fromtimestamp(int(s)/1000,timezone.utc).date()

def main(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    all_days=[START+timedelta(days=i) for i in range((END-START).days+1)]
    records=[];known=defaultdict(set);listed=defaultdict(dict);failed=[]
    for typ in ("SPOT","SWAP"):
        for k in range(0,len(all_days),10):
            days=all_days[k:k+10]
            query={"module":"4","instType":typ,("instIdList" if typ=="SPOT" else "instFamilyList"):",".join(SYMBOLS),
                   "dateAggrType":"daily","begin":ms(days[0]),"end":ms(days[-1])}
            url=BASE+"?"+urlencode(query);name=f"{typ}_{days[0]}_{days[-1]}"
            try:
                before=datetime.now(timezone.utc)
                with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/json"}),timeout=20) as response:
                    if response.status!=200 or response.geturl()!=url:raise ValueError("untrusted source")
                    raw=response.read(500001)
                if not raw or len(raw)>500000:raise ValueError("bounded source metadata size")
                (out/(name+".raw.json")).write_bytes(raw)
                d=json.loads(raw)
                if d.get("code")!="0" or not isinstance(d.get("data"),list):raise ValueError("provider veto")
                staged=defaultdict(dict)
                for group in d["data"]:
                    if group.get("dateAggrType")!="daily":raise ValueError("unexpected metadata period")
                    for item in group["details"]:
                        if item["instType"]!=typ:raise ValueError("foreign type")
                        symbol=item["instId"] if typ=="SPOT" else item["instFamily"]
                        if symbol not in SYMBOLS:raise ValueError("foreign instrument")
                        for f in item["groupDetails"]:
                            stamp=f.get("dateTs",f.get("dataTs"))
                            day=fromms(stamp);size=Decimal(f["sizeMB"])
                            if day not in days or not size.is_finite() or size<0:
                                raise ValueError("outside TRAIN or invalid metadata size")
                            if urlsplit(f["url"]).scheme!="https" or urlsplit(f["url"]).hostname!="static.okx.com":
                                raise ValueError("nonofficial archive")
                            key=(day,f["filename"])
                            if key in staged[symbol]:raise ValueError("duplicate source listing")
                            staged[symbol][key]=str(size)
                for symbol in SYMBOLS:
                    known[(typ,symbol)].update(days)
                    listed[(typ,symbol)].update(staged[symbol])
                records.append(dict(name=name,status="DATA_ONLY_METADATA_OBSERVED",url=url,
                    requested_utc=before.isoformat(),received_utc=datetime.now(timezone.utc).isoformat(),
                    raw_sha256=hashlib.sha256(raw).hexdigest(),files=sum(len(x) for x in staged.values())))
            except Exception as exc:
                if isinstance(exc,HTTPError):
                    raw=exc.read(4097)
                    if len(raw)<=4096:(out/(name+".error.json")).write_bytes(raw)
                failed.append(name);records.append(dict(name=name,status="METADATA_UNAVAILABLE",reason=str(exc)[:180],url=url))
            time.sleep(.55)
    coverage={}
    for typ in ("SPOT","SWAP"):
        for symbol in SYMBOLS:
            present={k[0] for k in listed[(typ,symbol)]};queried=known[(typ,symbol)]
            coverage[typ+":"+symbol]=dict(expected_days=len(all_days),known_query_days=len(queried),
                 listed_days=len(present),source_confirmed_no_listing_days=len(queried-present),
                 unknown_days=len(set(all_days)-queried),first_listed=str(min(present)) if present else None,
                 last_listed=str(max(present)) if present else None,
                 metadata_reported_mb=str(sum((Decimal(v) for v in listed[(typ,symbol)].values()),Decimal(0))),
                 missing_days=[d.isoformat() for d in all_days if d in queried and d not in present],
                 unknown_day_list=[d.isoformat() for d in all_days if d not in queried])
    report=dict(status="PUBLIC_TRAIN_NATIVE_L2_METADATA_ONLY",coverage=coverage,records=records,failed_requests=failed,
                orderbook_payload_downloaded=False,execution_or_economic_provenance=False,
                economic_trials=0,validation_opened=False,holdout_accessed=False,real_orders_enabled=False,promotion_authorized=False)
    (out/"full_daily_l2_metadata.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"status":report["status"],"coverage":{k:{a:b for a,b in v.items() if a not in ("missing_days","unknown_day_list")} for k,v in coverage.items()},
                      "failed_requests":len(failed),"market_payload_downloaded":False,"economic_trials":0,"promotion_authorized":False}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path)
    main(p.parse_args().out)
