"""Synthetic-only V99 checkpoint capital reconciliation regression."""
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

class V99CapitalReconciliationReviewTest(unittest.TestCase):
    def test_checkpoint_capital_reconciles_to_publication(self):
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
        # Preserve aggregate equity but corrupt sleeve allocation.
        corrupt=deepcopy(cp)
        corrupt.update(parent_capital=capital*.8,satellite_capital=capital*.2)
        cases={
            'aggregate unchanged, split corrupt':corrupt,
            'same split, aggregate changed':{**cp,'parent_capital':cp['parent_capital']*1.01,'satellite_capital':cp['satellite_capital']*1.01},
            'nan':{**cp,'parent_capital':float('nan')},
            'infinity':{**cp,'satellite_capital':float('inf')},
            'negative sleeve':{**cp,'parent_capital':capital*1.2,'satellite_capital':-capital*.2},
            'boolean':{**cp,'satellite_capital':False},
            'text':{**cp,'parent_capital':'1'},
            'huge integer':{**cp,'parent_capital':10**1000},
            'zero total':{**cp,'parent_capital':0.,'satellite_capital':0.},
            'missing capital':{k:v for k,v in cp.items() if k!='parent_capital'},
        }
        for name,c in cases.items():
            try:run(c)
            except RuntimeError as e:
                assert 'V99 checkpoint' in str(e),str(e)
                print(f'REJECT: {name}: {e}')
            else:raise AssertionError(name)
        
        # Exercise genuine nonzero sleeve and cents/8-decimal serialization, without
        # changing strategy or repository settings: synthetic target fixture only.
        from dataclasses import replace
        from cryptoai_v13.v99_paper_execution import combine_dynamic_results
        
        def allocated(frozen):
            wanted=pd.Series(.08,index=frozen.equity.index)
            eq,w,pos,cost=combine_dynamic_results(frozen.parent_result,frozen.satellite_result,wanted,720,.0007)
            return replace(frozen,equity=eq,satellite_weight=w,positions=pos,target_satellite_weight=wanted,transfer_cost_total=cost)
        cut=idx[799]
        _,p800=build(800)
        p800=allocated(p800); full_alloc=allocated(full)
        cap=float(p800.equity.iloc[-1]); w=float(p800.satellite_weight.iloc[-1]); assert 0<w<1 and w != round(w,8)
        cc=cp_for(p800,cap,w,cut)
        rounded={**old,'latest_data_timestamp':cut.isoformat(),'base_capital_brl':10000,
                  'equity_curve':[{'timestamp':t.isoformat(),'capital_brl':round(float(v)*10000,2)} for t,v in p800.equity.items()],
                  'composite':{'satellite_realized_weight':round(w,8)},
                  'summary':{'current_capital_brl':round(cap*10000,2)},'execution_checkpoint':cc}
        res=continue_frozen(data,full_alloc,rounded,{},cfg)
        np.testing.assert_allclose(res.equity.loc[cut:],full_alloc.equity.loc[cut:],rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(res.positions.loc[cut:],full_alloc.positions.loc[cut:],rtol=1e-12,atol=1e-12)
        assert round(float(res.equity.loc[cut])*10000,2)==rounded['summary']['current_capital_brl']
        print(f'PASS nonzero synthetic allocation {w:.12g}, public {round(w,8):.8f}, cents-rounded ledger, exact healthy tail')
        for label,change in [('equity',{'equity_curve':rounded['equity_curve'][:-1]+[{**rounded['equity_curve'][-1],'capital_brl':rounded['equity_curve'][-1]['capital_brl']+.01}]}),('summary',{'summary':{'current_capital_brl':rounded['summary']['current_capital_brl']+.01}})]:
            try:continue_frozen(data,full_alloc,{**rounded,**change},{},cfg)
            except RuntimeError as e:
                assert 'aggregate capital differs' in str(e); print(f'REJECT independent {label} mismatch one cent')
            else:raise AssertionError(label)

if __name__ == '__main__':
    unittest.main()
