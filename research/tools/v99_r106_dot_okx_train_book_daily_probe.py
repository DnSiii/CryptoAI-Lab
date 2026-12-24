"""Cold historical orderbook metadata diagnostic, exact TRAIN dates only."""
import argparse,json,hashlib,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
HOST="https://www.okx.com/api/v5/public/market-data-history"
DATES=("2021-12-09","2023-03-15","2023-09-15")
SYMBOLS=("BTC-USDT","ETH-USDT")

def millis(d):return str(int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()*1000))
def main(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=False);results=[]
    for typ in ("SPOT","SWAP"):
        for symbol in SYMBOLS:
            for date in DATES:
                params={"module":"4","instType":typ,("instIdList" if typ=="SPOT" else "instFamilyList"):symbol,
                        "dateAggrType":"daily","begin":millis(date),"end":millis(date)}
                url=HOST+"?"+urlencode(params);name=f"{typ}_{symbol}_{date}"
                result=dict(type=typ,symbol=symbol,date=date,source_url=url,requested_utc=datetime.now(timezone.utc).isoformat())
                try:
                    with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/json"}),timeout=20) as r:
                        if r.status!=200 or r.geturl()!=url:raise ValueError("wrong source")
                        raw=r.read(100001)
                    if len(raw)>100000:raise ValueError("metadata size")
                    (root/(name+".raw.json")).write_bytes(raw)
                    d=json.loads(raw)
                    files=[x for g in d.get("data",[]) for det in g.get("details",[]) for x in det.get("groupDetails",[])] 
                    result.update(status="LISTING_OBSERVED_ONLY" if d.get("code")=="0" else "PROVIDER_VETO",
                                  provider_code=d.get("code"),provider_msg=d.get("msg"),listed_files=len(files),
                                  raw_sha256=hashlib.sha256(raw).hexdigest())
                except HTTPError as exc:
                    raw=exc.read(4097)
                    if len(raw)<=4096:(root/(name+".error.json")).write_bytes(raw)
                    result.update(status="HTTP_PROVIDER_VETO",http_status=exc.code,error_body=raw.decode(errors="replace")[:300])
                except Exception as exc:result.update(status="SOURCE_UNAVAILABLE",error=str(exc)[:200])
                result["received_utc"]=datetime.now(timezone.utc).isoformat();results.append(result)
                time.sleep(.55)
    report=dict(status="DATA_ONLY_EXACT_DAY_BOOK_METADATA_PROBE",results=results,
                no_payload_download=True,no_economics=True,holdout_accessed=False,promotion_authorized=False,real_orders_enabled=False)
    (root/"day_book_report.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",required=True)
    main(ap.parse_args().out)
