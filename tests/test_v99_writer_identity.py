"""Synthetic-only V99 official writer history admission regression; fixture in child process."""
import sys
import subprocess
import unittest
from pathlib import Path

class V99WriterIdentityReviewTest(unittest.TestCase):
    def test_synthetic_writer_history_admission(self):
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--synthetic-fixture"],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=180)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn("PASS valid preserved baseline preferred",result.stdout)
        self.assertEqual(result.stdout.count("REJECT before any output"),25)

def synthetic_fixture():
    from pathlib import Path
    import sys
    from copy import deepcopy
    import numpy as np
    import pandas as pd
    from types import SimpleNamespace
    root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(root),str(root/'scripts')]
    from cryptoai_v13.data import FuturesData
    from cryptoai_v13.paper_execution import exact_fast
    from cryptoai_v13.v99 import V99AsymmetricSpec
    from cryptoai_v13.v99_r4 import V99R4ControlSpec
    from cryptoai_v13.v99_paper_execution import build_frozen_v99
    from paper_continuation import continue_frozen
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

    import json, tempfile, types
    # Avoid importing unrelated production file/data readers. Actual writer main,
    # _ledger, load_state and durable continuation remain unchanged and are run.
    op=types.ModuleType('paper_once_opportunity_v1_incremental');op.write_json=lambda *args:None
    v16=types.ModuleType('paper_once_v16_incremental');v16.build_v16=lambda *args:None
    sys.modules[op.__name__]=op;sys.modules[v16.__name__]=v16
    import paper_once_v99_incremental as writer
    import paper_continuation as pc
    candidate={"version":"SYNTH-V99-1","name":"SYNTH Frozen V99","mode":"PAPER_ONLY","strict_research_gate":"BACKTEST_VALIDATED_FORWARD_PENDING","paper":{"initial_capital_brl":10000},"frozen_composite":{"architecture":"SYNTH","maximum_satellite_weight":.1,"rebalance_hours":720},"objective":"invented","disclosure":"synthetic only"}
    oldledger=writer._ledger(candidate,prefix,idx[0],cutoff)
    oldledger['execution_checkpoint']=cp
    prev={"candidate":candidate['name'],"candidate_version":candidate['version'],"initialized_at_utc":idx[0].isoformat(),"paper_start_after_timestamp":idx[0].isoformat(),"latest_data_timestamp":cutoff.isoformat(),"mode":"PAPER_ONLY","track":"v99","execution_checkpoint":cp}
    writer.build_v99=lambda c:(data,full,{"name":"SYNTH_PARENT"},[])
    writer.load_execution=lambda p:cfg

    MISSING=object()
    def invoke(prior,ledger,expect_block=False, forbid_build=False,direct_null=False,preserved=MISSING,prior_null=False):
        with tempfile.TemporaryDirectory() as temp:
            project=Path(temp);pc.PROJECT=project;writer.PROJECT=project
            writer.CONFIG_PATH=project/'config.json';writer.CONFIG_PATH.write_text(json.dumps(candidate))
            writer.STATE_PATH=project/'state.json';writer.SNAPSHOT_PATH=project/'snapshot.json';writer.LEDGER_PATH=project/'ledger.json'
            if prior is not None or prior_null:writer.STATE_PATH.write_text(json.dumps(prior))
            if ledger is not None or direct_null:writer.LEDGER_PATH.write_text(json.dumps(ledger))
            (project/'reports').mkdir();(project/'reports'/'paper_v16_ledger.json').write_text(json.dumps({'execution_checkpoint':cp['parent']}))
            if preserved is not MISSING:
                b=project/'reports'/'published_baseline';b.mkdir();(b/writer.LEDGER_PATH.name).write_text(json.dumps(preserved))
            outputs={};writer.write_json=lambda path,payload:outputs.__setitem__(path.name,deepcopy(payload))
            import contextlib,io
            original_builder=writer.build_v99
            if forbid_build:
                def no_market_build(*args):raise AssertionError('history admission must precede market build')
                writer.build_v99=no_market_build
            if expect_block:
                try:
                    with contextlib.redirect_stdout(io.StringIO()):writer.main()
                except RuntimeError as e:
                    assert not outputs,outputs;print('REJECT before any output:',e);return
                else:raise AssertionError('unsafe writer did not block')
                finally:writer.build_v99=original_builder
            with contextlib.redirect_stdout(io.StringIO()):writer.main()
            assert len(outputs)==3
            return outputs['ledger.json'],outputs['state.json']

    healthy,hs=invoke(prev,oldledger)
    assert healthy['equity_curve'][:len(oldledger['equity_curve'])]==oldledger['equity_curve']
    assert healthy['summary']['current_capital_brl']==round(float(full.equity.iloc[-1])*10000,2)
    print('PASS healthy actual writer preserves published prefix, capital, cutoff and checkpoint')
    cases=[('state missing',None,oldledger),('state version changed',{**prev,'candidate_version':'OTHER'},oldledger),('ledger missing',prev,None),('state candidate changed',{**prev,'candidate':'OTHER'},oldledger),('ledger version changed',prev,{**oldledger,'candidate_version':'OTHER'}),('ledger candidate changed',prev,{**oldledger,'candidate':'OTHER'}),('ledger empty curve',prev,{**oldledger,'equity_curve':[]}),('state cutoff changed',{**prev,'latest_data_timestamp':idx[n-2].isoformat()},oldledger),('state boundary changed',{**prev,'paper_start_after_timestamp':idx[1].isoformat()},oldledger),('state future cutoff',{**prev,'latest_data_timestamp':idx[-1].isoformat()},oldledger),('base capital changed',prev,{**oldledger,'base_capital_brl':20000}),('state checkpoint changed',{**prev,'execution_checkpoint':None},oldledger),('ledger missing checkpoint',prev,{k:v for k,v in oldledger.items() if k!='execution_checkpoint'}),('curve final timestamp changed',prev,{**oldledger,'equity_curve':oldledger['equity_curve'][:-1]}),('curve start timestamp changed',prev,{**oldledger,'equity_curve':oldledger['equity_curve'][1:]}),('wrong state track',{**prev,'track':'v16'},oldledger),('wrong ledger mode',prev,{**oldledger,'mode':'LIVE'})]
    for name,state,ledger in cases:
        print(name,end=': ');invoke(state,ledger,expect_block=True,forbid_build=True)
    # A genuinely fresh start (neither prior state nor ledger) remains possible.
    first,fs=invoke(None,None)
    assert first['paper_start_after_timestamp']==idx[-1].isoformat() and len(first['equity_curve'])==1
    print('PASS completely fresh initialization')

    # Legacy writer outputs include no execution_checkpoint in ledger but initial
    # incremental state included an explicit null. Preserve this proven contract.
    legacy={k:v for k,v in oldledger.items() if k!='execution_checkpoint'}
    legacy_prev={**prev,'execution_checkpoint':None,'current_simulated_positions':prefix.positions.iloc[-1].to_dict()}
    legacy_out,legacy_state=invoke(legacy_prev,legacy)
    assert legacy_out['equity_curve'][:len(legacy['equity_curve'])]==legacy['equity_curve']
    assert isinstance(legacy_out['execution_checkpoint'],dict) and legacy_state['execution_checkpoint']==legacy_out['execution_checkpoint']
    import hashlib
    finger=hashlib.sha256(json.dumps(legacy_out['equity_curve'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    print('PASS legitimate legacy ledger omission + state null, durable checkpoint emitted; published curve hash',finger)

    # Direct file and preferred preserved-baseline path are independently tested
    # with actual temporary on-disk JSON, no mocks to the baseline reader.
    for label,opts in [('direct null',{'direct_null':True}),('preserved null',{'preserved':None}),('preserved null masks direct valid',{'preserved':None,'ledger':oldledger}),('direct nonmapping',{'ledger':[]}),('preserved nonmapping',{'preserved':[]}),('direct scalar',{'ledger':42}),('preserved scalar',{'preserved':'bad'})]:
        print(label,end=': ');oldarg=opts.pop('ledger',None);invoke(None,oldarg,expect_block=True,forbid_build=True,**opts)
    print('existing null state',end=': ');invoke(None,None,expect_block=True,forbid_build=True,prior_null=True)
    # A legitimate preserved file is still preferred over the local output path.
    chosen,_=invoke(prev,None,direct_null=True,preserved=oldledger)
    assert chosen['equity_curve']==healthy['equity_curve']
    print('PASS valid preserved baseline preferred over local output path')

if __name__ == "__main__":
    if sys.argv[1:] == ["--synthetic-fixture"]:
        synthetic_fixture()
    else:
        unittest.main()
