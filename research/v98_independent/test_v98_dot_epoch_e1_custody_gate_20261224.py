"""Synthetic-only signatures, metadata, and metrics; never downloads market data."""
import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from . import v98_dot_epoch_e1_custody_gate_20261224 as g

PROTO=Path(__file__).with_name("v98_dot_epoch_e1_custody_protocol_20261224.json").read_bytes()
P=g.strict_load(PROTO)
NOW=g.utc("2027-04-06T00:00:00Z")
# This clock and every bit of signed test data below are fabricated fixtures,
# not a real attestation or a future source read.
def h(x): return hashlib.sha256(x.encode()).hexdigest()
def fmt(t):return t.isoformat().replace("+00:00","Z")

class CustodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="v98_synthetic_custody_test_")
        cls.root=Path(cls.tmp.name)
        cls.private={};cls.keys={}
        for label in ("custodian","reviewer"):
            priv=cls.root/(label+".key.pem");pub=cls.root/(label+".pub.pem")
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(priv)],check=True,capture_output=True)
            subprocess.run(["openssl","pkey","-in",str(priv),"-pubout","-out",str(pub)],check=True,capture_output=True)
            cls.private[label]=priv;cls.keys[label]=pub.read_bytes()
        cls.trust={"protocol_sha256":g.PIN_PROTOCOL,"approval_reference":"SYNTHETIC_TEST_NOT_REAL_APPROVAL",
                   "custodian_key_sha256":g.sha(cls.keys["custodian"]),"reviewer_key_sha256":g.sha(cls.keys["reviewer"])}
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def sign(self,label,payload):
        msg=self.root/(label+".msg");sig=self.root/(label+".sig")
        msg.write_bytes(g.canonical(payload))
        subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(self.private[label]),"-rawin","-in",str(msg),"-out",str(sig)],
                       check=True,capture_output=True)
        return sig.read_bytes()
    def setUp(self):
        e=P["next_epoch"];v=e["validation"]
        self.c={"schema":"V98_E1_CUSTODY_V1","protocol_sha256":g.PIN_PROTOCOL,"candidate_id":e["candidate_id"],
                "candidate_commit":"a"*40,"stage":"validation","raw_start_utc":e["warmup"]["start_utc"],"raw_end_utc":v["end_utc"],
                "score_start_utc":v["start_utc"],"score_end_utc":v["end_utc"],
                "no_prior_candidate_access":True,"no_final_holdout_data":True,"no_forbidden_window_data":True,
                "sealed_provider_bundle":True,"no_imputation":True,"complete_native_funding":True,
                "sealed_bundle_sha256":h("fake-bundle"),"canonical_manifest_sha256":h("fake-manifest"),
                "acquired_utc":"2027-04-02T00:00:00Z","archive_receipts":[]}
        for a in g.ASSETS:
            for k in ("price","funding"):
                for m in ("2027-01","2027-02","2027-03"):
                    lo,hi=g._month_bounds(m); hours=int((hi-lo).total_seconds()/3600)
                    if k=="price":url=f"https://data.binance.vision/data/futures/um/monthly/klines/{a}/1h/{a}-1h-{m}.zip"
                    else:url=f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{a}/{a}-fundingRate-{m}.zip"
                    x={"asset":a,"kind":k,"month":m,"url":url,"checksum_url":url+".CHECKSUM",
                       "archive_sha256":h("synthetic"+a+k+m),"checksum_receipt_sha256":h("fake-check"+a+k+m),
                       "provider_checksum_verified":True,"first_utc":fmt(lo)}
                    if k=="price":x.update(rows=hours,last_utc=fmt(hi-timedelta(hours=1)),exact_contiguous_hours=True)
                    else:x.update(rows=hours//8,last_utc=fmt(hi-timedelta(hours=8)),
                                  native_schedule_receipt_sha256=h("fake-sched"+a+m),settlement_events_sha256=h("fake-events"+a+m),
                                  expected_events=hours//8,complete_native_schedule=True,max_event_gap_hours=8,boundary_event_reconciled=True)
                    self.c["archive_receipts"].append(x)
        t=P["clean_training"]
        self.metrics={"stage":"training","start_utc":t["score_start_utc"],"end_utc":t["end_utc"],
                      "no_fitting_or_retune":True,"deterministic_ledger_replay":True,"native_source_reconciled":True,
                      "independent_audit":True,"ledger_receipt_sha256":h("synthetic-ledger"),
                      "native_source_receipt_sha256":h("synthetic-source"),"candidate_commit":"a"*40,
                      "price_manifest_sha256":t["price_manifest_sha256"],"funding_manifest_sha256":t["funding_manifest_sha256"],
                      "overall":{},"folds":[]}
        def cell(hours,start,end):
            days=hours//24; pos=int(days*.6); ret=end/start-1
            regimes=[hours//3,hours//3,hours-2*(hours//3)]
            return {"hours":hours,"calendar_days":days,"positive_days":pos,"return":ret,
                    "compounded_cagr":(end/start)**(365.2425/days)-1,"max_drawdown":.1,"daily_pf":1.4,
                    "daily_payoff":1.3,"daily_win_rate_including_flat":pos/days,"turnover":days*.01,
                    "fees":days*.0001,"native_funding":days*.0001,"p01":-.02,"p05":-.01,"worst_day":-.03,
                    "concentration_hhi":.25,"max_asset_abs_weight":.25,"max_gross":.95,
                    "initial_equity":start,"final_equity":end,"ruin":False,
                    "hard_cap_breaches":0,"unaudited_rows":0,
                    "regime_reports":{k:{"hours":n,"return":(end/start)**(n/hours)-1} for k,n in zip(("BULL","BEAR","SIDEWAYS"),regimes)}}
        prev=10000.
        for lo,hi in t["folds"]:
            hours=int((g.utc(hi)-g.utc(lo)).total_seconds()/3600);end=prev*1.1
            self.metrics["folds"].append({"start_utc":lo,"end_utc":hi,"scenarios":{k:cell(hours,prev,end) for k in g.SCALES}})
            prev=end
        hours=int((g.utc(t["end_utc"])-g.utc(t["score_start_utc"])).total_seconds()/3600)
        self.metrics["overall"]={k:cell(hours,10000.,prev) for k in g.SCALES}
        self.r={"schema":"V98_E1_REVIEW_V1","protocol_sha256":g.PIN_PROTOCOL,
                "approval_reference":self.trust["approval_reference"],"candidate_id":e["candidate_id"],
                "stage":"validation_admission","independent_of_candidate_selection":True,"actual_freeze_verified":True,
                "distinct_architecture_verified":True,"no_prior_future_market_access":True,"no_external_benchmark_access":True,
                "source_metadata_reviewed":True,"no_reserved_window_query":True,"warmup_cash_only":True,
                "locked_utc":"2026-12-28T00:00:00Z","training_audited_utc":"2026-12-27T00:00:00Z",
                "reviewed_utc":"2027-04-03T00:00:00Z","candidate_commit":"a"*40,"frozen_code_sha256":h("fake-code"),
                "architecture_sha256":h("fake-arch"),"freeze_proof_sha256":h("fake-freeze"),"max_lookback_hours":168,
                "initial_equity_usd":10000,"initial_positions":{a:0 for a in g.ASSETS},
                "initial_pending_orders":[],"uses_c27_carry":False,"training_metrics":self.metrics}
    def packet(self):
        self.r["custody_receipt_sha256"]=g.sha(g.canonical(self.c));self.r["training_summary_sha256"]=g.sha(g.canonical(self.metrics))
        return {"custodian":self.sign("custodian",self.c),"reviewer":self.sign("reviewer",self.r)}
    def v(self,now=NOW,trust=None,sigs=None):
        return g._verify_epoch_metadata(PROTO,self.c,self.r,self.keys,sigs if sigs is not None else self.packet(),
                                         trust if trust is not None else self.trust,now)
    def test_real_production_unapproved_and_c27_blocked(self):
        e=P["next_epoch"]
        p=g.production_check(PROTO,e["candidate_id"],e["validation"]["start_utc"],e["validation"]["end_utc"])
        self.assertEqual(p["status"],"DENIED_NO_APPROVED_INDEPENDENT_TRUST_ANCHORS")
        for lo,hi in (("2026-01-01T00:00:00Z","2026-02-01T00:00:00Z"),
                      ("2026-10-16T00:00:00Z","2026-11-01T00:00:00Z"),
                      ("2027-01-01T00:00:00Z","2027-02-01T00:00:00Z")):
            x=g.production_check(PROTO,"C27",lo,hi)
            self.assertEqual(x["status"],"BLOCKED_NOT_VALIDATED")
            self.assertFalse(x["economic_replay_allowed"])
    def test_synthetic_signed_metadata_no_market_or_promotion(self):
        r=self.v()
        self.assertEqual(r["status"],"CUSTODY_METADATA_ADMISSION_ONLY")
        self.assertFalse(r["future_market_read"]);self.assertFalse(r["final_holdout_allowed"])
        self.assertFalse(r["promotion_eligible"]);self.assertFalse(r["economic_replay_executed"])
    def test_unsigned_tamper(self):
        s=self.packet()
        self.c["no_imputation"]=False
        with self.assertRaisesRegex(ValueError,"BAD_SIGNATURE"):self.v(sigs=s)
    def test_forged_and_same_signer(self):
        tr=dict(self.trust);tr["reviewer_key_sha256"]=tr["custodian_key_sha256"]
        with self.assertRaisesRegex(ValueError,"SIGNERS_NOT_INDEPENDENT"):self.v(trust=tr)
        tr=dict(self.trust);tr["reviewer_key_sha256"]="e"*64
        with self.assertRaisesRegex(ValueError,"UNAPPROVED_SIGNER_KEY"):self.v(trust=tr)
    def test_forbidden_month_or_duplicate(self):
        x=self.c["archive_receipts"][0];m=x["month"];x["month"]="2027-04"
        with self.assertRaisesRegex(ValueError,"ARCHIVE_OUTSIDE_WINDOW"):self.v()
        x["month"]=m;self.c["archive_receipts"][1]=copy.deepcopy(x)
        with self.assertRaisesRegex(ValueError,"ARCHIVE_OUTSIDE_WINDOW_OR_DUPLICATE"):self.v()
    def test_incomplete_native_funding_metadata(self):
        x=next(x for x in self.c["archive_receipts"] if x["kind"]=="funding")
        x["expected_events"]+=1
        with self.assertRaisesRegex(ValueError,"NATIVE_FUNDING_COVERAGE"):self.v()
    def test_late_freeze_and_future_window(self):
        self.r["locked_utc"]="2027-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"LOCK_OR_REVIEW_CLOCK"):self.v()
        self.r["locked_utc"]="2026-12-28T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"WINDOW_NOT_ELAPSED"):self.v(now=g.utc("2027-03-31T23:00:00Z"))
    def test_old_c27_carry_or_excess_lookback(self):
        self.r["uses_c27_carry"]=True
        with self.assertRaisesRegex(ValueError,"FRESH_EPOCH_STATE"):self.v()
        self.r["uses_c27_carry"]=False;self.r["max_lookback_hours"]=169
        with self.assertRaisesRegex(ValueError,"LOOKBACK_LIMIT"):self.v()
    def test_nonpositive_fold_base_positive_days_and_undercoverage(self):
        x=self.metrics["folds"][0]["scenarios"]["1x"]
        old=x["positive_days"];x["positive_days"]=x["calendar_days"]//2;x["daily_win_rate_including_flat"]=x["positive_days"]/x["calendar_days"]
        with self.assertRaisesRegex(ValueError,"METRIC_BASE_PF_OR_POSITIVE_DAYS"):self.v()
        x["positive_days"]=old;x["daily_win_rate_including_flat"]=old/x["calendar_days"]
        y=self.metrics["folds"][1]["scenarios"]["4x"]; old_ret=y["return"];old_eq=y["final_equity"];old_cagr=y["compounded_cagr"]
        y["return"]=-.01;y["final_equity"]=y["initial_equity"]*.99;y["compounded_cagr"]=.99**(365.2425/y["calendar_days"])-1
        with self.assertRaisesRegex(ValueError,"METRIC_NONPOSITIVE_RETURN"):self.v()
        y["return"]=old_ret;y["final_equity"]=old_eq;y["compounded_cagr"]=old_cagr
        self.metrics["overall"]["4x"]["regime_reports"]["BEAR"]["return"]=-.01
        with self.assertRaisesRegex(ValueError,"METRIC_UNDERCOVERED_OR_NEGATIVE_REGIME"):self.v()
    def test_protocol_and_json_duplicates(self):
        e=P["next_epoch"];a=e["validation"]
        with self.assertRaisesRegex(ValueError,"PROTOCOL_DIGEST"):
            g.production_check(PROTO+b" ",e["candidate_id"],a["start_utc"],a["end_utc"])
        with self.assertRaisesRegex(ValueError,"DUPLICATE_JSON_KEY"):g.strict_load(b'{"a":1,"a":2}')

    def test_exact_c27_carries_still_fail_contaminated_window(self):
        m={"status":"FIVE_TRAINING_CARRIES_RECONCILED_NOT_VALIDATION","absolute_index":27048,
           "opening_boundary_utc":g.C27_BOUNDARY,"holdout_accessed":False,"promotion_eligible":False,
           "audit_receipt_sha256":g.C27_AUDIT_RECEIPT_SHA256,
           "price_manifest_sha256":P["clean_training"]["price_manifest_sha256"],
           "funding_manifest_sha256":P["clean_training"]["funding_manifest_sha256"],
           "scenarios":{k:{"sha256":v,"path":k+"_checkpoint.json"} for k,v in g.C27_EXPECTED_CARRIES.items()}}
        x=g.production_check(PROTO,"C27","2026-01-01T00:00:00Z","2026-02-01T00:00:00Z",
                             carry_manifest=m,carry_artifact_digest=g.C27_CARRY_ARTIFACT_SHA256)
        self.assertEqual(x["training_carry_binding"]["artifact_id"],17784823446)
        self.assertEqual(x["status"],"BLOCKED_NOT_VALIDATED")
        self.assertFalse(x["economic_replay_allowed"])
        m["scenarios"]["8x"]["sha256"]=m["scenarios"]["12x"]["sha256"]
        with self.assertRaisesRegex(ValueError,"C27_SWAPPED_OR_WRONG_CARRY"):
            g.verify_c27_carry_manifest_metadata(m,g.C27_CARRY_ARTIFACT_SHA256,P)

    def test_signed_inconsistent_cagr_regime_and_folds(self):
        x=self.metrics["overall"]["1x"];old=x["compounded_cagr"];x["compounded_cagr"]+=.1
        with self.assertRaisesRegex(ValueError,"METRIC_CAGR_RECONCILIATION"):self.v()
        x["compounded_cagr"]=old
        rg=x["regime_reports"]["BULL"];r=rg["return"];rg["return"]+=.01
        with self.assertRaisesRegex(ValueError,"METRIC_REGIME_RETURN_RECONCILIATION"):self.v()
        rg["return"]=r;x["fees"]+=.1
        with self.assertRaisesRegex(ValueError,"METRIC_FOLD_ACCOUNTING_FEES"):self.v()

if __name__=="__main__": unittest.main()
