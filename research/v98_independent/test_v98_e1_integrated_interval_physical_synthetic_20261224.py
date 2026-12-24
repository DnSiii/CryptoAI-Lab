import copy,json,random,unittest
from . import v98_e1_integrated_interval_physical_synthetic_20261224 as p
from . import v98_e1_integrated_interval_decimal_oracle_20261224 as o
A=p.A
def book(v=0.):return {a:float(v) for a in A}
def first(v):d=book();d[A[0]]=v;return d
def event(i,mark,fill=None,target=None,funding=None,volume=None):
    source=funding or {}
    return {"scope":p.SCOPED,"index":i,"mark_open":mark,"fill_open":mark.copy() if fill is None else fill,
            "intent":None if target is None else {"decided_index":i-1,"target":target},
            "expected_settlement_assets":list(source),"funding_intervals":source,"completed_index":i,"completed":True,
            "completed_quote_volume":book(1000) if volume is None else volume,
            "completed_mark_bar":{"scope":p.SCOPED,"index":i,"completed":True,"low":{a:v*.99 for a,v in mark.items()},"high":{a:v*1.01 for a,v in mark.items()}}}
def f(i,r,lo,hi,exact=None,censored=False):
    d={"scope":p.SCOPED,"index":i,"rate":r,"lower_mark":lo,"upper_mark":hi,"left_censored":censored}
    if exact is not None:d["synthetic_exact_mark"]=exact
    return d
