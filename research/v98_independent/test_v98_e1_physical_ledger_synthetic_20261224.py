import copy,random,unittest,math,json
from . import v98_e1_physical_ledger_synthetic_20261224 as p
from . import v98_e1_physical_ledger_decimal_oracle_20261224 as o
A=p.A
def book(v=0):return {a:float(v) for a in A}
def first(v):x=book();x[A[0]]=v;return x
def event(i,prices,target=None,funding=None):
    return {"scope":p.SCOPED,"index":i,"open":prices,"intent":None if target is None else {"decided_index":i-1,"target":target},
            "funding":funding or {}}
def settled(i,rate,mark):return {"scope":p.SCOPED,"index":i,"rate":rate,"mark":mark}
class PhysicalTests(unittest.TestCase):
    def test_open_flip_close_signed_funding(self):
        start=p.init(book(100))
        events=[event(0,book(100),first(.25),{A[0]:settled(0,.01,120.)}),
                event(1,book(105),first(-.20),{A[0]:settled(1,.001,103.)}),
                event(2,book(103),first(0.),{A[0]:settled(2,.002,104.)})]
        for scale in p.COSTS:
            result=p.replay(start,events,scale);self.assertEqual(result["status"],"SYNTHETIC_LEDGER_COMPLETE")
            self.assertEqual(o.check(start,events,scale,result)["rows"],3)
            r=result["rows"];self.assertEqual(r[0]["funding_total"],0.)
            self.assertLess(r[1]["funding_total"],0.);self.assertGreater(r[2]["funding_total"],0.)
            self.assertAlmostEqual(r[1]["funding_total"],-r[0]["post_units"][A[0]]*.001*103.,places=11)
            self.assertAlmostEqual(r[1]["post_weights"][A[0]],-.20,places=12)
            self.assertEqual(r[2]["post_units"],book())
            self.assertEqual(p.digest(result),p.digest(p.replay(start,events,scale)))
    def test_prior_queue_offclock_exact_units(self):
        start=p.init(book(100));events=[event(0,book(100),first(.35)),event(1,book(100))]
        for scale in p.COSTS:
            x=p.replay(start,events,scale);r,s=x["rows"]
            self.assertEqual(s["kind"],"SAFETY");self.assertGreater(r["next_pending"][A[0]],0)
            self.assertAlmostEqual(s["post_units"][A[0]],r["post_units"][A[0]]*(1-r["next_pending"][A[0]]),places=12)
            self.assertAlmostEqual(s["fee"],abs(s["fill_units"][A[0]])*100*.0007*scale,places=12)
            self.assertEqual(o.check(start,events,scale,x)["rows"],2)
    def test_pre_breach_not_erased_by_queued_trim(self):
        start=p.init(book(100));event0=event(0,book(100),first(.35));q=book(100);q[A[0]]=140.
        events=[event0,event(1,q),event(2,book(100))]
        result=p.replay(start,events,12);self.assertEqual(len(result["rows"]),2)
        self.assertEqual(result["status"],"REJECTED_SYNTHETIC_RISK")
        row=result["rows"][-1];self.assertIn("PREMARK_HARD_CAP",row["risk_failures"])
        self.assertFalse(row["post_risk"]["hard_breach"])
        o.check(start,events,12,result)
    def test_event_and_clock_denials(self):
        start=p.init(book(100));e=event(0,book(100),first(.25));e["scope"]="HISTORICAL"
        with self.assertRaises(ValueError):p.replay(start,[e],1)
        e=event(0,book(100),first(.25));e["intent"]["decided_index"]=0
        with self.assertRaises(ValueError):p.replay(start,[e],1)
        e=event(0,book(100),first(.25),{A[0]:settled(1,.001,100.)})
        with self.assertRaises(ValueError):p.replay(start,[e],1)
        e=event(0,book(100),first(.5))
        with self.assertRaises(ValueError):p.replay(start,[e],1)
        e=event(0,book(100),first(.25),{A[0]:settled(0,.001,0.)})
        with self.assertRaises(ValueError):p.replay(start,[e],1)
    def test_envelope_detects_conservative_risk_but_no_orders(self):
        state,_=p.step(p.init(book(100)),event(0,book(100),first(.35)),1)
        bar={"scope":p.SCOPED,"index":0,"completed":True,"low":book(95),"high":book(105)};bar["high"][A[0]]=140
        receipt=p.completed_hour_envelope(state,bar);self.assertEqual(receipt["corners"],81)
        self.assertGreater(receipt["cap_breach_corners"],0);self.assertFalse(receipt["same_open_order_allowed"])
        o.recursive_check(o.envelope_oracle(state,bar),receipt)
        bad=copy.deepcopy(bar);bad["completed"]=False
        with self.assertRaises(ValueError):p.completed_hour_envelope(state,bad)
    def test_oracle_tamper(self):
        start=p.init(book(100));events=[event(0,book(100),first(.25)),event(1,book(99))]
        result=p.replay(start,events,12)
        for field in ("fee","pre_equity","funding_total"):
            tampered=copy.deepcopy(result);tampered["rows"][0][field]+=.01
            with self.assertRaises(ValueError):o.check(start,events,12,tampered)
        tampered=copy.deepcopy(result);tampered["rows"][0]["fill_units"][A[0]]+=.001
        with self.assertRaises(ValueError):o.check(start,events,12,tampered)
        tampered=copy.deepcopy(result);tampered["rows"][0]["pre_risk"]["hard_breach"]=True
        with self.assertRaises(ValueError):o.check(start,events,12,tampered)
    def test_200_step_five_cost_deterministic_decimal(self):
        rng=random.Random(20261224);prices=book(100);start=p.init(prices);events=[]
        for i in range(200):
            prices={a:prices[a]*(1+rng.uniform(-.006,.006)) for a in A}
            target={a:rng.uniform(-.18,.18) for a in A} if i%5==0 else None
            funding={a:settled(i,rng.uniform(-.0003,.0003),prices[a]*rng.uniform(.995,1.005)) for a in A} if i%8==0 else {}
            events.append(event(i,prices.copy(),target,funding))
        receipts={}
        for scale in p.COSTS:
            r=p.replay(start,events,scale)
            self.assertEqual(r["status"],"SYNTHETIC_LEDGER_COMPLETE")
            self.assertEqual(len(r["rows"]),200)
            self.assertEqual(p.digest(r),p.digest(p.replay(start,events,scale)))
            receipts[str(scale)]=dict(o.check(start,events,scale,r),ledger_sha256=p.digest(r))
        print("V98_SYNTHETIC_PHYSICAL_RECEIPTS",json.dumps(receipts,sort_keys=True),flush=True)
if __name__=="__main__":unittest.main()
