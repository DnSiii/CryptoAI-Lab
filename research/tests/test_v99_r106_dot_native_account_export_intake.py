"""Synthetic structural failure controls only; no account data or PnL."""
import contextlib,hashlib,io,json,stat,tempfile,unittest
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
from pathlib import Path
from research.tools import v99_r106_dot_native_account_export_intake as m

NOW=datetime(2026,12,24,18,10,tzinfo=timezone.utc)
START=m.epoch(datetime(2026,12,24,16,tzinfo=timezone.utc))
END=m.epoch(datetime(2026,12,24,18,tzinfo=timezone.utc))
INST="BTC-USDT-SWAP"
SUBJECT="7"*64
PRIVATE_VALUE="98765432109876543210"
def h(b):return hashlib.sha256(b).hexdigest()

class Fixture:
    def __init__(self,root):
        self.root=Path(root);(self.root/"raw").mkdir()
        self.manifest=dict(schema="V99_R106_OKX_ACCOUNT_EXPORT_INTAKE_V1",dataset_id="3"*32,
         account_subject_ref=SUBJECT,environment="DEMO",source_scope="PROSPECTIVE_NATIVE_SOURCE",
         window_start_utc="2026-12-24T16:00:00Z",window_end_exclusive_utc="2026-12-24T18:00:00Z",
         as_of_utc="2026-12-24T18:04:00Z",custody_mode="OWNER_AUTHORIZED_EXISTING_READONLY_EXPORT",
         owner_authorization_attested=True,receipts=[])
    def add(self,kind,rows,inst=INST,sub=None,limit=100,page=0,after=None):
        name="raw/r"+str(len(self.manifest["receipts"]))+".json"
        if kind=="fee":
            ep=m.FEE_ENDPOINT;p={"instType":"SWAP","instFamily":inst.removesuffix("-SWAP")}
        else:
            ep=m.FILL_ENDPOINT if kind=="fill" else m.BILL_ENDPOINTS[-1]
            p={"instType":"SWAP","instId":inst,"begin":str(START),"end":str(END-1),"limit":str(limit)}
            if kind=="funding_bill":p.update(subType=sub,ccy="USDT")
            if after is not None:p["after"]=after
        payload={"code":"0","msg":"","data":rows};body=json.dumps(payload).encode()
        (self.root/name).write_bytes(body)
        self.manifest["receipts"].append(dict(kind=kind,endpoint=ep,params=p,page_index=page,
            raw_path=name,raw_sha256=h(body),requested_utc=(datetime(2026,12,24,18,1,0,tzinfo=timezone.utc)+timedelta(seconds=page*2)).isoformat(),
            received_utc=(datetime(2026,12,24,18,1,1,tzinfo=timezone.utc)+timedelta(seconds=page*2)).isoformat(),account_subject_ref=SUBJECT,environment="DEMO"))
        return self.manifest["receipts"][-1]
    def mutate_raw(self,index,fn):
        r=self.manifest["receipts"][index];p=self.root/r["raw_path"];d=json.loads(p.read_text());fn(d)
        b=json.dumps(d).encode();p.write_bytes(b);r["raw_sha256"]=h(b)
    def save(self):
        (self.root/"manifest.json").write_text(json.dumps(self.manifest))
    def result(self):
        self.save();return m.validate(self.root,NOW)

def fee():
    return dict(instType="SWAP",level="LvSynthetic",ts=str(END+1000),
        feeGroup=[dict(groupId="4",maker="-0.0002",taker="-0.0005")])
def fill(bill="300",trade=PRIVATE_VALUE,inst=INST):
    return dict(instType="SWAP",instId=inst,billId=bill,tradeId=trade,ordId="1234567890123456789",
        fillTime=str(START+1000),ts=str(START+1001),side="buy",posSide="net",execType="T",
        fillPx="12345.67891",fillSz="0.01",fee="-0.00006172839455",feeCcy="USDT")
