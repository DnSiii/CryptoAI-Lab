"""Independent offline verifier for official mark archive source-only restore."""
import argparse,csv,datetime,hashlib,io,json,zipfile
from decimal import Decimal
from pathlib import Path
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
START=1669852800000;END=1767225600000;H=3600000
def sha(x):return hashlib.sha256(x).hexdigest()
def candle_book(root,r):
    result={a:{} for a in A};seen=set();months=set()
    for item in r["archives"]:
        a=item["asset"];p=item["period"]
        if a not in A or (a,p) in seen:raise ValueError("ORACLE_DUPLICATE_ARCHIVE")
        seen.add((a,p))
        if len(p)==7:months.add((a,p))
        expected=f"raw/{a}/{a}-1h-{p}.zip"
        if item["path"]!=expected or not str(p).startswith(("2022-12","2023-","2024-","2025-")):raise ValueError("ORACLE_ARCHIVE_SCOPE")
        path=root/expected;b=path.read_bytes();check=Path(str(path)+".CHECKSUM").read_bytes()
        if sha(b)!=item["archive_sha256"] or sha(check)!=item["checksum_sha256"] or check.decode().split()[0].lower()!=sha(b):raise ValueError("ORACLE_ARCHIVE_HASH")
        freq="monthly" if len(p)==7 else "daily"
        if item["url"]!=f"https://data.binance.vision/data/futures/um/{freq}/markPriceKlines/{a}/1h/{a}-1h-{p}.zip":raise ValueError("ORACLE_SOURCE_URL")
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            if z.namelist()!=[f"{a}-1h-{p}.csv"]:raise ValueError("ORACLE_MEMBER")
            rows=z.read(z.namelist()[0]).decode("utf-8-sig").splitlines()
        for j,line in enumerate(rows):
            cells=next(csv.reader([line]))
            if j==0 and not cells[0].isdigit():
                if cells[0].lower().replace(" ","_") not in ("open_time","opentime"):raise ValueError("ORACLE_HEADER")
                continue
            ts=int(cells[0]);v=tuple(map(Decimal,cells[1:5]));o,h,l,c=v
            if len(v)!=4 or not START<=ts<END or ts%H or not datetime.datetime.fromtimestamp(ts/1000,datetime.timezone.utc).strftime("%Y-%m-%d").startswith(p) or not all(x.is_finite() and x>0 for x in v) or not l<=min(o,c)<=max(o,c)<=h:raise ValueError("ORACLE_BAR")
            if ts in result[a] and result[a][ts]!=v:raise ValueError("ORACLE_CONFLICT")
            result[a][ts]=v
    expected_months={(a,p) for a in A for p in ("2022-12",*[f"{y}-{m:02}" for y in (2023,2024,2025) for m in range(1,13)])}
    if months!=expected_months:raise ValueError("ORACLE_MONTH_COVERAGE")
    for a,b in result.items():
        if set(b)!=set(range(START,END,H)):raise ValueError("ORACLE_HOUR_COVERAGE")
    return result
def audit(root,funding):
    root=Path(root).resolve();funding=Path(funding).resolve()
    if "v98_independent" not in root.parts or "v98_independent" not in funding.parts:raise ValueError("ORACLE_NAMESPACE")
    receipt=json.loads((root/"source-receipt.json").read_bytes())
    if receipt["exact_settlement_mark"] is not False or receipt["pnl_computed"] is not False or receipt["holdout_accessed"] is not False or receipt["promotion_eligible"] is not False:raise ValueError("ORACLE_SCOPE")
    manifest_raw=(funding/"funding_manifest.json").read_bytes()
    if sha(manifest_raw)!="f33094dfc065aa862a529d46f36e15f8a418ab085780214a0423488d2ff49622":raise ValueError("ORACLE_NATIVE_PIN")
    manifest=json.loads(manifest_raw);books=candle_book(root,receipt);expected={}
    for a in A:
        p=root/(a+"_mark_1h.csv");raw=p.read_bytes()
        if sha(raw)!=receipt["mark_csv_sha256"][a]:raise ValueError("ORACLE_MARK_RECEIPT_HASH")
        rows=csv.DictReader(io.StringIO(raw.decode()))
        seen=set()
        for r in rows:
            t=int(r["open_time_ms"]);v=tuple(Decimal(r[k]) for k in ("open","high","low","close"))
            if t in seen or v!=books[a][t]:raise ValueError("ORACLE_MARK_CANONICAL")
            seen.add(t)
        if len(seen)!=27048:raise ValueError("ORACLE_MARK_CANONICAL_COUNT")
        raw=(funding/(a+"_native_funding.csv")).read_bytes()
        if sha(raw)!=manifest["assets"][a]["sha256"]:raise ValueError("ORACLE_RATE_FILE_PIN")
        for row in csv.DictReader(io.StringIO(raw.decode())):
            raw_time=int(row["funding_time_ms"]);t=raw_time-raw_time%H
            if raw_time-t>=1000 or (a,t) in expected:raise ValueError("ORACLE_FUNDING_CLOCK")
            bars=[books[a][t]]
            if t!=START:bars.append(books[a][t-H])
            expected[a,t]=(raw_time,row["funding_rate"],min(v[2] for v in bars),max(v[1] for v in bars),str(t-H) if t!=START else "",str(t==START).lower())
    raw=(root/"funding-mark-envelope.csv").read_bytes()
    if sha(raw)!=receipt["event_csv_sha256"]:raise ValueError("ORACLE_EVENT_RECEIPT_HASH")
    seen=set()
    for r in csv.DictReader(io.StringIO(raw.decode())):
        k=(r["asset"],int(r["funding_time_ms"]))
        v=(int(r["raw_funding_time_ms"]),r["native_rate"],Decimal(r["mark_lower"]),Decimal(r["mark_upper"]),r["preceding_hour_ms"],r["left_censored"])
        if k in seen or v!=expected[k]:raise ValueError("ORACLE_EVENT")
        seen.add(k)
    if seen!=set(expected) or len(seen)!=13524:raise ValueError("ORACLE_EVENT_COVERAGE")
    out={"status":"SOURCE_ONLY_INDEPENDENT_RAW_ARCHIVE_ORACLE_PASS","asset_hours":108192,"native_events":13524,"exact_settlement_mark":False,"pnl_computed":False,"holdout_accessed":False,"promotion_eligible":False,"event_csv_sha256":sha(raw)}
    (root/"independent-source-receipt.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n");print(json.dumps(out,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--funding",required=True);x=p.parse_args();audit(x.root,x.funding)
