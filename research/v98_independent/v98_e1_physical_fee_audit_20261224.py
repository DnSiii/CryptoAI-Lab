"""V98 TRAIN-only physical-accounting diagnostic, no economics rescue/admission.

Existing frozen candidate reports use fee = c*sum(|target-marked|). A target
specified as post-fee weights requires actual trades = target*(1-fee)-marked,
in pre-fee-equity units. This module separately measures discrepancy, and
checks marked exposures before frozen trade decisions. No candidate is replayed.
"""
import argparse,gzip,json,math,hashlib
from pathlib import Path
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
S=("1x","2x","4x","8x","12x")

def exact_fee(marked,target,c):
    """Unique self-financing fee root for gross target <=1 and c<1.
    f = c * L1(target*(1-f) - marked). Bisection, monotone contraction.
    """
    if not (0<=c<1 and sum(abs(x) for x in target.values())<=1+1e-10):raise ValueError("FEE_CONTRACTION_DOMAIN")
    if not all(math.isfinite(v) for v in (*marked.values(),*target.values())):raise ValueError("FEE_NONFINITE")
    def residual(f):return f-c*math.fsum(abs((1-f)*target[a]-marked[a]) for a in A)
    lo=0.;hi=1.
    if residual(hi)<=0:raise ValueError("FEE_RUIN")
    for _ in range(60):
        mid=(lo+hi)*.5
        if residual(mid)<0:lo=mid
        else:hi=mid
    f=(lo+hi)*.5
    if abs(residual(f))>1e-12:raise ValueError("FEE_RESIDUAL")
    return f

def signed_notional(marked,target,c):
    f=exact_fee(marked,target,c)
    trades={a:(1-f)*target[a]-marked[a] for a in A}
    if not math.isclose(f,c*math.fsum(abs(v) for v in trades.values()),rel_tol=1e-10,abs_tol=1e-12):raise ValueError("PHYSICAL_FEE")
    return f,trades

def fixed_reduction(marked,q,c):
    """Off-clock reduction q is in units, not fractions of post-fee collateral."""
    if any(not 0<=v<=1 for v in q.values()):raise ValueError("QUEUE_RANGE")
    residual={a:marked[a]*(1-q[a]) for a in A}
    trades={a:residual[a]-marked[a] for a in A}
    f=c*math.fsum(abs(v) for v in trades.values())
    if f>=1:raise ValueError("QUEUE_RUIN")
    return f,{a:w/(1-f) for a,w in residual.items()}

def audit_file(p,expected_digest,c):
    h=hashlib.sha256();n=0;pending={a:0. for a in A};d={"marked_gross_max":0.,"marked_asset_max":0.,"postgross_max":0.,"postasset_max":0.,
        "marked_hard_cap_breaches":0,"post_hard_cap_breaches":0,"strategic_fee_in_equity_units_absolute_difference":0.,
        "strategic_fee_max_abs_difference":0.,"offclock_fee_max_abs_difference":0.,
        "offclock_unit_reduction_max_abs_target_weight_difference":0.,"strategic_nonzero_diff_rows":0,"offclock_nonzero_diff_rows":0}
    with gzip.open(p,"rb") as z:
        for line in z:
            h.update(line);r=json.loads(line);m=r["marked"];w=r["weights"]
            if r["index"]!=744+n:raise ValueError("INDEX_SCOPE")
            for label,b in (("marked",m),("post",w)):
                gross=math.fsum(abs(v) for v in b.values());asset=max(abs(v) for v in b.values())
                gkey="marked_gross_max" if label=="marked" else "postgross_max"
                akey="marked_asset_max" if label=="marked" else "postasset_max"
                d[gkey]=max(d[gkey],gross);d[akey]=max(d[akey],asset)
                d[label+"_hard_cap_breaches"]+=int(gross>1+1e-10 or asset>.4+1e-10)
            if r["kind"]=="strategic":
                f,_=signed_notional(m,w,c);delta=abs(f-r["fee_return"])
                d["strategic_fee_in_equity_units_absolute_difference"]+=r["pre"]*delta
                d["strategic_fee_max_abs_difference"]=max(d["strategic_fee_max_abs_difference"],delta)
                d["strategic_nonzero_diff_rows"]+=int(delta>1e-12)
            else:
                f,t=fixed_reduction(m,pending,c);delta=abs(f-r["fee_return"])
                diff=max(abs(t[a]-w[a]) for a in A)
                d["offclock_fee_max_abs_difference"]=max(d["offclock_fee_max_abs_difference"],delta)
                d["offclock_unit_reduction_max_abs_target_weight_difference"]=max(d["offclock_unit_reduction_max_abs_target_weight_difference"],diff)
                d["offclock_nonzero_diff_rows"]+=int(diff>1e-12)
            pending=r["queue"];n+=1
    if h.hexdigest()!=expected_digest or n!=26304:raise ValueError("LEDGER_HASH_OR_COUNT")
    d["rows"]=n;d["ledger_sha256"]=h.hexdigest()
    return d

def audit(root,name):
    root=Path(root).resolve()
    if "v98_independent" not in root.parts or name not in ("rd2","rd3","rd4"):raise ValueError("TRAIN_NAMESPACE")
    r=json.loads((root/(name+"-training.json")).read_text())
    if r["candidate"]!="V98-FWD-E1-"+name.upper() or r["holdout_accessed"] is not False or r["promotion_eligible"] is not False or "REJECT" not in r["decision"]:raise ValueError("FROZEN_REJECTED_ONLY")
    return {"candidate":r["candidate"],"canonical_decision":r["decision"],"diagnostic_only":True,"economic_replay":False,
            "promotion_eligible":False,"actual_order_simulated":False,"holdout_accessed":False,
            "scenarios":{s:audit_file(root/f"{name}_{s}_ledger.jsonl.gz",r["ledger_sha256"][s],.0007*int(s[:-1])) for s in S}}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--candidate",required=True);p.add_argument("--out",required=True);a=p.parse_args()
    out=Path(a.out).resolve()
    if "v98_independent" not in out.parts:raise ValueError("OUTPUT_SCOPE")
    d=audit(a.root,a.candidate);out.write_text(json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n");print(json.dumps(d,sort_keys=True,allow_nan=False))
