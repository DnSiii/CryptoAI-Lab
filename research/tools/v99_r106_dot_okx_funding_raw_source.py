"""Bounded read-only original public OKX historical funding archive source acquisition.

No economic trial. Does not equate public rate, realized account cashflow, settlement
mark or native execution. Reuses original metadata artifact and exact UTC+8 months
wholly inside sealed TRAIN. Never fetches a validation or holdout month.
"""
import argparse,csv,gzip,hashlib,io,json,re,time,zipfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,urlopen
from decimal import Decimal
ZONE=timezone(timedelta(hours=8))
START=datetime(2021,12,9,tzinfo=timezone.utc)
END=datetime(2023,10,1,tzinfo=timezone.utc)
CAP=2_000_000
UNCOMP_CAP=12_000_000
ASSETS={"BTC-USDT","ETH-USDT"}
MONTHS={f"{y:04d}-{m:02d}" for y,m in [(2022,i) for i in range(1,13)]+[(2023,i) for i in range(1,10)]}
def sha(b):return hashlib.sha256(b).hexdigest()
def unpack(raw):
    if raw.startswith(b'PK'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=[i for i in z.infolist() if not i.is_dir()]
            if len(infos)!=1 or infos[0].file_size>UNCOMP_CAP:raise ValueError("ZIP member count/size")
            i=infos[0]
            if Path(i.filename).name!=i.filename:raise ValueError("unsafe zip member name")
            return i.filename,z.read(i)
    if raw[:2]==b'\x1f\x8b':
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            b=f.read(UNCOMP_CAP+1)
        if len(b)>UNCOMP_CAP:raise ValueError("gzip limit")
        return "(gzip member)",b
    raise ValueError("expected original compressed archive")
def main(metadata,out):
    metadata=Path(metadata);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    census=json.loads((metadata/"metadata_census.json").read_text())
    listing={}; results=[]
    for w in range(3):
        key=f"swap_funding_{w}"; raw=(metadata/(key+".raw.json")).read_bytes()
        assert sha(raw)==census["records"][key]["raw_sha256"]
        q=json.loads(raw);assert q["code"]=="0"
        for group in q["data"]:
            assert group["dateAggrType"]=="monthly"
            for d in group["details"]:
                assert d["instType"]=="SWAP" and d["instFamily"] in ASSETS
                asset=d["instFamily"]
                for f in d["groupDetails"]:
                    dt=datetime.fromtimestamp(int(f.get("dateTs",f.get("dataTs")))/1000,ZONE)
                    month=dt.strftime("%Y-%m")
                    if month not in MONTHS:continue
                    filename=f["filename"];u=urlsplit(f["url"])
                    assert u.scheme=="https" and u.hostname=="static.okx.com" and u.username is None and u.password is None
                    assert Path(filename).name==filename and re.fullmatch(r"[A-Za-z0-9_.-]+",filename)
                    key2=(asset,month)
                    assert key2 not in listing
                    listing[key2]=f
    assert set(listing)=={(a,m) for a in ASSETS for m in MONTHS}
    for (asset,month),item in sorted(listing.items()):
        url=item["url"];name=f"{asset}_{month}_{item['filename']}";r=dict(asset=asset,month_local_utc_plus_8=month,original_filename=item["filename"],source_url=url,requested_utc=datetime.now(timezone.utc).isoformat())
        try:
            assert Decimal(item["sizeMB"])>=0 and Decimal(item["sizeMB"])<=Decimal(2)
            with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/octet-stream"}),timeout=30) as resp:
                if resp.status!=200 or urlsplit(resp.geturl()).hostname!="static.okx.com":raise ValueError("wrong official archive response")
                raw=resp.read(CAP+1)
            if not raw or len(raw)>CAP:raise ValueError("compressed size limit")
            member,decoded=unpack(raw)
            txt=decoded.decode("utf-8-sig")
            reader=csv.reader(io.StringIO(txt))
            header=next(reader)
            if any(len(k)>100 or not k for k in header) or len(set(header))!=len(header):raise ValueError("invalid header")
            rows=list(reader)
            if not rows or any(len(z)!=len(header) for z in rows):raise ValueError("invalid CSV rows")
            # No inference about position funding, rates or timestamp columns from unknown schema.
            # Retain original compressed bytes and exact header for separate causal parser.
            (out/name).write_bytes(raw)
            r.update(status="ORIGINAL_PUBLIC_FUNDING_ARCHIVE_BYTES_OBSERVED",archive_file=name,archive_sha256=sha(raw),compressed_bytes=len(raw),member_name=member,member_sha256=sha(decoded),member_bytes=len(decoded),header=header,rows=len(rows))
        except Exception as exc:
            r.update(status="SOURCE_PAYLOAD_UNAVAILABLE_OR_VETO",error=str(exc)[:250])
        r["received_utc"]=datetime.now(timezone.utc).isoformat();results.append(r)
        time.sleep(.6)
    success=[x for x in results if x["status"]=="ORIGINAL_PUBLIC_FUNDING_ARCHIVE_BYTES_OBSERVED"]
    report=dict(status="DATA_ONLY_PUBLIC_FUNDING_ARCHIVE_ACQUISITION",expected_archives=42,original_archives_observed=len(success),rows_observed=sum(x["rows"] for x in success),results=results,
                train_coverage_complete=False,rate_semantics_independently_verified=False,position_funding_cashflows_authenticated=False,exact_settlement_mark_authenticated=False,native_fee_tier_authenticated=False,
                historical_fills_authenticated=False,economic_trials=0,validation_opened=False,holdout_accessed=False,real_orders_enabled=False,promotion_authorized=False)
    (out/"funding_archive_receipts.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},sort_keys=True))
    print(json.dumps({"headers":sorted(set(tuple(r["header"]) for r in success)),"errors":[(r["asset"],r["month_local_utc_plus_8"],r["error"]) for r in results if r not in success],
                    "bytes":sum(r["compressed_bytes"] for r in success)},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--metadata",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.metadata,a.out)
