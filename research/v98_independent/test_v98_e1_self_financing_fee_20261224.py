import unittest,math
from .v98_e1_self_financing_fee_20261224 import A,exact_fee,signed_notional,fixed_reduction
class Tests(unittest.TestCase):
    def book(self,first):return {a:first if i==0 else 0. for i,a in enumerate(A)}
    def test_open_closed_form(self):
        c=.0084;t=self.book(.30);m=self.book(0.)
        f,trades=signed_notional(m,t,c)
        self.assertAlmostEqual(f,c*.30/(1+c*.30),places=14)
        self.assertAlmostEqual(trades[A[0]],.30*(1-f),places=14)
    def test_close_and_flip(self):
        c=.0084;m=self.book(.3)
        self.assertAlmostEqual(exact_fee(m,self.book(0.),c),.3*c,places=14)
        f=exact_fee(m,self.book(-.3),c)
        self.assertAlmostEqual(f,.6*c/(1+.3*c),places=14)
    def test_off_clock_units(self):
        m=self.book(.3);q=self.book(.5);c=.0084
        f,t=fixed_reduction(m,q,c)
        self.assertAlmostEqual(f,.15*c,places=14)
        self.assertAlmostEqual(t[A[0]]*(1-f),.15,places=14)
    def test_no_trade(self):
        m=self.book(.3);self.assertAlmostEqual(exact_fee(m,m,.0084),0,places=14)
    def test_domain(self):
        with self.assertRaises(ValueError):exact_fee(self.book(.3),self.book(1.1),.0084)
if __name__=="__main__":unittest.main()
