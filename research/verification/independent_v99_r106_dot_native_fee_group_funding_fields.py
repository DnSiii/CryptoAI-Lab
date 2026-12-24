"""Original public native fee-group + predicted/realized funding semantic witness.
No private account endpoint, no account tier inference, no cashflow calculation.
"""
import hashlib,json,sys
from decimal import Decimal
from pathlib import Path
from research.tools import v99_r106_dot_native_bundle_gate as bundle
from research.tools import v99_r106_dot_okx_public_evidence as native
from research.tools import v99_r106_okx_prospective_receipt as okx
def main(root,out):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    b=bundle.audit(root);assert b==json.loads((root/"bundle_manifest.json").read_text())
    assert b["capture_bucket_utc"]=="2026-12-24T18"
    rates=native.audit(root/"native")
    result={}
    for inst in okx.INSTS:
        p=root/"terms"/("metadata_"+inst+".raw.json")
        raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==b["raw_manifest_file_hashes"]["terms/"+p.name]
        data=json.loads(raw)
        assert data["code"]=="0" and len(data["data"])==1
        d=data["data"][0];assert d["instId"]==inst and d["ctType"]=="linear" and d["settleCcy"]=="USDT"
        group=d.get("groupId")
        if group not in (None,"") and (not isinstance(group,str) or not group.isdecimal()):raise ValueError("invalid native fee group identifier")
        events=rates["symbols"][inst]["actual_rates"]
        differences=[Decimal(e["actual_public_rate"])-Decimal(e["predicted_rate"]) for e in events]
        result[inst]=dict(public_instrument_groupId=group,group_id_original_field_present="groupId" in d,
                          contract_terms={k:d.get(k) for k in ("ctVal","ctValCcy","ctMult","lotSz","tickSz","minSz","settleCcy","uly")},
                          actual_public_and_predicted_fields_paired=len(events),
                          observed_predicted_vs_realized_nonidentical=sum(x!=0 for x in differences),
                          maximum_observed_absolute_rate_difference=str(max(map(abs,differences))),
                          observed_event_time_first=events[0]["funding_time_utc"],observed_event_time_last=events[-1]["funding_time_utc"],
                          original_contract_metadata_sha256=hashlib.sha256(raw).hexdigest())
    report=dict(status="DATA_ONLY_NATIVE_PUBLIC_FEE_GROUP_AND_FUNDING_SEMANTIC_FIELDS",
                source_bucket=b["capture_bucket_utc"],source_close=b["latest_market_close_utc"],instruments=result,
                native_account_fee_tier_authenticated=False,private_account_query_performed=False,account_actual_fill_fee_authenticated=False,
                archived_funding_rate_field_realized_vs_predicted_bound=False,position_settled_cashflow_authenticated=False,
                exact_settlement_mark_authenticated=False,economic_trials=0,orders_enabled=False,holdout_accessed=False,
                promotion_authorized=False,new_financial_epoch_created=False)
    (out/"public_fee_group_funding_field_witness.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n");print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main(*sys.argv[1:])
