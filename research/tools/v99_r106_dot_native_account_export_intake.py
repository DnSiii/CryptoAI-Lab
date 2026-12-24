"""Offline OKX existing-account export structural intake. No networking or orders."""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

UTC=timezone.utc
TRAIN_START=datetime(2021,12,9,tzinfo=UTC)
TRAIN_END=datetime(2023,10,1,tzinfo=UTC)
FORWARD_START=datetime(2026,12,24,16,tzinfo=UTC)
INSTS=("BTC-USDT-SWAP","ETH-USDT-SWAP","SOL-USDT-SWAP","XRP-USDT-SWAP","DOGE-USDT-SWAP")
FEE_ENDPOINT="/api/v5/account/trade-fee"
FILL_ENDPOINT="/api/v5/trade/fills-history"
BILL_ENDPOINTS=("/api/v5/account/bills","/api/v5/account/bills-archive")
MAX_FILE=20_000_000
MAX_TOTAL=100_000_000
MANIFEST_KEYS={"schema","dataset_id","account_subject_ref","environment","source_scope",
               "window_start_utc","window_end_exclusive_utc","as_of_utc",
               "custody_mode","owner_authorization_attested","receipts"}
RECEIPT_KEYS={"kind","endpoint","params","page_index","raw_path","raw_sha256",
              "requested_utc","received_utc","account_subject_ref","environment"}
FORBIDDEN_KEYS={"apikey","secretkey","apisecret","passphrase","authorization","accesstoken",
                "refreshtoken","cookie","setcookie","requestheaders","okaccesskey",
                "okaccesssign","okaccesspassphrase","privatekey","password","uid","accountid",
                "userid","email","phone","address"}

class Veto(ValueError):
    """Only fixed nonprivate error code, never offending source value."""

def need(expr,code):
    if not expr:raise Veto(code)

def obj(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"DUPLICATE_JSON_KEY")
        out[k]=v
    return out

def no_constant(_):raise Veto("NONFINITE_JSON_CONSTANT")
def load(raw):
    try:return json.loads(raw,object_pairs_hook=obj,parse_constant=no_constant)
    except Veto:raise
    except (UnicodeError,ValueError,TypeError):raise Veto("MALFORMED_JSON") from None

def no_secrets(value):
    if isinstance(value,dict):
        for k,v in value.items():
            normalized=re.sub(r"[^a-z0-9]","",k.lower())
            need(normalized not in FORBIDDEN_KEYS,"SECRET_OR_IDENTITY_FIELD_FORBIDDEN")
            no_secrets(v)
    elif isinstance(value,list):
        for v in value:no_secrets(v)

def digest(b):return hashlib.sha256(b).hexdigest()
def hexstr(v,n):return isinstance(v,str) and bool(re.fullmatch(r"[0-9a-f]{"+str(n)+r"}",v))
def text(v,maxlen=128):
    return isinstance(v,str) and len(v)<=maxlen and all(c.isprintable() for c in v)

def dt(v):
    need(isinstance(v,str),"INVALID_UTC_TIME")
    try:d=datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError:raise Veto("INVALID_UTC_TIME") from None
    need(d.utcoffset()==timedelta(0),"EXPLICIT_UTC_REQUIRED")
    return d.astimezone(UTC)

def epoch(d):
    delta=d-datetime(1970,1,1,tzinfo=UTC)
    need(delta.microseconds%1000==0,"MILLISECOND_WINDOW_BOUNDARY_REQUIRED")
    return delta.days*86400000+delta.seconds*1000+delta.microseconds//1000

def ms(v):
    need(isinstance(v,str) and len(v)==13 and v.isdecimal(),"INVALID_SOURCE_UNIX_MS")
    return int(v)

def number(v,positive=False):
    need(isinstance(v,str) and len(v)<=128,"INVALID_DECIMAL_FIELD")
    try:d=Decimal(v)
    except InvalidOperation:raise Veto("INVALID_DECIMAL_FIELD") from None
    need(d.is_finite() and (not positive or d>0),"INVALID_DECIMAL_FIELD")
    return d

def numeric_id(v,allow_negative=False):
    need(isinstance(v,str) and bool(re.fullmatch(r"-?[0-9]{1,32}" if allow_negative else r"[0-9]{1,32}",v)),"INVALID_NATIVE_RECORD_ID")
    return v

