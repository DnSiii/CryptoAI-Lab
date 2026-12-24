import unittest
from decimal import Decimal
from .v98_e1_train_mark_trade_geometry_source_only_20261224 import geometry,exact_gate
class Tests(unittest.TestCase):
    def test_exact_fails_closed(self):
        d=exact_gate()
        self.assertFalse(d["source_gate_pass"]);self.assertEqual(d["exact_exchange_mark_events_attested"],0)
        with self.assertRaises(ValueError):exact_gate(13524)
    def test_mark_geometry(self):
        geometry(tuple(map(Decimal,("100","102","98","101"))))
        with self.assertRaises(ValueError):geometry(tuple(map(Decimal,("100","98","99","101"))))
        with self.assertRaises(ValueError):geometry(tuple(map(Decimal,("100","NaN","98","101"))))
if __name__=="__main__":unittest.main()
