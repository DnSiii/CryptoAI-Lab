"""Independent V98 C27 continuation accounting audit. TRAINING ONLY, no model tuning.

Reconciles actual continuation ledger against authenticated training bars/funding,
prior book, frozen complete full-history replay and all five fixed cost regimes.
The audit arithmetic never imports the engine or its governor. The driver imports
frozen engines solely to generate reference/test rows.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

ASSETS=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCALES=(1.,2.,4.,8.,12.)
ASSET_BUFFER=.30769230769230776
GROSS_BUFFER=.8823529411764706
COST=.0006
PIN_PRICE="01e7bdeb8bcaf34ee898e322cf20f4479c0e25a9066b40f8cd2446286259f8a8"
PIN_FUND="f33094dfc065aa862a529d46f36e15f8a418ab085780214a0423488d2ff49622"
PIN_CARRY={"1x":"d04974233e5ffcd7bd02d7f066ae334fdcbf1a9afd80ab0385f186d33d135a85",
           "2x":"4929795df61116fd74f2d3701e944dc621eb8f34a4f3c6a6c7fca415bedf26fb",
           "4x":"45ebd09a40bbb2d8c628b1b932b3f9f27d30a19421c4360b5b73699020b004b1"}
FIXED_SPLIT=12000
FIXED_SPLIT_2=18000
N=27048

def require_equal(actual, expected, label):
    if type(actual) in (int,float) and type(expected) in (int,float):
        if not math.isfinite(actual) or not math.isfinite(expected) or not math.isclose(actual,expected,rel_tol=1e-10,abs_tol=1e-11):
            raise ValueError("CONT_AUDIT_"+label)
    elif actual != expected:
        raise ValueError("CONT_AUDIT_"+label)

def book_equal(actual,expected,label):
    if set(actual)!=set(ASSETS) or set(expected)!=set(ASSETS):
        raise ValueError("CONT_AUDIT_ASSETS_"+label)
    for a in ASSETS:
        require_equal(actual[a],expected[a],label+"_"+a)

def digest_state(state):
    payload=(json.dumps(state,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    return hashlib.sha256(payload).hexdigest()

def audit_continuation(bars,funding,state,result,warmup,scale,reference=None):
    if scale not in SCALES:
        raise ValueError("CONT_AUDIT_COST_SCALE")
    if set(bars)!=set(ASSETS) or set(funding)!=set(ASSETS):
        raise ValueError("CONT_AUDIT_INPUT_ASSETS")
    n=len(bars[ASSETS[0]])
    if n<2 or any(len(bars[a])!=n for a in ASSETS):
        raise ValueError("CONT_AUDIT_INPUT_LENGTH")
    rows=result["ledger"]
    if len(rows)!=n or result["hours"]!=n or result["scale"]!=scale:
        raise ValueError("CONT_AUDIT_RESULT_LENGTH")
    if reference is not None and len(reference)!=n:
        raise ValueError("CONT_AUDIT_REFERENCE_LENGTH")
    start=state["absolute_index"]
    prior=dict(state["weights"])
    queued=dict(state["queued"])
    previous_open=dict(state["previous_open"])
    eq=state["equity"]
    peak=state["peak"]
    maxdd=0.
    counts={"strategic":0,"safety":0,"hold":0}
    for t,row in enumerate(rows):
        index=start+t
        require_equal(row["index"],index,"INDEX")
        moves={a:bars[a][t][0]/previous_open[a]-1 for a in ASSETS}
        price=sum(prior[a]*moves[a] for a in ASSETS)
        native=sum(-prior[a]*funding[a].get(t,0.) for a in ASSETS)
        factor=1+price+native
        if not math.isfinite(factor) or factor<=0:
            raise ValueError("CONT_AUDIT_INSOLVENT")
        before=eq*factor
        marked={a:prior[a]*(1+moves[a])/factor for a in ASSETS}
        require_equal(row["gross_return"],price,"GROSS")
        require_equal(row["funding_return"],native,"FUNDING")
        kind=("strategic" if index>=warmup+1 and (index-(warmup+1))%168==0
              else ("safety" if any(queued.values()) else "hold"))
        require_equal(row["order_type"],kind,"CLOCK")
        counts[kind]+=1
        after=row["weights_after_fill"]
        if set(after)!=set(ASSETS) or any(type(after[a]) not in (int,float) or not math.isfinite(after[a]) or after[a]<-1e-11 or after[a]>.40+1e-10 for a in ASSETS) or sum(after.values())>.90+1e-10:
            raise ValueError("CONT_AUDIT_CAP")
        if kind!="strategic":
            book_equal(after,{a:marked[a]*(1-queued[a]) for a in ASSETS},"OFF_CLOCK_TRADE")
        turn=sum(abs(after[a]-marked[a]) for a in ASSETS)
        fee=turn*COST*scale
        if fee>=1:
            raise ValueError("CONT_AUDIT_INSOLVENT_FEE")
        require_equal(row["turnover"],turn,"TURNOVER")
        require_equal(row["cost_return"],fee,"FEE")
        peak=max(peak,before)
        maxdd=max(maxdd,1-before/peak)
        eq=before*(1-fee)
        require_equal(row["equity"],eq,"EQUITY")
        peak=max(peak,eq)
        maxdd=max(maxdd,1-eq/peak)
        trim={a:min(after[a],ASSET_BUFFER) for a in ASSETS}
        total=sum(trim.values())
        if total>GROSS_BUFFER:
            trim={a:v*GROSS_BUFFER/total for a,v in trim.items()}
        queued={a:0. if after[a]<=1e-12 else max(0.,min(1.,1-trim[a]/after[a])) for a in ASSETS}
        book_equal(row["queued_next_open_sell_fractions"],queued,"NEXT_QUEUE")
        if reference is not None:
            ref=reference[t]
            # Full frozen replay has richer fields than continuation kernel.
            for k in ("index","equity","turnover","cost_return","gross_return","funding_return","order_type","weights_after_fill","queued_next_open_sell_fractions"):
                if row[k]!=ref[k]:
                    raise ValueError("CONT_AUDIT_FROZEN_REFERENCE_"+k+"_"+str(index))
            book_equal(ref["weights_before_fill"],marked,"REFERENCE_MARK")
            require_equal(ref["pre_fill_equity"],before,"REFERENCE_PRE_FILL")
        prior=dict(after)
        previous_open={a:bars[a][t][0] for a in ASSETS}
    marked_final=eq*(1+sum(prior[a]*(bars[a][-1][3]/bars[a][-1][0]-1) for a in ASSETS))
    maxdd=max(maxdd,1-marked_final/max(peak,marked_final))
    require_equal(result["final_equity"],marked_final,"TERMINAL_CLOSE")
    require_equal(result["max_drawdown"],maxdd,"DRAWDOWN")
    out=result["carry_out"]
    for k,v in {"equity":eq,"peak":peak,"decision_equity":eq,"decision_peak":peak,
                "absolute_index":start+n}.items():
        require_equal(out[k],v,"CARRY_"+k)
    book_equal(out["weights"],prior,"CARRY_BOOK")
    book_equal(out["queued"],queued,"CARRY_QUEUE")
    book_equal(out["previous_open"],previous_open,"CARRY_OPEN")
    for a in ASSETS:
        if out["histories"][a]!=state["histories"][a]+[float(x[3]) for x in bars[a]]:
            raise ValueError("CONT_AUDIT_CARRY_HISTORY")
    return {"checked_hours":n,"clock_counts":counts,"terminal_equity":marked_final,
            "carry_sha256":digest_state(out),"independent_accounting_reconciled":True}

def checkpoint_from_prefix(bars,prefix,split):
    if len(prefix)!=split-1 or prefix[-1]["index"]!=split-1:
        raise ValueError("CONT_AUDIT_PREFIX")
    last=prefix[-1]
    eq=last["equity"]
    peak=max([10000.]+[max(r["equity"],r["pre_fill_equity"]) for r in prefix])
    return dict(equity=eq,peak=peak,weights=dict(last["weights_after_fill"]),
                queued=dict(last["queued_next_open_sell_fractions"]),
                histories={a:[float(x[3]) for x in bars[a][:split]] for a in ASSETS},
                previous_open={a:float(bars[a][split-1][0]) for a in ASSETS},
                decision_equity=eq,decision_peak=peak,absolute_index=split)

def audit_training(prices,manifest,funding_path):
    from .v98_phase243_training_reader import load,START_MS
    from .v98_c27_authenticated_runner import replay
    from .v98_c27_variable_horizon_kernel import continue_replay
    from .v98_c27_training_checkpoint import build_checkpoint
    from .v98_composed_c26 import WARMUP
    from .v98_c27_cross_executor_continuation_audit import isolated_continue
    data=load(prices,manifest,funding_path)
    if data["hours"]!=N or data["holdout_accessed"] is not False or data["price_manifest_sha256"]!=PIN_PRICE or data["funding_manifest_sha256"]!=PIN_FUND:
        raise ValueError("CONT_AUDIT_UNPINNED_TRAINING_SOURCE")
    bars=data["bars"]
    rates={a:{(t-START_MS)//3600000:v for t,v in data["funding"][a].items()} for a in ASSETS}
    out={}
    def suffix_input(lo,hi):
        return ({a:bars[a][lo:hi] for a in ASSETS},
                {a:{t-lo:v for t,v in rates[a].items() if lo<=t<hi} for a in ASSETS})
    for scale in SCALES:
        key=f"{int(scale)}x"
        summary,full=replay(bars,rates,scale)
        st=checkpoint_from_prefix(bars,full[:FIXED_SPLIT-1],FIXED_SPLIT)
        b,f=suffix_input(FIXED_SPLIT,N)
        res=continue_replay(b,f,scale,st)
        straight=audit_continuation(b,f,st,res,WARMUP,scale,full[FIXED_SPLIT-1:])
        require_equal(res["final_equity"],summary["final_equity"],"FULL_FINAL")
        # Cross-executor chain; use first carry-out, never a second reconstruction.
        b1,f1=suffix_input(FIXED_SPLIT,FIXED_SPLIT_2)
        one=isolated_continue(b1,f1,scale,st)
        checked_one=audit_continuation(b1,f1,st,one,WARMUP,scale,
                                      full[FIXED_SPLIT-1:FIXED_SPLIT_2-1])
        b2,f2=suffix_input(FIXED_SPLIT_2,N)
        two=isolated_continue(b2,f2,scale,one["carry_out"])
        checked_two=audit_continuation(b2,f2,one["carry_out"],two,WARMUP,scale,
                                      full[FIXED_SPLIT_2-1:])
        require_equal(two["final_equity"],summary["final_equity"],"STITCH_FINAL")
        cp=build_checkpoint(bars,full)
        independent=checkpoint_from_prefix(bars,full,N)
        if digest_state(cp)!=digest_state(independent) or digest_state(cp)!=straight["carry_sha256"] or digest_state(cp)!=checked_two["carry_sha256"]:
            raise ValueError("CONT_AUDIT_CHECKPOINT_INDEPENDENT_MISMATCH")
        if key in PIN_CARRY and digest_state(cp)!=PIN_CARRY[key]:
            raise ValueError("CONT_AUDIT_HISTORICAL_CHECKPOINT_HASH")
        out[key]={"straight":straight,"two_processes":[checked_one,checked_two],
                  "training_final_equity":summary["final_equity"],
                  "checkpoint_sha256":digest_state(cp),"checkpoint_status":"TRAINING_RECONCILED_NOT_FUTURE_ATTESTED"}
    return {"status":"C27_FIXED_TRAINING_AUDIT_NOT_VALIDATION",
            "holdout_accessed":False,"promotion_eligible":False,
            "price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND,"scenarios":out}

def main():
    p=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","output"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    if any("v98_independent" not in x.resolve().parts for x in (a.prices,a.manifest,a.funding,a.output)):
        raise ValueError("CONT_AUDIT_NAMESPACE")
    out=audit_training(a.prices,a.manifest,a.funding)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps(out,sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
