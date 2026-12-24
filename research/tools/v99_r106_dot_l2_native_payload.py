"""Probe one deterministic smallest official listed native L2 TRAIN file.

Source-only: no orders, no reconstruction across missing days, no economic
trial. Capped one file by listing size and actual byte count, never a paid source.
"""
import hashlib,json,sys,zipfile,gzip,io,tarfile
from datetime import datetime,timezone
from pathlib import Path
from decimal import Decimal
from urllib.parse import urlsplit
from urllib.request import Request,urlopen
CAP=32_000_000
MEMBER_CAP=300_000_000
START=datetime(2021,12,9,tzinfo=timezone.utc).date()
END=datetime(2023,9,30,tzinfo=timezone.utc).date()
def sha(b):return hashlib.sha256(b).hexdigest()
def main(root,out):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    report=json.loads((root/"full_daily_l2_metadata.json").read_bytes())
    assert report["failed_requests"]==[] and report["economic_trials"]==0
    candidates=[]
    for r in report["records"]:
        assert r["status"]=="DATA_ONLY_METADATA_OBSERVED"
        b=(root/(r["name"]+".raw.json")).read_bytes();assert sha(b)==r["raw_sha256"]
        p=json.loads(b);assert p["code"]=="0"
        for group in p["data"]:
            assert group["dateAggrType"]=="daily"
            for d in group["details"]:
                typ=d["instType"];asset=d["instId"] if typ=="SPOT" else d["instFamily"]
                assert typ in ("SPOT","SWAP") and asset in ("BTC-USDT","ETH-USDT")
                for item in d["groupDetails"]:
                    date=datetime.fromtimestamp(int(item.get("dateTs",item.get("dataTs")))/1000,timezone.utc).date()
                    filename=item["filename"];u=urlsplit(item["url"]);size=Decimal(item["sizeMB"])
                    assert START<=date<=END and u.scheme=="https" and u.hostname=="static.okx.com" and u.username is None and u.password is None and Path(filename).name==filename
                    assert size.is_finite() and size>=0
                    candidates.append((size,typ,asset,date.isoformat(),filename,item["url"],r["name"]))
    candidates.sort()
    assert candidates
    size,typ,asset,date,name,url,receipt=candidates[0]
    result=dict(status="SOURCE_PAYLOAD_NOT_ATTEMPTED",selection_rule="lowest published sizeMB across all original listings, lexical tie-break; unrelated to price or outcome",
                listed_files=len(candidates),selected=dict(size_mb=str(size),type=typ,asset=asset,date_utc=date,filename=name,url=url,metadata_receipt=receipt),
                full_train_l2_complete=False,orders_enabled=False,economic_trials=0,validation_opened=False,holdout_accessed=False,
                executable_historical_fill_proven=False,native_fee_tier_proven=False,promotion_authorized=False)
    try:
        if size>Decimal(30):
            result["status"]="ALL_LISTED_FILES_EXCEED_BOUNDED_SINGLE_FILE_CAP"
        else:
            with urlopen(Request(url,headers={"User-Agent":"CryptoAI-Lab-R106-DATA-Only","Accept":"application/octet-stream"}),timeout=45) as r:
                if r.status!=200 or urlsplit(r.geturl()).hostname!="static.okx.com":raise ValueError("wrong provider source")
                length=r.headers.get("Content-Length")
                result['provider_content_length_bytes']=int(length) if length else None
                if length and int(length)>CAP:raise ValueError("actual content-length exceeds 32MB")
                raw=r.read(CAP+1)
            if not raw or len(raw)>CAP:raise ValueError("bounded byte cap")
            member_names=[]; header_probe=[]
            if raw.startswith(b"PK"):
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    infos=[i for i in z.infolist() if not i.is_dir()]
                    if not infos or len(infos)>8 or sum(i.file_size for i in infos)>MEMBER_CAP:raise ValueError("unexpected archive member bound")
                    for i in infos:
                        if Path(i.filename).name!=i.filename:raise ValueError("nonplain member name")
                        member_names.append({"name":i.filename,"uncompressed_bytes":i.file_size})
                        with z.open(i) as f:
                            line=f.readline(500_000)
                            if not line:raise ValueError("empty member")
                            try:
                                obj=json.loads(line)
                                header_probe.append({"member":i.filename,"first_record_type":type(obj).__name__,"first_record_fields":sorted(obj) if isinstance(obj,dict) else None})
                            except (UnicodeDecodeError,json.JSONDecodeError):
                                header_probe.append({"member":i.filename,"first_record_type":"not a single JSON record","first_line_bytes":len(line)})
            elif raw[:2]==b"\x1f\x8b" and name.endswith(".tar.gz"):
                # Venue reports sizeMB likely in MiB; cap 32 MB decimal for one
                # advertised <30 sizeMB file only. Never extract filesystem paths.
                with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as tar:
                    infos=tar.getmembers()
                    regular=[i for i in infos if i.isfile()]
                    if not regular or len(regular)>8 or sum(i.size for i in regular)>MEMBER_CAP or any(not i.isfile() and not i.isdir() for i in infos):
                        raise ValueError("unsafe/oversized tar members")
                    for i in regular:
                        if Path(i.name).name!=i.name:raise ValueError("nonplain tar member name")
                        member_names.append({"name":i.name,"uncompressed_bytes":i.size})
                        with tar.extractfile(i) as f:
                            line=f.readline(500_000)
                            if not line:raise ValueError("empty member")
                            try:
                                obj=json.loads(line)
                                header_probe.append({"member":i.name,"first_record_type":type(obj).__name__,"first_record_fields":sorted(obj) if isinstance(obj,dict) else None})
                            except (UnicodeDecodeError,json.JSONDecodeError):
                                header_probe.append({"member":i.name,"first_record_type":"not a single JSON record","first_line_bytes":len(line)})
            elif raw[:2]==b"\x1f\x8b":
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                    line=f.readline(500_000)
                    try:obj=json.loads(line);header_probe.append({"first_record_type":type(obj).__name__,"first_record_fields":sorted(obj) if isinstance(obj,dict) else None})
                    except (UnicodeDecodeError,json.JSONDecodeError):header_probe.append({"first_record_type":"not a single JSON record","first_line_bytes":len(line)})
                member_names=[{"name":"gzip member","uncompressed_bytes":None}]
            else:raise ValueError("unrecognized native archive compression")
            path=out/name;path.write_bytes(raw)
            result.update(status="DATA_ONLY_ONE_NATIVE_L2_ORIGINAL_PAYLOAD_OBSERVED",archive_sha256=sha(raw),actual_compressed_bytes=len(raw),members=member_names,
                          schema_probe=header_probe,first_party_http_not_exchange_signed=True,sequence_and_book_reconstruction_verified=False)
    except Exception as exc:result.update(status="SOURCE_PAYLOAD_BLOCKED_OR_INVALID",error=str(exc)[:250])
    (out/"native_l2_payload_receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