def rawfile(root,rel,cap=MAX_FILE):
    need(isinstance(rel,str) and bool(re.fullmatch(r"raw/[A-Za-z0-9_-]{1,80}\.json",rel)),"UNSAFE_RAW_PATH")
    p=root/rel
    need(not (root/"raw").is_symlink() and not p.is_symlink() and p.is_file(),"MISSING_OR_LINKED_RAW_BODY")
    need(p.resolve().parent==root.resolve()/"raw","UNSAFE_RAW_PATH")
    need(p.stat().st_size<=cap,"RAW_FILE_LIMIT")
    return p.read_bytes()

def valid_manifest(root,now):
    need(not any((p/".git").exists() for p in (root.resolve(),*root.resolve().parents)),"PRIVATE_INPUT_INSIDE_GIT_WORKTREE_FORBIDDEN")
    p=root/"manifest.json"
    need(not root.is_symlink() and not p.is_symlink() and p.is_file(),"MISSING_OR_LINKED_MANIFEST")
    need(p.stat().st_size<=2_000_000,"MANIFEST_SIZE_LIMIT")
    raw=p.read_bytes();m=load(raw)
    need(isinstance(m,dict) and set(m)==MANIFEST_KEYS,"MANIFEST_SCHEMA_KEYS")
    no_secrets(m)
    need(m["schema"]=="V99_R106_OKX_ACCOUNT_EXPORT_INTAKE_V1","MANIFEST_SCHEMA_VERSION")
    need(hexstr(m["dataset_id"],32) and hexstr(m["account_subject_ref"],64),"OPAQUE_CUSTODY_IDENTIFIERS_REQUIRED")
    need(m["environment"] in ("DEMO","LIVE"),"INVALID_ENVIRONMENT")
    need(m["custody_mode"]=="OWNER_AUTHORIZED_EXISTING_READONLY_EXPORT" and m["owner_authorization_attested"] is True,"OWNER_CUSTODY_ATTESTATION_REQUIRED")
    start,end,asof=map(dt,(m["window_start_utc"],m["window_end_exclusive_utc"],m["as_of_utc"]))
    need(start<end<=asof<=now+timedelta(seconds=60),"INVALID_WINDOW_OR_ASOF")
    if m["source_scope"]=="TRAIN_HISTORICAL":
        need(TRAIN_START<=start<end<=TRAIN_END,"SEALED_PARTITION_VETO")
    elif m["source_scope"]=="PROSPECTIVE_NATIVE_SOURCE":
        need(FORWARD_START<=start<end<=asof,"SEALED_PARTITION_VETO")
    else:raise Veto("UNKNOWN_SOURCE_SCOPE")
    need(isinstance(m["receipts"],list) and 0<len(m["receipts"])<=512,"INVALID_RECEIPT_COUNT")
    return m,epoch(start),epoch(end),asof,digest(raw)

def validate_query(r,start,end):
    kind=r["kind"];ep=r["endpoint"];p=r["params"]
    need(isinstance(p,dict) and all(isinstance(k,str) and isinstance(v,str) for k,v in p.items()),"QUERY_PARAMS_MUST_BE_STRING_MAP")
    need(p.get("instType")=="SWAP","NON_NATIVE_SWAP_QUERY")
    if kind=="fee":
        need(ep==FEE_ENDPOINT and set(p)=={"instType","instFamily"} and r["page_index"]==0,"INVALID_FEE_QUERY")
        inst=p["instFamily"]+"-SWAP";need(inst in INSTS,"UNAPPROVED_INSTRUMENT")
        return inst,None,None
    keys={"instType","instId","begin","end","limit"}
    subtype=None
    if kind=="funding_bill":
        need(ep in BILL_ENDPOINTS,"INVALID_BILL_QUERY")
        keys.update(("subType","ccy"))
        subtype=p.get("subType")
        need(subtype in ("173","174") and p.get("ccy")=="USDT","INVALID_FUNDING_SUBTYPE_OR_CURRENCY")
    elif kind=="fill":
        need(ep==FILL_ENDPOINT,"INVALID_FILL_QUERY")
    else:raise Veto("UNAPPROVED_RECEIPT_KIND")
    need(set(p)==keys or set(p)==keys|{"after"},"UNAPPROVED_QUERY_PARAMETER")
    inst=p.get("instId");need(inst in INSTS,"UNAPPROVED_INSTRUMENT")
    need(p["begin"]==str(start) and p["end"]==str(end-1),"QUERY_SEALED_WINDOW_MISMATCH")
    need(p["limit"].isdecimal() and 1<=int(p["limit"])<=100,"INVALID_PAGE_LIMIT")
    if "after" in p:numeric_id(p["after"])
    return inst,subtype,int(p["limit"])

