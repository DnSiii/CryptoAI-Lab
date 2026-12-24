"""Restore official published TRAIN hourly mark candles; no exact settlement/PnL."""
import argparse,csv,datetime as dt,hashlib,io,json,math,urllib.request,zipfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from .v98_phase243_training_reader import load,START_MS,END_MS
from .v98_c27_independent_continuation_audit_20261224 import PIN_PRICE,PIN_FUND
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
H=3600000
MONTHS=("2022-12",)+tuple(f"{y}-{m:02}" for y in (2023,2024,2025) for m in range(1,13))
BASE="https://data.binance.vision/data/futures/um"
def sha(x):return hashlib.sha256(x).hexdigest()
def archive_url(a,period):
    if a not in A:raise ValueError("MARK_ASSET")
    if len(period)==7:
        if period not in MONTHS:raise ValueError("MARK_MONTH")
        freq="monthly"
    else:
        if dt.date.fromisoformat(period).isoformat()!=period or period[:7] not in MONTHS:raise ValueError("MARK_DAY")
        freq="daily"
    return f"{BASE}/{freq}/markPriceKlines/{a}/1h/{a}-1h-{period}.zip"
def parse(raw,a,period):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.namelist())!=1 or z.namelist()[0]!=f"{a}-1h-{period}.csv":raise ValueError("MARK_MEMBER")
        lines=csv.reader(io.StringIO(z.read(z.namelist()[0]).decode("utf-8-sig")))
        out={}
        for j,row in enumerate(lines):
            if j==0 and row[0].lower().replace(" ","_") in ("open_time","opentime"):continue
            t=int(row[0]);values=tuple(Decimal(x) for x in row[1:5]);o,h,l,c=values
            stamp=dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).strftime("%Y-%m-%d")
            if not stamp.startswith(period) or not START_MS<=t<END_MS or t%H or t in out or not all(v.is_finite() and v>0 for v in values) or l>min(o,c) or h<max(o,c) or l>h:raise ValueError("MARK_GEOMETRY_CALENDAR")
            out[t]=values
        if not out:raise ValueError("MARK_EMPTY")
        return out
def fetch(root,a,period):
    url=archive_url(a,period)
    def get(u):
        with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"V98-Independent-Source-Verification/1.0"}),timeout=40) as f:
            if f.status!=200 or f.geturl()!=u:raise ValueError("MARK_UNEXPECTED_TRANSPORT")
            return f.read()
    raw=get(url);checksum=get(url+".CHECKSUM");fields=checksum.decode().strip().split()
    if len(fields)!=2 or fields[0].lower()!=sha(raw) or fields[1].lstrip("*")!=url.rsplit("/",1)[-1]:raise ValueError("MARK_CHECKSUM")
    target=root/"raw"/a;target.mkdir(parents=True,exist_ok=True)
    name=f"{a}-1h-{period}.zip";(target/name).write_bytes(raw);(target/(name+".CHECKSUM")).write_bytes(checksum)
    return a,period,parse(raw,a,period),{"asset":a,"period":period,"url":url,"archive_sha256":sha(raw),"checksum_sha256":sha(checksum),"path":str(Path("raw")/a/name)}
def merge(book,rows):
    for t,v in rows.items():
        if t in book and book[t]!=v:raise ValueError("MARK_ARCHIVE_CONFLICT")
        book[t]=v
def run(root,prices,manifest,funding):
    root=Path(root).resolve()
    if "v98_independent" not in root.parts:raise ValueError("MARK_NAMESPACE")
    root.mkdir(parents=True,exist_ok=True)
    d=load(prices,manifest,funding)
    if d["price_manifest_sha256"]!=PIN_PRICE or d["funding_manifest_sha256"]!=PIN_FUND or d["holdout_accessed"] is not False:raise ValueError("MARK_PINNED_TRAIN")
    books={a:{} for a in A};receipts=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for a,p,rows,r in pool.map(lambda ap:fetch(root,*ap),[(a,p) for a in A for p in MONTHS]):
            merge(books[a],rows);receipts.append(r)
        days=[]
        for a in A:
            missing=[t for t in range(START_MS,END_MS,H) if t not in books[a]]
            days.extend((a,x) for x in sorted({dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).strftime("%Y-%m-%d") for t in missing}))
        for a,p,rows,r in pool.map(lambda ap:fetch(root,*ap),days):
            merge(books[a],rows);receipts.append(r)
    hashes={};events=[]
    for a in A:
        if set(books[a])!=set(range(START_MS,END_MS,H)):raise ValueError("MARK_FULL_CALENDAR")
        f=root/(a+"_mark_1h.csv")
        with f.open("w",newline="") as o:
            w=csv.writer(o);w.writerow(("open_time_ms","open","high","low","close"))
            for t in sorted(books[a]):w.writerow((t,*books[a][t]))
        hashes[a]=sha(f.read_bytes())
        raw_events={}
        with (Path(funding)/(a+"_native_funding.csv")).open(newline="") as n:
            for row in csv.DictReader(n):
                raw=int(row["funding_time_ms"]);raw_events[raw-raw%H]=(raw,row["funding_rate"])
        if set(raw_events)!=set(d["funding"][a]):raise ValueError("MARK_NATIVE_EVENT_BINDING")
        for t,rate in sorted(d["funding"][a].items()):
            current=books[a][t];previous=books[a].get(t-H)
            lo=min(current[2],previous[2]) if previous else current[2];hi=max(current[1],previous[1]) if previous else current[1]
            if previous is None and t!=START_MS:raise ValueError("MARK_MISSING_PRECEDING")
            raw,raw_rate=raw_events[t]
            if float(raw_rate)!=rate:raise ValueError("MARK_NATIVE_RATE_BINDING")
            events.append((a,t,raw,raw_rate,str(lo),str(hi),str(t-H) if previous else "",str(previous is None).lower()))
    f=root/"funding-mark-envelope.csv"
    with f.open("w",newline="") as o:
        w=csv.writer(o);w.writerow(("asset","funding_time_ms","raw_funding_time_ms","native_rate","mark_lower","mark_upper","preceding_hour_ms","left_censored"));w.writerows(events)
    if len(events)!=13524:raise ValueError("MARK_FUNDING_COUNT")
    r={"status":"OFFICIAL_TRAIN_MARK_CANDLE_ENVELOPE_SOURCE_ONLY_NOT_EXACT","monthly":148,"daily":len(days),"hours":27048,"asset_hours":108192,"events":len(events),"left_censored_events":sum(e[-1]=="true" for e in events),
       "archives":sorted(receipts,key=lambda x:(x["asset"],x["period"])),"mark_csv_sha256":hashes,"event_csv_sha256":sha(f.read_bytes()),
       "price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND,"exact_settlement_mark":False,"pnl_computed":False,"holdout_accessed":False,"promotion_eligible":False}
    (root/"source-receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print("V98_MARK_SOURCE_ONLY",json.dumps({k:v for k,v in r.items() if k!="archives"},sort_keys=True),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","prices","manifest","funding"):p.add_argument("--"+k,required=True,type=Path)
    x=p.parse_args();run(x.root,x.prices,x.manifest,x.funding)
