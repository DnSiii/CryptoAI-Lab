import unittest,tempfile,json,hashlib,copy
from pathlib import Path
from decimal import Decimal
from . import v98_e1_exact_mark_offline_reconciliation_20261224 as m
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.a="BTCUSDT";self.t=m.START+123
        self.row={"symbol":self.a,"fundingTime":self.t,"fundingRate":"0.00010000","markPrice":"100.5"}
        self.entry={"symbol":self.a,"file":"mock.json","sha256":"","source_url":f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={self.a}&startTime={m.START}&endTime={m.START+1000}&limit=1000","retrieved_at_utc":"2025-12-30T12:00:00Z","http_status":200,"response_headers":{"Content-Type":"application/json","Date":"Tue, 30 Dec 2025 12:00:00 GMT"}}
        self.expected={(self.a,self.t):(Decimal(".0001"),Decimal("99"),Decimal("102"))}
    def tearDown(self):self.tmp.cleanup()
    def payload(self,row=None,entry=None):
        e=copy.deepcopy(entry or self.entry);raw=json.dumps([row or self.row]).encode();(self.root/"mock.json").write_bytes(raw);e["sha256"]=hashlib.sha256(raw).hexdigest();return e
    def test_schema_pass_not_origin(self):
        d=m.reconcile(self.root,[self.payload()],self.expected)
        self.assertEqual(d["events_reconciled"],1);self.assertFalse(d["exact_source_gate_pass"]);self.assertFalse(d["transport_origin_independently_authenticated"])
    def test_timestamp_rate_interval(self):
        for k,v in (("fundingTime",m.START),("fundingRate",".0002"),("markPrice","103"),("markPrice","NaN"),("symbol","SOLUSDT")):
            row=dict(self.row);row[k]=v
            with self.assertRaises(ValueError):m.reconcile(self.root,[self.payload(row)],self.expected)
    def test_query_scope(self):
        for suffix in (f"&extra=x",f"&startTime={m.START}",f"&endTime={m.END}"):
            e=dict(self.entry);e["source_url"]+=suffix
            with self.assertRaises(ValueError):m.reconcile(self.root,[self.payload(entry=e)],self.expected)
        e=dict(self.entry);e["source_url"]=e["source_url"].replace("fapi.binance.com","mirror.example")
        with self.assertRaises(ValueError):m.reconcile(self.root,[self.payload(entry=e)],self.expected)
    def test_missing_and_duplicate(self):
        e=self.payload()
        with self.assertRaises(ValueError):m.reconcile(self.root,[],self.expected)
        with self.assertRaises(ValueError):m.reconcile(self.root,[e,e],self.expected)
if __name__=="__main__":unittest.main()
