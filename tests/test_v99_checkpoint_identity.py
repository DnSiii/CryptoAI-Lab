"""Synthetic-only V99 checkpoint identity and schedule review."""
import unittest
from copy import deepcopy
import numpy as np
import pandas as pd
from types import SimpleNamespace
from cryptoai_v13.data import FuturesData
from cryptoai_v13.paper_execution import exact_fast
from cryptoai_v13.v99 import V99AsymmetricSpec
from cryptoai_v13.v99_r4 import V99R4ControlSpec
from cryptoai_v13.v99_paper_execution import build_frozen_v99
from scripts.paper_continuation import continue_frozen

class V99CheckpointReviewTest(unittest.TestCase):
    def test_synthetic_continuation_and_admission(self):
        cols=tuple(f'SYNTH_{i}' for i in range(6)); idx=pd.date_range('2099-04-01',periods=850,freq='h',tz='UTC')
        g=np.random.default_rng(9905)
        close=pd.DataFrame(100*np.exp(np.cumsum(g.normal(.0001,.002,(len(idx),len(cols))),axis=0)),index=idx,columns=cols)
        open_=close.shift(1).fillna(close.iloc[0]);high=pd.DataFrame(np.maximum(close,open_)*1.002,index=idx,columns=cols);low=pd.DataFrame(np.minimum(close,open_)*.998,index=idx,columns=cols)
        funding=pd.DataFrame(0.,index=idx,columns=cols)
        frames={'open':open_,'high':high,'low':low,'close':close}
        targets=pd.DataFrame(np.tile([.1,.1,.1,-.1,-.1,-.1],(len(idx),1)),index=idx,columns=cols);targets.iloc[:24]=0
        cfg={'base_cost_per_side':.0007,'maintenance_equity_fraction':.02}
        def build(n):
            data=FuturesData({k:v.iloc[:n].copy() for k,v in frames.items()},funding.iloc[:n].copy(),cols)
            t=targets.iloc[:n].copy()
            parent=exact_fast(data,t,cost_per_side=.0007,maintenance_equity_fraction=.02,gross_guard_cap=2.0)
            frozen=build_frozen_v99(data,t,parent,cfg,V99AsymmetricSpec(market_symbol=cols[0]),V99R4ControlSpec())
            return data,frozen
        # Cutoff crosses rebalance at 720 during next tail.
        n=719
        data,full=build(len(idx)); _,prefix=build(n); _,stale=build(n-1)
        cutoff=idx[n-1]; weight=float(prefix.satellite_weight.iloc[-1]); capital=float(prefix.equity.iloc[-1])
        def cp_for(frozen,base_capital,relative_weight,outer):
            result={'timestamp':outer.isoformat(),'parent_capital':base_capital*(1-relative_weight),'satellite_capital':base_capital*relative_weight,'next_rebalance':720-idx.get_loc(outer)%720}
            for k,f in [('parent',frozen.parent_result),('satellite',frozen.satellite_result)]:
                result[k]=deepcopy(f.execution_state)
                result[k]['execution_parameters']=deepcopy(f.execution_parameters)
                result[k]['next_target']={s:float(v) for s,v in f.requested_targets.iloc[-1].items() if abs(v)>1e-12}
            return result
        cp=cp_for(prefix,capital,weight,cutoff)
        old={'latest_data_timestamp':cutoff.isoformat(),'base_capital_brl':10000,'equity_curve':[{'timestamp':t.isoformat(),'capital_brl':float(v)*10000} for t,v in prefix.equity.items()], 'composite':{'satellite_realized_weight':weight}, 'summary':{'current_capital_brl':capital*10000},'execution_checkpoint':cp}
        def run(checkpoint):
            return continue_frozen(data,full,{**old,'execution_checkpoint':checkpoint},{},cfg)
        valid=run(cp)
        # A consistent checkpoint must reproduce uninterrupted execution, including next schedule.
        np.testing.assert_allclose(valid.equity,full.equity,rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(valid.positions.loc[cutoff:],full.positions.loc[cutoff:],rtol=1e-12,atol=1e-12)
        assert valid.execution_state['next_rebalance']==720-(len(idx)-1)%720
        # Round trip state at an intermediate published cutoff, crossing a scheduled rebalance.
        mid_data,mid_full=build(800)
        mid=continue_frozen(mid_data,mid_full,old,{},cfg)
        mid_old={**old, 'latest_data_timestamp':idx[799].isoformat(),
                 'equity_curve':[{'timestamp':t.isoformat(),'capital_brl':float(v)*10000} for t,v in mid.equity.items()],
                 'composite':{'satellite_realized_weight':float(mid.satellite_weight.iloc[-1])},
                 'summary':{'current_capital_brl':float(mid.equity.iloc[-1])*10000},
                 'execution_checkpoint':mid.execution_state}
        again=continue_frozen(data,full,mid_old,{},cfg)
        np.testing.assert_allclose(again.equity,valid.equity,rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(again.positions.loc[idx[799]:],valid.positions.loc[idx[799]:],rtol=1e-12,atol=1e-12)
        assert again.execution_state['next_rebalance']==valid.execution_state['next_rebalance']
        print('valid continuation and generated checkpoint restart equal uninterrupted V99 full build')
        bad_cp=cp_for(stale,capital,weight,cutoff)
        cases={'stale parent+satellite':bad_cp,
               'wrong outer timestamp':{**cp,'timestamp':idx[n-2].isoformat()},
               'rebalance zero':{**cp,'next_rebalance':0},
               'rebalance fractional':{**cp,'next_rebalance':2.9},
               'rebalance boolean':{**cp,'next_rebalance':True},
               'rebalance beyond horizon':{**cp,'next_rebalance':721}}
        for name, candidate in cases.items():
            with self.subTest(name=name), self.assertRaisesRegex(RuntimeError, 'V99 checkpoint'):
                run(candidate)

if __name__ == '__main__':
    unittest.main()