def fee_row(row,received_ms):
    need(row.get("instType")=="SWAP" and text(row.get("level"),32) and bool(row["level"]),"INVALID_ACCOUNT_FEE_TIER_FIELDS")
    t=ms(row.get("ts"))
    need(t<=received_ms and received_ms-t<=86400000,"STALE_OR_FUTURE_FEE_RESPONSE")
    groups=row.get("feeGroup")
    need(isinstance(groups,list) and len(groups)<=32 and all(isinstance(g,dict) for g in groups),"INVALID_FEE_GROUP_SET")
    group_ids=[g.get("groupId") for g in groups]
    need(all(isinstance(g,str) and g.isdecimal() for g in group_ids),"INVALID_FEE_GROUP_SET")
    need(len(set(group_ids))==len(group_ids) and group_ids.count("4")==1,"NATIVE_GROUP4_REQUIRED")
    group=groups[group_ids.index("4")]
    need(abs(number(group.get("maker")))<=1 and abs(number(group.get("taker")))<=1,"INVALID_FEE_RATE_UNIT")
    return t

def within(t,start,end,received):
    need(start<=t<end and t<=received,"SOURCE_EVENT_OUTSIDE_DECLARED_WINDOW")
def fill_row(row,inst,start,end,received):
    need(row.get("instType")=="SWAP" and row.get("instId")==inst,"FOREIGN_FILL_INSTRUMENT")
    filltime=ms(row.get("fillTime"));recordtime=ms(row.get("ts"))
    within(filltime,start,end,received);within(recordtime,start,end,received)
    need(filltime<=recordtime,"FILL_RECORD_TIME_PRECEDES_EXECUTION")
    bid=numeric_id(row.get("billId"));tid=numeric_id(row.get("tradeId"),True)
    ordid=row.get("ordId");need(ordid=="" or (isinstance(ordid,str) and bool(re.fullmatch(r"[0-9]{1,32}",ordid))),"INVALID_ORDER_ID")
    need(row.get("side") in ("buy","sell") and row.get("posSide") in ("net","long","short"),"INVALID_FILL_SIDE")
    need(row.get("execType") in ("M","T",""),"UNKNOWN_EXECUTION_TYPE")
    number(row.get("fillPx"),True);number(row.get("fillSz"),True);number(row.get("fee"))
    need(text(row.get("feeCcy"),20) and bool(row["feeCcy"]),"MISSING_ACTUAL_FEE_CURRENCY")
    return bid,tid

def bill_row(row,inst,subtype,start,end,received):
    need(row.get("instType")=="SWAP" and row.get("instId")==inst,"FOREIGN_FUNDING_BILL_INSTRUMENT")
    need(row.get("subType")==subtype and row.get("ccy")=="USDT","FOREIGN_FUNDING_SUBTYPE_OR_CURRENCY")
    t=ms(row.get("ts"));within(t,start,end,received)
    bid=numeric_id(row.get("billId"))
    number(row.get("px"),True);number(row.get("sz"),True)
    p=number(row.get("pnl"));number(row.get("fee"));number(row.get("balChg"));number(row.get("posBalChg"))
    need((p<=0 if subtype=="173" else p>=0),"FUNDING_SUBTYPE_PNL_SIGN_MISMATCH")
    need(row.get("mgnMode") in ("isolated","cross",""),"INVALID_FUNDING_MARGIN_MODE")
    return bid,p!=0

