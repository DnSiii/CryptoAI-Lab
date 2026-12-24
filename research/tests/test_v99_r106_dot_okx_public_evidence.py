import copy
import hashlib
import json
from datetime import datetime, timezone
from unittest import TestCase
from research.tools import v99_r106_dot_okx_public_evidence as sut

INST=sut.okx.INSTS[0]
END=int(datetime(2026,12,24,12,0,tzinfo=timezone.utc).timestamp()*1000)
T="2026-12-24T12:00:00+00:00"

def receipt(data,kind,inst=INST):
    raw=json.dumps({"code":"0","data":data}).encode()
    return dict(url=sut.url(kind,inst),raw=raw,byte_count=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),requested_utc=T,received_utc=T)
def rows():
    return [dict(instId=INST,instType="SWAP",fundingTime=str(END-x),
                 fundingRate="0.0002",realizedRate="0.0001")
            for x in (4*3600000,12*3600000)]
def l2():
    return [dict(ts=str(END-1000),bids=[["99","2"],["98","3"]],
                 asks=[["100","4"],["101","5"]])]

class NativeSourceGuards(TestCase):
    def test_actual_rate_not_forecast(self):
        self.assertEqual(sut.rates(receipt(rows(),"rates"),INST)[-1]["actual_public_rate"],"0.0001")
    def test_missing_realized_denied(self):
        data=rows();data[0]["realizedRate"]=""
        with self.assertRaises(ValueError):sut.rates(receipt(data,"rates"),INST)
    def test_future_event_denied(self):
        data=rows();data[0]["fundingTime"]=str(END)
        with self.assertRaises(ValueError):sut.rates(receipt(data,"rates"),INST)
    def test_duplicate_denied(self):
        data=rows();data[0]["fundingTime"]=data[1]["fundingTime"]
        with self.assertRaises(ValueError):sut.rates(receipt(data,"rates"),INST)
    def test_nonfinite_denied(self):
        data=rows();data[0]["realizedRate"]="NaN"
        with self.assertRaises(ValueError):sut.rates(receipt(data,"rates"),INST)
    def test_book_snapshot_not_fill(self):
        self.assertFalse(sut.book(receipt(l2(),"book"),INST)["executed_fill_authenticated"])
    def test_crossed_book_denied(self):
        data=l2();data[0]["asks"][0][0]="98"
        with self.assertRaises(ValueError):sut.book(receipt(data,"book"),INST)
    def test_stale_book_denied(self):
        data=l2();data[0]["ts"]=str(END-61000)
        with self.assertRaises(ValueError):sut.book(receipt(data,"book"),INST)
    def test_mark_not_settlement_mark(self):
        data=[dict(instId=INST,instType="SWAP",ts=str(END-1000),markPx="100")]
        self.assertFalse(sut.mark(receipt(data,"mark"),INST)["exact_funding_timestamp_mark_authenticated"])
    def test_foreign_endpoint_denied(self):
        with self.assertRaises(ValueError):sut.url("orders",INST)
