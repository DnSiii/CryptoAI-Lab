"""Synthetic V99 actual continuation regression; no market files or network."""
import unittest
from pathlib import Path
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

class V99BoundaryStateReviewTest(unittest.TestCase):
    def test_checkpoint_boundary_state_binding(self):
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

        # Independently drift the reconstructed cutoff price and signal, keeping the
        # publication checkpoint exact. Healthy durable state must win over both.
        from dataclasses import replace
        symbol=next(iter(cp['parent']['weights']))
        revised_frames={k:v.copy() for k,v in frames.items()}
        revised_frames['close'].loc[cutoff,symbol]*=1.001
        revised=FuturesData(revised_frames,funding.copy(),cols)
        changed_targets=full.parent_result.requested_targets.copy()
        changed_targets.loc[cutoff,symbol]=-.4
        recomputed=replace(full,parent_result=replace(full.parent_result,requested_targets=changed_targets))
        def replay(c, d=data, f=full):
            return continue_frozen(d,f,{**old,'execution_checkpoint':c},{},cfg)
        # The remainder of input history and exact parameters are unchanged. Only the
        # cutoff price/target are different; both must be overridden at the boundary.
        healthy=replay(cp,revised,recomputed)
        np.testing.assert_allclose(healthy.equity,valid.equity,rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(healthy.positions.loc[cutoff:],valid.positions.loc[cutoff:],rtol=1e-12,atol=1e-12)
        print('PASS saved cutoff close and next target take precedence over revised historical inputs')
        missing_price=deepcopy(cp); del missing_price['parent']['last_prices'][symbol]
        missing_target=deepcopy(cp); del missing_target['parent']['next_target']
        def bad(field,value,sleeve='parent'):
            c=deepcopy(cp); c[sleeve][field]=value; return c
        cases=[('missing held close',missing_price,revised,full),('missing pending target',missing_target,data,recomputed)]
        for name,v in [('none',None),('zero',0.),('negative',-1.),('NaN',float('nan')),('bool',True),('text','100')]:
            prices=deepcopy(cp['parent']['last_prices']);prices[symbol]=v
            cases.append(('invalid held close '+name,bad('last_prices',prices),data,full))
        for name,v in [('none',None),('list',[]),('unknown',{'UNKNOWN_SYNTH':.1}),('NaN',{symbol:float('nan')}),('bool',{symbol:True}),('text',{symbol:'0.1'})]:
            cases.append(('invalid pending target '+name,bad('next_target',v),data,full))
        for field,v in [('last_prices',None),('weights',None),('weights',{'UNKNOWN_SYNTH':.1}),('weights',{symbol:float('nan')})]:
            cases.append(('invalid '+field+' '+str(v),bad(field,v),data,full))
        # Satellite is also admitted, even when its current allocation is zero.
        cases.append(('satellite missing target',bad('next_target',None,'satellite'),data,full))
        for name,c,d,f in cases:
            try:replay(c,d,f)
            except RuntimeError as e:
                assert 'V99 checkpoint' in str(e), str(e);print(f'REJECT {name}: {e}')
            else:raise AssertionError(name)

        # An explicitly empty pending signal is valid and must be kept distinct from
        # absent evidence. Build a zero-target cutoff in a new invented fixture.
        original_cutoff_targets=targets.loc[cutoff].copy()
        targets.loc[cutoff]=0.
        _,flat_prefix=build(n); _,flat_full=build(len(idx))
        targets.loc[cutoff]=original_cutoff_targets
        flat_cap=float(flat_prefix.equity.iloc[-1]);flat_weight=float(flat_prefix.satellite_weight.iloc[-1])
        flat_cp=cp_for(flat_prefix,flat_cap,flat_weight,cutoff)
        assert flat_cp['parent']['next_target']=={}
        flat_old={**old,'equity_curve':[{'timestamp':t.isoformat(),'capital_brl':float(v)*10000} for t,v in flat_prefix.equity.items()],
                  'composite':{'satellite_realized_weight':flat_weight},'summary':{'current_capital_brl':flat_cap*10000},'execution_checkpoint':flat_cp}
        flat_changed=flat_full.parent_result.requested_targets.copy();flat_changed.loc[cutoff]=original_cutoff_targets
        flat_rebuilt=replace(flat_full,parent_result=replace(flat_full.parent_result,requested_targets=flat_changed))
        flat_tail=continue_frozen(data,flat_rebuilt,flat_old,{},cfg)
        np.testing.assert_allclose(flat_tail.equity,flat_full.equity,rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(flat_tail.positions.loc[cutoff:],flat_full.positions.loc[cutoff:],rtol=1e-12,atol=1e-12)
        print('PASS explicit empty persisted target retains flat intent despite recomputed nonzero signal')

        # Only a truly absent outer checkpoint can invoke the explicitly labelled
        # legacy inference path. Test it with invented parent artifacts in memory.
        import tempfile,hashlib
        from scripts import paper_continuation as pc_module
        legacy_parent=deepcopy(cp['parent']);legacy_parent.pop('next_target');legacy_parent.pop('last_prices')
        saved_project,saved_baseline=pc_module.PROJECT,pc_module.baseline
        self.addCleanup(setattr,pc_module,'PROJECT',saved_project)
        self.addCleanup(setattr,pc_module,'baseline',saved_baseline)
        with tempfile.TemporaryDirectory() as tmp:
            pc_module.PROJECT=Path(tmp)
            pc_module.baseline=lambda path:{'execution_checkpoint':deepcopy(legacy_parent)}
            legacy_old={k:v for k,v in old.items() if k!='execution_checkpoint'}
            prev={'current_simulated_positions':prefix.positions.iloc[-1].to_dict()}
            legacy_full=continue_frozen(data,full,legacy_old,prev,cfg)
            null_old={**legacy_old,'execution_checkpoint':None}
            prior_reader=pc_module.baseline
            def no_legacy_read(path):
                raise AssertionError('Corrupt durable null must not access legacy parent state')
            pc_module.baseline=no_legacy_read
            try:continue_frozen(data,full,null_old,prev,cfg)
            except RuntimeError as e:
                assert 'V99 checkpoint must be a mapping' in str(e);print('REJECT explicit null checkpoint before legacy access')
            else:raise AssertionError('null checkpoint')
            finally:pc_module.baseline=prior_reader
            midsrc,midfrozen=build(800)
            legacy_mid=continue_frozen(midsrc,midfrozen,legacy_old,prev,cfg)
            for sleeve in ['parent','satellite']:
                assert isinstance(legacy_mid.execution_state[sleeve]['next_target'],dict)
                assert isinstance(legacy_mid.execution_state[sleeve]['last_prices'],dict)
            assert 'migration' in legacy_mid.execution_state
            migrated_old={**old,'latest_data_timestamp':idx[799].isoformat(),
                'equity_curve':[{'timestamp':t.isoformat(),'capital_brl':float(v)*10000} for t,v in legacy_mid.equity.items()],
                'summary':{'current_capital_brl':float(legacy_mid.equity.iloc[-1])*10000},
                'composite':{'satellite_realized_weight':float(legacy_mid.satellite_weight.iloc[-1])},
                'execution_checkpoint':legacy_mid.execution_state}
            restarted=continue_frozen(data,full,migrated_old,{},cfg)
            np.testing.assert_allclose(restarted.equity,legacy_full.equity,rtol=1e-12,atol=1e-12)
            np.testing.assert_allclose(restarted.positions.loc[idx[799]:],legacy_full.positions.loc[idx[799]:],rtol=1e-12,atol=1e-12)
            digest=hashlib.sha256(legacy_full.equity.to_numpy().tobytes()+legacy_full.positions.to_numpy().tobytes()).hexdigest()
            print('PASS initial legacy inference and generated durable checkpoint restart; synthetic equity+position hash',digest)
        pc_module.PROJECT,pc_module.baseline=saved_project,saved_baseline

if __name__ == "__main__":
    unittest.main()
