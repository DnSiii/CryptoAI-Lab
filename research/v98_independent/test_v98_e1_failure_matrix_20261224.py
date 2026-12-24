import unittest
from .v98_e1_failure_matrix_20261224 import rows,S
class Tests(unittest.TestCase):
    def test_no_short_circuit(self):
        x={"return":-.01,"max_drawdown":.36,"max_gross":1.01,"max_asset_abs_weight":.41,"ruin":False,"hard_cap_breaches":1,"unaudited_rows":0,"turnover":.1,"daily_pf":.9,"positive_days":5,"calendar_days":10,"regime_reports":{"BEAR":{"hours":200,"return":-.1},"BULL":{"hours":1,"return":.1},"SIDEWAYS":{"hours":200,"return":.1}}}
        d=rows({"candidate":"SYNTHETIC","holdout_accessed":False,"promotion_eligible":False,"decision":"REJECT","metrics":{"stage":"training","overall":{k:x for k in S},"folds":[]}})
        self.assertIn("BASE_MAJORITY_CALENDAR_DAYS",d["cells"][0]["failures"])
        self.assertIn("POSITIVE_NET_RETURN",d["cells"][0]["failures"])
        self.assertIn("REGIME_BEAR_POSITIVE",d["cells"][2]["failures"])
        self.assertIn("REGIME_BULL_COVERAGE",d["cells"][2]["failures"])
        self.assertFalse(d["promotion_eligible"])
    def test_scope(self):
        with self.assertRaises(ValueError):rows({"holdout_accessed":True})
if __name__=="__main__":unittest.main()
