"""Additive synthetic complete-calendar fixture; old test remains byte-identical."""
import csv,hashlib,json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from .v98_phase243_training_reader import load,START_MS,END_MS,EXPECTED_HOURS
from .phase243_native_funding_cashflow import ASSETS,HOUR_MS
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class CompleteFixture(unittest.TestCase):
    def test_full_native_fixture_and_missing_event_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"v98_independent";price=root/"prices";fund=root/"funding";price.mkdir(parents=True);fund.mkdir()
            pm={"mode":"CLEAN4_SOURCE_DATA_ONLY_NO_ALPHA","holdout_accessed":False,"prices":{}}
            fm={"mode":"V98_NATIVE_FUNDING_CANONICAL_SOURCE_ONLY","holdout_accessed":False,"assets":{}}
            for a in ASSETS:
                p=price/f"{a}_1h.csv"
                with p.open("w",newline="") as out:
                    w=csv.writer(out);w.writerow(("open_time","open","high","low","close","quote_volume"))
                    for t in range(START_MS,END_MS,HOUR_MS):w.writerow((datetime.fromtimestamp(t/1000,timezone.utc).isoformat(),100,101,99,100,1000))
                pm["prices"][a]={"canonical_sha256":h(p)}
                f=fund/f"{a}_native_funding.csv"
                f.write_text("funding_time_ms,funding_rate\n"+"".join(f"{t},0.0001\n" for t in range(START_MS,END_MS,8*HOUR_MS)))
                fm["assets"][a]={"sha256":h(f)}
            manifest=root/"manifest.json";manifest.write_text(json.dumps(pm));manifest_f=fund/"funding_manifest.json";manifest_f.write_text(json.dumps(fm))
            result=load(price,manifest,fund)
            self.assertEqual(result["hours"],EXPECTED_HOURS)
            self.assertEqual(sum(len(x) for x in result["funding"].values()),13524)
            self.assertFalse(result["holdout_accessed"])
            f=fund/"BTCUSDT_native_funding.csv";lines=f.read_text().splitlines();del lines[5];f.write_text("\n".join(lines)+"\n");fm["assets"]["BTCUSDT"]["sha256"]=h(f);manifest_f.write_text(json.dumps(fm))
            with self.assertRaisesRegex(ValueError,"INTERIOR_COVERAGE"):load(price,manifest,fund)
if __name__=="__main__":unittest.main()
