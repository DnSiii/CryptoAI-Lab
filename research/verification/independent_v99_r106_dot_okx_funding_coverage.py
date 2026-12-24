"""Independently reconcile original public funding CSV bytes into observed event coverage.

No rate semantics beyond source field label, no synthetic 8h rate, no account
cashflow or execution proof, no strategy. Nominal 8h reference only, provider
can vary intervals; absence is archive gap not proof event missing from venue.
"""
import csv,hashlib,io,json,sys,zipfile,gzip
from collections import Counter
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from pathlib import Path
START=datetime(2021,12,9,tzinfo=timezone.utc)
END=datetime(2023,10,1,tzinfo=timezone.utc)
HOUR=timedelta(hours=1)
LOCAL=timezone(timedelta(hours=8))
ASSETS=("BTC-USDT","ETH-USDT")
def digest(b):return hashlib.sha256(b).hexdigest()
def parse_time(s):
    if s.isdecimal() and len(s)==13:
        return datetime.fromtimestamp(int(s)/1000,timezone.utc),"unix_ms"
    try:d=datetime.fromisoformat(s.replace("Z","+00:00"))
    except ValueError:raise ValueError("unrecognized archive funding_time format:"+repr(s))
    if d.tzinfo is None:raise ValueError("archive funding_time timezone not explicit:"+repr(s))
    return d.astimezone(timezone.utc),"ISO_with_explicit_offset"
def read_archive(raw):
    if raw.startswith(b"PK"):
        z=zipfile.ZipFile(io.BytesIO(raw))
        files=[x for x in z.infolist() if not x.is_dir()]
        if len(files)!=1 or files[0].file_size>12_000_000:raise ValueError("archive limits")
        return z.read(files[0])
    if raw.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:data=f.read(12_000_001)
        if len(data)>12_000_000:raise ValueError("gzip limits")
        return data
    raise ValueError("original archive compression required")
def main(source,out):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((source/"funding_archive_receipts.json").read_bytes())
    assert manifest["original_archives_observed"]==42 and manifest["economic_trials"]==0 and manifest["validation_opened"] is False and manifest["holdout_accessed"] is False
    observations={a:{} for a in ASSETS};monthly={a:{} for a in ASSETS};formats=Counter();duplicates=Counter();mismatch=[];rows=0
    for rec in manifest["results"]:
        a=rec["asset"];mo=rec["month_local_utc_plus_8"];assert a in ASSETS and mo not in monthly[a]
        if rec["status"]!="ORIGINAL_PUBLIC_FUNDING_ARCHIVE_BYTES_OBSERVED":raise ValueError("source archive unavailable")
        file=source/rec["archive_file"]
        assert file.parent==source and file.is_file()
        raw=file.read_bytes();assert digest(raw)==rec["archive_sha256"] and len(raw)==rec["compressed_bytes"]
        v=read_archive(raw);assert digest(v)==rec["member_sha256"] and len(v)==rec["member_bytes"]
        reader=csv.DictReader(io.StringIO(v.decode("utf-8-sig")))
        assert reader.fieldnames==["instrument_name","funding_rate","funding_time"]
        events=[]
        for row in reader:
            assert set(row)=={"instrument_name","funding_rate","funding_time"}
            assert row["instrument_name"]==a+"-SWAP", row["instrument_name"]
            dt,fmt=parse_time(row["funding_time"])
            if dt<START or dt>=END:raise ValueError("outside sealed TRAIN timestamp")
            rate=Decimal(row["funding_rate"]);assert rate.is_finite()
            if dt.astimezone(LOCAL).strftime("%Y-%m")!=mo:
                mismatch.append({"asset":a,"declared_month":mo,"observed_utc":dt.isoformat()})
            if dt in observations[a]:
                if observations[a][dt]!=rate:raise ValueError("conflicting duplicate public funding rate")
                duplicates[a]+=1
            observations[a][dt]=rate;events.append(dt);formats[fmt]+=1;rows+=1
        assert len(events)==rec["rows"]
        monthly[a][mo]={"rows":len(events),"first_utc":min(events).isoformat(),"last_utc":max(events).isoformat()}
    reference={START+8*HOUR*i for i in range(int((END-START)/(8*HOUR)))}
    coverage={}
    for a,events in observations.items():
        ts=sorted(events);missing=sorted(reference-set(ts));off=sorted(set(ts)-reference)
        gaps=Counter(str((b-a).total_seconds()/3600) for a,b in zip(ts,ts[1:]))
        coverage[a]=dict(unique_observed_events=len(ts),earliest_utc=ts[0].isoformat(),latest_utc=ts[-1].isoformat(),nominal_8h_reference_count=len(reference),nominal_8h_matched_count=len(set(ts)&reference),
                         nominal_8h_reference_without_observation=len(missing),off_reference_count=len(off),adjacent_observed_gap_hours=dict(gaps),duplicates_identical=duplicates[a],
                         monthly=monthly[a],nominal_8h_missing_utc=[t.isoformat() for t in missing])
        with (out/(a+"_public_rate_observations.csv")).open("w",newline="") as f:
            wr=csv.writer(f);wr.writerow(("source_instrument","observed_funding_time_utc","source_funding_rate_field"))
            for dt in ts:wr.writerow((a+"-SWAP",dt.isoformat(),str(events[dt])))
    shared=set(observations[ASSETS[0]])&set(observations[ASSETS[1]])
    report=dict(status="DATA_ONLY_ORIGINAL_PUBLIC_FUNDING_RATE_FIELD_COVERAGE",source_archive_count=42,raw_rows=rows,formats=dict(formats),declared_local_month_mismatches=mismatch,coverage=coverage,common_observed_times=len(shared),
                expected_reference_is_not_exchange_schedule=True,rate_semantics_realized_vs_predicted_bound=False,
                native_position_cashflows_authenticated=False,exact_settlement_mark_authenticated=False,native_fee_tier_authenticated=False,historical_fills_authenticated=False,
                full_train_source_complete=False,economic_trials=0,validation_opened=False,holdout_accessed=False,orders_enabled=False,promotion_authorized=False)
    (out/"independent_funding_coverage.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({**{k:v for k,v in report.items() if k not in ("coverage","declared_local_month_mismatches")},
             "local_month_mismatch_count":len(mismatch),
             "coverage":{a:{k:v for k,v in c.items() if k not in ("monthly","nominal_8h_missing_utc")} for a,c in coverage.items()}},sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