def validate(root,now=None):
    root=Path(root);now=now or datetime.now(UTC)
    m,start,end,asof,manifest_hash=valid_manifest(root,now)
    used_paths=set();raw_hashes=[];total=0;groups=defaultdict(list)
    observed_fee=set();fill_bills=set();fill_trades=set();fund_bills=set();count=Counter()
    fills_by_inst=Counter();bills_by_inst=Counter();funding_nonzero=0
    for r in m["receipts"]:
        need(isinstance(r,dict) and set(r)==RECEIPT_KEYS,"RECEIPT_SCHEMA_KEYS")
        need(r["account_subject_ref"]==m["account_subject_ref"] and r["environment"]==m["environment"],"MIXED_ACCOUNT_OR_ENVIRONMENT")
        requested,received=map(dt,(r["requested_utc"],r["received_utc"]))
        need(requested<=received<=asof and received-requested<=timedelta(minutes=10),"RECEIPT_TIME_ORDER_OR_SCOPE")
        need(type(r["page_index"]) is int and 0<=r["page_index"]<=511,"INVALID_PAGE_ORDINAL")
        inst,subtype,limit=validate_query(r,start,end)
        if r["kind"]!="fee":need(int(requested.timestamp()*1000)>=end,"EXISTING_RECORD_QUERY_MUST_FOLLOW_WINDOW_END")
        rel=r["raw_path"];need(isinstance(rel,str) and rel not in used_paths,"DUPLICATE_RAW_PATH")
        used_paths.add(rel);need(hexstr(r["raw_sha256"],64),"INVALID_RAW_HASH")
        raw=rawfile(root,rel);total+=len(raw);need(total<=MAX_TOTAL,"TOTAL_RAW_BYTES_LIMIT")
        need(digest(raw)==r["raw_sha256"],"ORIGINAL_RAW_SHA256_MISMATCH")
        raw_hashes.append(r["raw_sha256"])
        payload=load(raw);no_secrets(payload)
        need(isinstance(payload,dict) and set(payload)=={"code","msg","data"} and payload.get("code")=="0" and payload.get("msg")=="" and isinstance(payload.get("data"),list),"NOT_SUCCESSFUL_ORIGINAL_RESPONSE")
        rows=payload["data"];need(all(isinstance(row,dict) for row in rows),"NATIVE_RESPONSE_ROW_SCHEMA")
        received_ms=int(received.timestamp()*1000)
        kind=r["kind"]
        if kind=="fee":
            need(inst not in observed_fee and len(rows)==1,"DUPLICATE_OR_INVALID_FEE_RECEIPT")
            fee_row(rows[0],received_ms);observed_fee.add(inst);count["fee_receipts"]+=1
            continue
        need(len(rows)<=limit,"NATIVE_PAGE_SIZE_OVERFLOW")
        ids=[]
        for row in rows:
            if kind=="fill":
                bid,tid=fill_row(row,inst,start,end,received_ms)
                need(bid not in fill_bills and (inst,tid) not in fill_trades,"DUPLICATE_NATIVE_FILL_ID")
                fill_bills.add(bid);fill_trades.add((inst,tid));fills_by_inst[inst]+=1
            else:
                bid,nonzero=bill_row(row,inst,subtype,start,end,received_ms)
                need(bid not in fund_bills,"DUPLICATE_NATIVE_FUNDING_BILL")
                fund_bills.add(bid);bills_by_inst[inst]+=1;funding_nonzero+=int(nonzero)
            ids.append(bid)
        if ids:need(all(int(a)>int(b) for a,b in zip(ids,ids[1:])),"NATIVE_PAGE_CURSOR_ORDER")
        group=(kind,inst,subtype,r["endpoint"],limit)
        groups[group].append((r["page_index"],r["params"].get("after"),ids,received,requested))
        count[kind+"_receipts"]+=1
    need(not (fill_bills&fund_bills),"FILL_AND_FUNDING_BILL_ID_COLLISION")
    page_summaries=[];group_keys=set()
    for (kind,inst,subtype,endpoint,limit),pages in sorted(groups.items(),key=lambda x:str(x[0])):
        key=(kind,inst,subtype);need(key not in group_keys,"OVERLAPPING_PAGE_GROUPS")
        group_keys.add(key)
        pages.sort(key=lambda x:x[0]);prev=None
        for idx,(ordinal,cursor,ids,received,requested) in enumerate(pages):
            need(ordinal==idx,"NONCONTIGUOUS_PAGE_ORDINAL")
            if idx==0:need(cursor is None,"FIRST_PAGE_CURSOR_FORBIDDEN")
            else:
                need(prev is not None and len(prev[2])==limit and cursor==prev[2][-1] and requested>=prev[3] and received>=requested,"BROKEN_OR_REDUNDANT_CURSOR_CHAIN")
                if ids:need(int(ids[0])<int(cursor),"NONADVANCING_PAGE_CURSOR")
            prev=(ordinal,cursor,ids,received,requested)
        terminal=len(pages[-1][2])<limit
        page_summaries.append(dict(kind=kind,instrument=inst,subtype=subtype,
                                   page_count=len(pages),observed_row_count=sum(len(p[2]) for p in pages),
                                   short_final_page_observed=terminal))
    expected={("fill",i,None) for i in INSTS}|{("funding_bill",i,s) for i in INSTS for s in ("173","174")}
    # Even complete request pagination cannot prove history completeness, authenticated
    # exchange identity, actual strategy ownership, exact eligible position, or promotion.
    result=dict(schema="V99_R106_OKX_ACCOUNT_EXPORT_REDACTED_INTAKE_REPORT_V1",
                status="STRUCTURAL_INTAKE_VALID_EXTERNAL_AUTHENTICATION_STILL_REQUIRED",
                source_scope=m["source_scope"],environment=m["environment"],
                declared_window_start_utc=m["window_start_utc"],declared_window_end_exclusive_utc=m["window_end_exclusive_utc"],declared_as_of_utc=m["as_of_utc"],
                custody_assertion_present=True,custody_assertion_independently_verified=False,
                original_response_hashes_verified=True,original_receipt_count=len(raw_hashes),
                raw_hashes=sorted(raw_hashes),manifest_sha256=manifest_hash,
                current_fee_group4_receipt_count=len(observed_fee),current_fee_receipts_all_five=len(observed_fee)==5,
                existing_fill_row_count=len(fill_bills),existing_funding_bill_row_count=len(fund_bills),
                nonzero_funding_pnl_row_count=funding_nonzero,observed_fill_rows_by_instrument={i:fills_by_inst[i] for i in INSTS},
                observed_funding_rows_by_instrument={i:bills_by_inst[i] for i in INSTS},
                observed_pagination_groups=page_summaries,
                omitted_expected_query_groups=len(expected-group_keys),
                all_expected_query_groups_short_terminal_observed=group_keys==expected and all(g["short_final_page_observed"] for g in page_summaries),
                actual_account_tier_independently_authenticated=False,official_account_fills_independently_authenticated=False,
                historical_fee_schedule_authenticated=False,complete_train_source_authenticated=False,
                source_funding_bill_fields_structurally_present=bool(fund_bills),
                exact_settlement_mark_independently_authenticated=False,
                position_funding_cashflows_independently_authenticated=False,
                position_eligibility_and_side_independently_authenticated=False,
                no_existing_fills_claimed=False,full_venue_history_complete=False,
                network_access_performed=False,orders_enabled=False,economic_trials=0,validation_opened=False,
                holdout_accessed=False,promotion_authorized=False,paper_publication_authorized=False,
                new_financial_epoch_created=False,raw_account_ids_amounts_exported=False)
    return result

