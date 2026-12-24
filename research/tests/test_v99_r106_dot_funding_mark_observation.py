import hashlib,json
from datetime import datetime,timezone
from unittest import TestCase
from research.tools import v99_r106_dot_funding_mark_observation as sut
INST="BTC-USDT-SWAP"
EVENT="2026-12-24T08:00:00+00:00"
T="2026-12-24T08:05:00+00:00"
MS=int(datetime.fromisoformat(EVENT).timestamp()*1000)
def data():
    return [[str(MS),"100","102","99","101","1"],
            [str(MS-60000),"98","101","97","100","1"]]
def receipt(rows):
    payload=json.dumps({"code":"0","data":rows}).encode()
    return dict(raw=payload,sha256=hashlib.sha256(payload).hexdigest(),byte_count=len(payload),
                url=sut.endpoint(INST,EVENT),requested_utc=T,received_utc=T)
class FundingMarkReceipt(TestCase):
    def test_adjacent_mark_observation(self):
        r=sut.bracket(INST,EVENT,receipt(data()))
        self.assertEqual((r["observed_mark_range_low"],r["observed_mark_range_high"]),("97","102"))
        self.assertFalse(r["exact_settlement_mark_authenticated"])
        self.assertTrue(r["observed_range_is_not_a_guaranteed_settlement_bound"])
    def test_missing_previous_minute(self):
        d=data();d[1][0]=str(MS-120000)
        with self.assertRaises(ValueError):sut.bracket(INST,EVENT,receipt(d))
    def test_future_bar_denied(self):
        d=data();d[1][0]=str(MS+60000)
        with self.assertRaises(ValueError):sut.bracket(INST,EVENT,receipt(d))
    def test_open_mark_denied(self):
        d=data();d[0][-1]="0"
        with self.assertRaises(ValueError):sut.bracket(INST,EVENT,receipt(d))
    def test_wrong_instrument_url(self):
        r=receipt(data());r["url"]=sut.endpoint("ETH-USDT-SWAP",EVENT)
        with self.assertRaises(ValueError):sut.bracket(INST,EVENT,r)
    def test_no_mark_raw_edit(self):
        r=receipt(data());r["raw"]+=b" "
        with self.assertRaises(ValueError):sut.bracket(INST,EVENT,r)
