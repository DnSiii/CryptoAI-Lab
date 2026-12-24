"""Pure synthetic physical fee arithmetic extracted from audited E1 diagnostic.
No source readers, historical ledgers, strategy replay, market network or order access.
"""
import math
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")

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