def close(i,mark):return {"scope":p.SCOPED,"index":i,"completed":True,"mark_close":mark}
class IntegratedTests(unittest.TestCase):
    def test_signed_funding_intervals(self):
        self.assertEqual(p.local_funding_interval(2,.01,90,110),(-2.2,-1.8))
        self.assertEqual(p.local_funding_interval(-2,.01,90,110),(1.8,2.2))
        self.assertEqual(p.local_funding_interval(2,-.01,90,110),(1.8,2.2))
        self.assertEqual(p.local_funding_interval(-2,-.01,90,110),(-2.2,-1.8))
        start=p.init(book(100));t=first(.2);t[A[1]]=-.2;fill=book(100.1)
        events=[event(0,book(100),fill,t),event(1,book(100),funding={A[0]:f(1,.001,98,102,100),A[1]:f(1,.001,98,102,100)})]
        for mode in p.MODES:
            z=p.replay(start,events,12,mode)
            self.assertEqual(z["status"],"SYNTHETIC_COMPLETE");o.check(start,events,12,mode,None,z)
            row=z["rows"][1];self.assertLess(row["funding"][A[0]]["selected_cash"],0);self.assertGreater(row["funding"][A[1]]["selected_cash"],0)
        z=p.replay(start,events,12,"LOWER")
        self.assertEqual(z["rows"][1]["funding"][A[0]]["selected_cash"],z["rows"][1]["funding"][A[0]]["lower_cash"])
        self.assertEqual(z["rows"][1]["funding"][A[1]]["selected_cash"],z["rows"][1]["funding"][A[1]]["lower_cash"])
    def test_degenerate_exact_fixture(self):
        start=p.init(book(100));events=[event(0,book(100),target=first(.2)),event(1,book(101),funding={A[0]:f(1,.001,101,101,101)})]
        results=[p.replay(start,events,4,m) for m in p.MODES]
        self.assertEqual([z["ending_state"]["equity"] for z in results],[results[0]["ending_state"]["equity"]]*3)
        for m,z in zip(p.MODES,results):o.check(start,events,4,m,None,z)
    def test_causal_and_coverage_denials(self):
        start=p.init(book(100));good=event(0,book(100),target=first(.2),funding={A[0]:f(0,.001,99,101,100,censored=True)})
        for mutate in (lambda e:e.update(scope="HISTORICAL"),
                       lambda e:e["intent"].update(decided_index=0),
                       lambda e:e.update(expected_settlement_assets=[]),
                       lambda e:e.update(expected_settlement_assets=[A[0],A[0]]),
                       lambda e:e["funding_intervals"][A[0]].update(index=1),
                       lambda e:e["funding_intervals"][A[0]].update(lower_mark=102),
                       lambda e:e["funding_intervals"][A[0]].update(synthetic_exact_mark=200),
                       lambda e:e["funding_intervals"][A[0]].update(rate=float("nan")),
                       lambda e:e.update(completed_index=-1),
                       lambda e:e["completed_mark_bar"].update(completed=False)):
            z=copy.deepcopy(good);mutate(z)
            with self.assertRaises(ValueError):p.replay(start,[z],1,"LOWER")
        e=event(1,book(100),funding={A[0]:f(1,.001,99,101,censored=True)})
        with self.assertRaises(ValueError):p.replay(start,[good,e],1,"LOWER")
        e=event(0,book(100),funding={A[0]:f(0,.001,99,101)})
        with self.assertRaises(ValueError):p.replay(start,[e],1,"EXACT_SYNTHETIC_FIXTURE")
    def test_premark_gap_not_erased(self):
        start=p.init(book(100));m=book(100);m[A[0]]=140.
        events=[event(0,book(100),target=first(.35)),event(1,m),event(2,book(100))]
        for mode in ("LOWER","UPPER"):
            z=p.replay(start,events,12,mode);self.assertEqual(z["status"],"REJECTED_SYNTHETIC_RISK")
            self.assertEqual(len(z["rows"]),2);self.assertIn("PREMARK_HARD_CAP",z["rows"][-1]["risk_failures"])
            self.assertFalse(z["rows"][-1]["trade"]["post_risk"]["hard_breach"]);o.check(start,events,12,mode,None,z)
    def test_zero_volume_and_envelope_adversary(self):
        start=p.init(book(100));v=book(1000);v[A[0]]=0
        e=event(0,book(100),target=first(.2),volume=v)
        z=p.replay(start,[e],1,"LOWER");self.assertIn("ZERO_VOLUME_FILL",z["rows"][0]["risk_failures"])
        o.check(start,[e],1,"LOWER",None,z)
        e=event(0,book(100),target=first(.35));e["completed_mark_bar"]["high"][A[0]]=180.
        z=p.replay(start,[e],1,"LOWER");self.assertIn("CONSERVATIVE_MARK_RISK",z["rows"][0]["risk_failures"])
        self.assertFalse(z["rows"][0]["completed_mark_envelope"]["same_open_trade_allowed"]);o.check(start,[e],1,"LOWER",None,z)
    def test_terminal_is_mark_not_fill(self):
        start=p.init(book(100));ev=[event(0,book(100),target=first(.2))];c=close(0,book(100.5))
        z=p.replay(start,ev,12,"LOWER",c);t=z["terminal"]
        self.assertIsNone(t["fills"]);self.assertEqual(t["fee"],0.);self.assertIsNone(t["funding"])
        self.assertGreater(t["marked_equity"],z["ending_state"]["equity"]);o.check(start,ev,12,"LOWER",c,z)
        e=close(0,book(105))
        with self.assertRaises(ValueError):p.replay(start,ev,12,"LOWER",e)
    def test_future_mutation_and_oracle_tamper(self):
        start=p.init(book(100));ev=[event(0,book(100),target=first(.22)),event(1,book(100),funding={A[0]:f(1,.001,99,101)})]
        z=p.replay(start,ev,12,"LOWER");x=copy.deepcopy(ev);x[1]=event(1,book(99),target=first(-.1))
        self.assertEqual(z["rows"][0],p.replay(start,x,12,"LOWER")["rows"][0])
        for mutate in (lambda d:d["rows"][1]["funding"][A[0]].update(selected_cash=100.),
                       lambda d:d["rows"][0]["trade"].update(fee=42.),
                       lambda d:d["rows"][0]["completed_mark_envelope"].update(corners=80),
                       lambda d:d["rows"][0]["next_pending"].update({A[0]:.5})):
            x=copy.deepcopy(z);mutate(x)
            with self.assertRaises(ValueError):o.check(start,ev,12,"LOWER",None,x)
    def test_determinism_two_paths_five_costs(self):
        rng=random.Random(20261224);mark=book(100);start=p.init(mark);events=[]
        for i in range(150):
            mark={a:mark[a]*(1+rng.uniform(-.004,.004)) for a in A}
            fill={a:mark[a]*(1+rng.uniform(-.001,.001)) for a in A}
            t={a:rng.uniform(-.18,.18) for a in A} if i%6==0 else None
            fund={a:f(i,rng.uniform(-.0003,.0003),mark[a]*.997,mark[a]*1.003) for a in A} if i%8==0 else {}
            events.append(event(i,mark.copy(),fill,t,fund))
        terminal=close(149,{a:mark[a]*1.002 for a in A});receipts={}
        for scale in p.COSTS:
            for mode in ("LOWER","UPPER"):
                z=p.replay(start,events,scale,mode,terminal)
                self.assertEqual(z["status"],"SYNTHETIC_COMPLETE")
                self.assertEqual(p.digest(z),p.digest(p.replay(start,events,scale,mode,terminal)))
                receipt=o.check(start,events,scale,mode,terminal,z)
                self.assertEqual(receipt["rows"],150);self.assertTrue(receipt["terminal_mark_checked"])
                receipts[f"{scale}x_{mode}"]=dict(receipt,ledger_sha256=p.digest(z))
        print("V98_INTEGRATED_SYNTHETIC_RECEIPTS",json.dumps(receipts,sort_keys=True),flush=True)
if __name__=="__main__":unittest.main()
