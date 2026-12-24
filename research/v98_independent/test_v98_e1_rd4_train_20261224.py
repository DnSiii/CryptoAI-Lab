import unittest,copy
from . import v98_e1_rd4_train_20261224 as rd
from .v98_e1_rd4_strategy_oracle_20261224 import check_strategy
class Tests(unittest.TestCase):
    def bars(self,returns):
        b={a:[] for a in rd.ASSETS}
        for a in rd.ASSETS:
            p=100.
            for t in range(200):
                if t in range(47,168,24):p*=1+returns[(t-47)//24]
                b[a].append((p,p,p,p))
        return b
    def test_single_block_dominance_rejected(self):
        self.assertEqual(rd.robust([.5,-.01,-.01,-.01,-.01,-.01]),0)
        self.assertAlmostEqual(rd.robust([.02]*6),.02)
        self.assertAlmostEqual(rd.robust([-.02]*6),-.02)
    def test_states_and_ties(self):
        for values,state in (([.01]*6,"UP"),([-.01]*6,"DOWN"),([.01]*5+[-.08],"STRESS"),([-.01]*5+[.08],"RECOVERY"),([0.]*6,"MIXED")):
            b=self.bars(values);d=rd.signal(b,{},168,100.,100.)
            self.assertEqual(d["state"],state)
            self.assertEqual(d["scores"]["relative"],{a:0. for a in rd.ASSETS})
            check_strategy(b,{},168,100.,100.,d,d["target"])
    def test_cost_and_future(self):
        b=self.bars([.01]*6);d=rd.signal(b,{},168,100.,100.)
        self.assertEqual(d["scores"]["opportunity"],{a:0. for a in rd.ASSETS})
        x=copy.deepcopy(b)
        for a in x:
            for i in range(168,200):x[a][i]=(1.,1.,1.,1.)
        self.assertEqual(d,rd.signal(x,{},168,100.,100.))
    def test_clock_queue_tamper(self):
        self.assertTrue(rd.is_strategic(rd.START+24));self.assertFalse(rd.is_strategic(rd.START+23))
        w={a:.4 for a in rd.ASSETS}
        q=rd.queue(w,.23);self.assertAlmostEqual(sum(w[a]*(1-q[a]) for a in w),.23)
        b=self.bars([.01]*6);d=rd.signal(b,{},168,100.,100.);d["target"][rd.ASSETS[0]]+=.01
        with self.assertRaises(ValueError):check_strategy(b,{},168,100.,100.,d,d["target"])
if __name__=="__main__":unittest.main()