def funding(sub="173",bid="200",inst=INST):
    return dict(instType="SWAP",instId=inst,subType=sub,ccy="USDT",billId=bid,ts=str(START+5000),
        px="12345.67891",sz=".01",pnl="-0.000012345678901234" if sub=="173" else "0.000012345678901234",
        fee="0",balChg="0",posBalChg="-0.000012345678901234" if sub=="173" else "0.000012345678901234",mgnMode="isolated")
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.f=Fixture(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def bad(self,code):
        with self.assertRaisesRegex(m.Veto,code):self.f.result()

    def test_valid_paged_redacted_structural_only(self):
        self.f.add("fee",[fee()])
        self.f.add("fill",[fill()],limit=1)
        self.f.add("fill",[],limit=1,page=1,after="300")
        self.f.add("funding_bill",[funding()],sub="173")
        self.f.add("funding_bill",[funding("174","201")],sub="174")
        d=self.f.result()
        self.assertEqual(d["existing_fill_row_count"],1);self.assertEqual(d["existing_funding_bill_row_count"],2)
        self.assertEqual(d["nonzero_funding_pnl_row_count"],2)
        self.assertFalse(d["official_account_fills_independently_authenticated"])
        self.assertFalse(d["position_funding_cashflows_independently_authenticated"])
        self.assertFalse(d["complete_train_source_authenticated"]);self.assertFalse(d["orders_enabled"])
        self.assertFalse(d["promotion_authorized"]);self.assertFalse(d["full_venue_history_complete"])
        blob=json.dumps(d)
        for private in (SUBJECT,PRIVATE_VALUE,"1234567890123456789","12345.67891","0.000012345678901234","LvSynthetic","-0.0005","raw/r"):
            self.assertNotIn(private,blob)

    def test_all_query_groups_empty_never_no_existing_fills_claim(self):
        for inst in m.INSTS:
            self.f.add("fee",[fee()],inst)
            self.f.add("fill",[],inst)
            for sub in ("173","174"):self.f.add("funding_bill",[],inst,sub)
        r=self.f.result()
        self.assertTrue(r["all_expected_query_groups_short_terminal_observed"])
        self.assertFalse(r["no_existing_fills_claimed"])
        self.assertFalse(r["full_venue_history_complete"])

    def test_full_terminal_page_incomplete(self):
        self.f.add("fill",[fill()],limit=1)
        r=self.f.result();self.assertFalse(r["observed_pagination_groups"][0]["short_final_page_observed"])

    def test_hash_mismatch(self):
        self.f.add("fee",[fee()]);self.f.manifest["receipts"][0]["raw_sha256"]="0"*64
        self.bad("ORIGINAL_RAW_SHA256_MISMATCH")

    def test_mixed_account(self):
        r=self.f.add("fee",[fee()]);r["account_subject_ref"]="8"*64;self.bad("MIXED_ACCOUNT_OR_ENVIRONMENT")

    def test_mixed_environment(self):
        r=self.f.add("fee",[fee()]);r["environment"]="LIVE";self.bad("MIXED_ACCOUNT_OR_ENVIRONMENT")

    def test_private_credential_key_veto(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d.update({"apiKey":"SYNTHETIC_DO_NOT_LOG"}))
        self.bad("SECRET_OR_IDENTITY_FIELD_FORBIDDEN")

    def test_secret_nested_identity(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d["data"][0].update({"uid":"SYNTHETIC_DO_NOT_LOG"}))
        self.bad("SECRET_OR_IDENTITY_FIELD_FORBIDDEN")

    def test_missing_owner_attestation(self):
        self.f.add("fee",[fee()]);self.f.manifest["owner_authorization_attested"]=False
        self.bad("OWNER_CUSTODY_ATTESTATION_REQUIRED")

    def test_raw_path_traversal(self):
        r=self.f.add("fee",[fee()]);r["raw_path"]="../private.json";self.bad("UNSAFE_RAW_PATH")

    def test_symlink_raw(self):
        r=self.f.add("fee",[fee()]);p=self.f.root/r["raw_path"];target=self.f.root/"secret_test.json";p.rename(target);p.symlink_to(target)
        self.bad("MISSING_OR_LINKED_RAW_BODY")

    def test_sealed_window(self):
        self.f.add("fee",[fee()]);self.f.manifest["window_start_utc"]="2024-01-01T00:00:00Z"
        self.bad("SEALED_PARTITION_VETO")

    def test_outside_returned_fill(self):
        self.f.add("fill",[fill()]);self.f.mutate_raw(0,lambda d:d["data"][0].update(fillTime=str(START-1)))
        self.bad("SOURCE_EVENT_OUTSIDE_DECLARED_WINDOW")

    def test_fill_record_time_before_fill(self):
        self.f.add("fill",[fill()]);self.f.mutate_raw(0,lambda d:d["data"][0].update(ts=str(START)))
        self.bad("FILL_RECORD_TIME_PRECEDES_EXECUTION")

    def test_fill_record_at_exclusive_end(self):
        self.f.add("fill",[fill()]);self.f.mutate_raw(0,lambda d:d["data"][0].update(ts=str(END)))
        self.bad("SOURCE_EVENT_OUTSIDE_DECLARED_WINDOW")

    def test_query_before_window_end(self):
        r=self.f.add("fill",[fill()]);r["requested_utc"]="2026-12-24T17:59:59Z";r["received_utc"]="2026-12-24T18:00:00Z"
        self.bad("EXISTING_RECORD_QUERY_MUST_FOLLOW_WINDOW_END")

    def test_wrong_query_boundary(self):
        r=self.f.add("fill",[fill()]);r["params"]["end"]=str(END);self.bad("QUERY_SEALED_WINDOW_MISMATCH")

    def test_wrong_endpoint(self):
        r=self.f.add("fee",[fee()]);r["endpoint"]="/api/v5/trade/order";self.bad("INVALID_FEE_QUERY")

    def test_group4_missing(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d["data"][0]["feeGroup"][0].update(groupId="5"))
        self.bad("NATIVE_GROUP4_REQUIRED")

    def test_fee_future(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d["data"][0].update(ts=str(END+3600000)))
        self.bad("STALE_OR_FUTURE_FEE_RESPONSE")

    def test_duplicate_fill(self):
        self.f.add("fill",[fill(),fill()])
        self.bad("DUPLICATE_NATIVE_FILL_ID")

    def test_duplicate_funding_bill(self):
        self.f.add("funding_bill",[funding()],sub="173")
        self.f.add("funding_bill",[funding("174","200")],sub="174")
        self.bad("DUPLICATE_NATIVE_FUNDING_BILL")

    def test_fill_funding_bill_collision(self):
        self.f.add("fill",[fill(bill="200")])
        self.f.add("funding_bill",[funding()],sub="173")
        self.bad("FILL_AND_FUNDING_BILL_ID_COLLISION")

    def test_funding_sign(self):
        self.f.add("funding_bill",[funding()],sub="173")
        self.f.mutate_raw(0,lambda d:d["data"][0].update(pnl="1"))
        self.bad("FUNDING_SUBTYPE_PNL_SIGN_MISMATCH")

    def test_funding_mark_nonpositive(self):
        self.f.add("funding_bill",[funding()],sub="173")
        self.f.mutate_raw(0,lambda d:d["data"][0].update(px="0"))
        self.bad("INVALID_DECIMAL_FIELD")

    def test_funding_wrong_ccy(self):
        self.f.add("funding_bill",[funding()],sub="173")
        self.f.mutate_raw(0,lambda d:d["data"][0].update(ccy="BTC"))
        self.bad("FOREIGN_FUNDING_SUBTYPE_OR_CURRENCY")

    def test_wrong_foreign_fill(self):
        self.f.add("fill",[fill(inst="ETH-USDT-SWAP")]);self.bad("FOREIGN_FILL_INSTRUMENT")

    def test_broken_cursor(self):
        self.f.add("fill",[fill()],limit=1)
        self.f.add("fill",[],limit=1,page=1,after="999")
        self.bad("BROKEN_OR_REDUNDANT_CURSOR_CHAIN")

    def test_redundant_cursor_after_short(self):
        self.f.add("fill",[fill()],limit=3)
        self.f.add("fill",[],limit=3,page=1,after="300")
        self.bad("BROKEN_OR_REDUNDANT_CURSOR_CHAIN")

    def test_discontinuous_page_ordinal(self):
        self.f.add("fill",[],page=1,after="300");self.bad("NONCONTIGUOUS_PAGE_ORDINAL")

    def test_overlap_different_limits(self):
        self.f.add("fill",[],limit=1);self.f.add("fill",[],limit=3)
        self.bad("OVERLAPPING_PAGE_GROUPS")

    def test_non_success_provider(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d.update(code="50111"))
        self.bad("NOT_SUCCESSFUL_ORIGINAL_RESPONSE")

    def test_duplicate_json_key(self):
        r=self.f.add("fee",[fee()]);p=self.f.root/r["raw_path"];b=b'{"code":"0","code":"0","data":[]}'
        p.write_bytes(b);r["raw_sha256"]=h(b);self.bad("DUPLICATE_JSON_KEY")

    def test_current_fee_in_historical_scope_does_not_certify_train(self):
        self.f.add("fee",[fee()]);self.f.manifest["source_scope"]="TRAIN_HISTORICAL"
        self.f.manifest["window_start_utc"]="2022-01-01T00:00:00Z";self.f.manifest["window_end_exclusive_utc"]="2022-02-01T00:00:00Z"
        d=self.f.result();self.assertFalse(d["historical_fee_schedule_authenticated"]);self.assertFalse(d["complete_train_source_authenticated"])

    def test_extra_envelope_keys_veto(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d.update(source="unverified_wrapper"))
        self.bad("NOT_SUCCESSFUL_ORIGINAL_RESPONSE")

    def test_pagination_query_precedes_previous_receipt(self):
        self.f.add("fill",[fill()],limit=1)
        r=self.f.add("fill",[],limit=1,page=1,after="300")
        r["requested_utc"]="2026-12-24T18:01:00Z"
        self.bad("BROKEN_OR_REDUNDANT_CURSOR_CHAIN")

    def test_raw_custody_inside_git_tree_veto(self):
        self.f.add("fee",[fee()]);(self.f.root/".git").mkdir()
        self.bad("PRIVATE_INPUT_INSIDE_GIT_WORKTREE_FORBIDDEN")

    def test_cli_redaction_mode_and_no_overwrite(self):
        self.f.add("fill",[fill()]);self.f.save()
        with tempfile.TemporaryDirectory() as outside:
            target=Path(outside)/"summary.json"
            args=["intake","--private-root",str(self.f.root),"--redacted-output",str(target)]
            output=io.StringIO()
            with patch("sys.argv",args),contextlib.redirect_stdout(output):
                m.main()
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            self.assertNotIn(PRIVATE_VALUE,target.read_text());self.assertNotIn(SUBJECT,target.read_text())
            self.assertNotIn(PRIVATE_VALUE,output.getvalue())
            before=target.read_bytes()
            with patch("sys.argv",args),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                m.main()
            self.assertEqual(before,target.read_bytes())

    def test_cli_error_does_not_create_report_or_leak_value(self):
        self.f.add("fee",[fee()]);self.f.mutate_raw(0,lambda d:d.update(secretKey="SUPER_PRIVATE_TEST_VALUE"));self.f.save()
        with tempfile.TemporaryDirectory() as outside:
            out=Path(outside)/"summary.json";err=io.StringIO()
            with patch("sys.argv",["intake","--private-root",str(self.f.root),"--redacted-output",str(out)]),contextlib.redirect_stderr(err),self.assertRaises(SystemExit):
                m.main()
            self.assertFalse(out.exists());self.assertNotIn("SUPER_PRIVATE_TEST_VALUE",err.getvalue())
            self.assertIn("SECRET_OR_IDENTITY_FIELD_FORBIDDEN",err.getvalue())

if __name__=="__main__":unittest.main()
