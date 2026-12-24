import math,unittest,copy
from . import v98_e1_rd3_train_20261224 as rd
from .v98_e1_rd3_strategy_oracle_20261224 import check_strategy
class PReregTests(unittest.TestCase):
    def bars(self,kind="normal"):
        b={a:[] for a in rd.ASSETS}
        for j,a in enumerate(rd.ASSETS):
            price=100.
            for t in range(200):
                if kind=="stress":change=-.002
                elif kind=="recovery":change=-.003 if t<105 else .004
                else:change=(.003 if t%2 else -.002)+(j-1.5)*.0001
                price*=1+change;b[a].append((price,price,price,price))
        return b
    def test_budget(self):
        self.assertAlmostEqual(rd.budget(100,100),.85)
        self.assertAlmostEqual(rd.budget(80,100),.46875)
        self.assertEqual(rd.budget(65,100),0)
        self.assertEqual(rd.budget(64,100),0)
    def test_clock_queue(self):
        self.assertTrue(rd.is_strategic(rd.START+24));self.assertFalse(rd.is_strategic(rd.START+23))
        w={a:(.35 if j%2 else -.40) for j,a in enumerate(rd.ASSETS)}
        q=rd.queue(w,.20)
        self.assertAlmostEqual(sum(abs(w[a]*(1-q[a])) for a in w),.20)
        self.assertTrue(all(0<=v<=1 for v in q.values()))
    def test_market_states(self):
        for kind,state in (("normal","NORMAL"),("stress","STRESS"),("recovery","RECOVERY")):
            b=self.bars(kind);d=rd.signal(b,{},168,100.,100.)
            self.assertEqual(d["state"],state)
            check_strategy(b,{},168,100.,100.,d,d["target"])
    def test_future_causality(self):
        b=self.bars();d=rd.signal(b,{},168,100.,100.)
        mutated=copy.deepcopy(b)
        for a in mutated:
            for i in range(168,200):mutated[a][i]=(1.,1.,1.,1.)
        self.assertEqual(d,rd.signal(mutated,{},168,100.,100.))
    def test_oracle_tamper(self):
        b=self.bars();d=rd.signal(b,{},168,80.,100.)
        d["target"][rd.ASSETS[0]]+=.01
        with self.assertRaises(ValueError):check_strategy(b,{},168,80.,100.,d,d["target"])
if __name__=="__main__":unittest.main()