def main():
    ap=argparse.ArgumentParser(description="Offline structural intake; no account/network access")
    ap.add_argument("--private-root",type=Path,required=True)
    ap.add_argument("--redacted-output",type=Path,required=True)
    a=ap.parse_args()
    try:
        out=a.redacted_output
        # Refuse writing into input custody tree or replacing any prior report.
        need(not out.exists() and not out.is_symlink() and out.parent.is_dir(),"OUTPUT_ALREADY_EXISTS_OR_UNSAFE")
        need(not out.parent.is_symlink() and a.private_root.resolve() not in out.resolve().parents,"OUTPUT_MUST_BE_SEPARATE_FROM_PRIVATE_INPUT")
        result=validate(a.private_root)
        fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(json.dumps(result,sort_keys=True,indent=2)+"\n")
        print("STRUCTURAL_INTAKE_VALID_REDACTED_REPORT_CREATED_NO_FINANCIAL_AUTHORITY")
    except Veto as e:
        print("OFFLINE_INTAKE_VETO:"+str(e),file=sys.stderr);raise SystemExit(2)
    except Exception:
        print("OFFLINE_INTAKE_VETO:UNEXPECTED_INPUT_OR_IO_ERROR",file=sys.stderr);raise SystemExit(2)
if __name__=="__main__":main()
