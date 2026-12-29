"""Synthetic-only input-axis regression for both V99 build entry points."""
from __future__ import annotations
import importlib, unittest
import numpy as np
import pandas as pd
from cryptoai_v13.v99_composite_admission import CompositeAdmissionError
from cryptoai_v13 import v99_frozen, v99_paper_execution

cols=tuple(f'SYNTH_{i}' for i in range(6))
idx=pd.date_range('2099-03-01',periods=850,freq='h',tz='UTC')
g=np.random.default_rng(9901)
rets=g.normal(.00003,.002,(len(idx),len(cols)))
close=pd.DataFrame(100*np.exp(np.cumsum(rets,axis=0)),index=idx,columns=cols)
open_=close.shift(1).fillna(close.iloc[0]);high=pd.DataFrame(np.maximum(close,open_)*1.002,index=idx,columns=cols);low=pd.DataFrame(np.minimum(close,open_)*.998,index=idx,columns=cols)
funding=pd.DataFrame(np.where(np.arange(len(idx))[:,None]%8==0,np.tile(np.array([.00015,-.00007,.00002,0,.00005,-.00011]),(len(idx),1)),0),index=idx,columns=cols)
frames={'open':open_,'high':high,'low':low,'close':close}
targets=pd.DataFrame(np.tile([.1,.1,.1,-.1,-.1,-.1],(len(idx),1)),index=idx,columns=cols)
targets.iloc[:24]=0
cfg={'base_cost_per_side':.0007,'maintenance_equity_fraction':.02}
def cases():
    yield 'funding column reversal',frames,funding.iloc[:,::-1],cols
    yield 'funding row reversal',frames,funding.iloc[::-1],cols
    for label in ('open','high','low'):
        yield label+' column reversal',{**frames,label:frames[label].iloc[:,::-1]},funding,cols
        yield label+' row reversal',{**frames,label:frames[label].iloc[::-1]},funding,cols
    yield 'funding timestamps shifted',frames,funding.set_axis(idx+pd.Timedelta(hours=1)),cols
    yield 'symbol order reversed',frames,funding,cols[::-1]
    yield 'funding duplicate cols',frames,funding.set_axis([cols[0],cols[0],*cols[2:]],axis=1),cols
    yield 'funding duplicate hours',frames,funding.set_axis(idx.delete(1).insert(1,idx[0])),cols
    yield 'funding missing row',frames,funding.iloc[:-1],cols
    yield 'funding missing col',frames,funding.iloc[:,:-1],cols
    yield 'high missing panel',{k:v for k,v in frames.items() if k!='high'},funding,cols

def setup(pkg,mod):
    F=importlib.import_module(pkg+'.data').FuturesData
    engine=importlib.import_module(pkg+('.paper_execution' if mod.__name__.endswith('paper_execution') else '.backtest'))
    parent=engine.exact_fast(F(frames,funding,cols),targets,cost_per_side=.0007,maintenance_equity_fraction=.02,gross_guard_cap=2.0)
    spec=importlib.import_module(pkg+'.v99').V99AsymmetricSpec(market_symbol=cols[0])
    control=importlib.import_module(pkg+'.v99_r4').V99R4ControlSpec()
    def build(f=frames,u=funding,c=cols):
        return mod.build_frozen_v99(F(f,u,c),targets,parent,cfg,spec,control)
    return build


class TestV99MarketAxes(unittest.TestCase):
    def test_builds_reject_misaligned_market_panels(self):
        for mod in (v99_frozen, v99_paper_execution):
            build=setup('cryptoai_v13',mod)
            clean=build()
            self.assertEqual(len(clean.equity),len(idx))
            self.assertTrue(np.isfinite(clean.equity.to_numpy()).all())
            for name,f,u,syms in cases():
                with self.subTest(module=mod.__name__,case=name):
                    with self.assertRaises(CompositeAdmissionError):
                        build(f,u,syms)

if __name__=='__main__':unittest.main()
