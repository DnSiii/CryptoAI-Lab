import io,zipfile,unittest
from .v98_e1_mark_envelope_restore_20261224 import parse,archive_url,merge
class Tests(unittest.TestCase):
    def raw(self,d):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("BTCUSDT-1h-2022-12.csv",d)
        return b.getvalue()
    def test_allowed_window(self):
        self.assertIn("2022-12",archive_url("BTCUSDT","2022-12"))
        with self.assertRaises(ValueError):archive_url("BTCUSDT","2026-01")
    def test_sample_and_duplicate(self):
        good="1669852800000,100,101,99,100\n"
        book=parse(self.raw(good),"BTCUSDT","2022-12")
        self.assertEqual(len(book),1)
        with self.assertRaises(ValueError):parse(self.raw(good+good),"BTCUSDT","2022-12")
        with self.assertRaises(ValueError):parse(self.raw("1669852800000,100,98,99,100\n"),"BTCUSDT","2022-12")
    def test_conflicting_merge(self):
        with self.assertRaises(ValueError):merge({1:(1,)},{1:(2,)})
if __name__=="__main__":unittest.main()
