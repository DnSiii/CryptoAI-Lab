"""V98 physical ledger prototype — synthetic-only, no market reader or trading.

Signed units, variation collateral, prior-holding funding, self-financing fees,
prior queued unit reductions and pre/post marked exposure. This module is
intentionally not integrated with any frozen strategy or custody gate.
"""
import hashlib,json,math,itertools
from .v98_e1_self_financing_fee_20261224 import exact_fee

A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCOPED="SYNTHETIC_ONLY_NOT_EXCHANGE_EXECUTION"
COSTS=(1,2,4,8,12)
def vector(x):
    if not isinstance(x,dict) or set(x)!=set(A) or any(type(v) not in (int,float) or not math.isfinite(v) for v in x.values()):
        raise ValueError("PHYSICAL_VECTOR")
    return {a:float(x[a]) for a in A}
def positive(x):
    x=vector(x)
    if any(v<=0 for v in x.values()):raise ValueError("PHYSICAL_PRICE")
    return x
def weights(units,prices,e):
    if not math.isfinite(e) or e<=0:raise ValueError("PHYSICAL_RUIN")
    return {a:units[a]*prices[a]/e for a in A}
def risk(w):
    gross=math.fsum(abs(v) for v in w.values());asset=max(abs(v) for v in w.values())
    return {"gross":gross,"max_asset":asset,"hard_breach":gross>1+1e-10 or asset>.4+1e-10}
def init(prices,index=-1,equity=10000.):
    if not math.isfinite(equity) or equity<=0:raise ValueError("PHYSICAL_INITIAL_CAPITAL")
    zero={a:0. for a in A}
    return {"index":index,"equity":equity,"peak":equity,"prices":positive(prices),"units":zero.copy(),"pending":zero.copy(),"pending_decided_index":index}
def reduction_queue(w):
    # Fixed synthetic engineering buffer, not candidate parameters.
    clipped={a:math.copysign(min(abs(w[a]),.30),w[a]) for a in A};g=math.fsum(abs(v) for v in clipped.values())
    if g>.85:clipped={a:v*.85/g for a,v in clipped.items()}
    q={a:0. if abs(w[a])<1e-15 else max(0.,min(1.,1-abs(clipped[a]/w[a]))) for a in A}
    return {a:0. if v<1e-12 else v for a,v in q.items()}
def step(state,event,scale):
    if event.get("scope")!=SCOPED or event.get("index")!=state["index"]+1 or scale not in COSTS:raise ValueError("SYNTHETIC_SCOPE_OR_CLOCK")
    i=event["index"];price=positive(event["open"]);prior=positive(state["prices"]);q0=vector(state["units"])
    pending=vector(state["pending"])
    if state["pending_decided_index"]>=i or any(not 0<=x<=1 for x in pending.values()):raise ValueError("PENDING_CLOCK_OR_RANGE")
    if not isinstance(event.get("funding"),dict) or not set(event["funding"])<=set(A):raise ValueError("FUNDING_SCHEMA")
    fterms={a:0. for a in A}
    for a,entry in event["funding"].items():
        if entry.get("scope")!=SCOPED or entry.get("index")!=i or set(entry)!={"scope","index","rate","mark"}:raise ValueError("FUNDING_EVENT_ORIGIN")
        rate=entry["rate"];mark=entry["mark"]
        if type(rate) not in (int,float) or type(mark) not in (int,float) or not math.isfinite(rate) or not math.isfinite(mark) or mark<=0:raise ValueError("FUNDING_NUMERIC")
        fterms[a]=-q0[a]*mark*rate
    pnl={a:q0[a]*(price[a]-prior[a]) for a in A}
    gross=math.fsum(pnl.values());funding=math.fsum(fterms.values())
    mark_equity=state["equity"]+gross+funding
    before=weights(q0,price,mark_equity);rb=risk(before)
    c=.0007*scale;intent=event.get("intent")
    if intent is not None:
        if intent.get("decided_index")!=i-1 or set(intent)!={"decided_index","target"}:raise ValueError("INTENT_NOT_PREVIOUS_COMPLETED_CLOCK")
        target=vector(intent["target"])
        if risk(target)["hard_breach"]:raise ValueError("TARGET_HARD_CAP")
        fee_fraction=exact_fee(before,target,c)
        collateral=mark_equity*(1-fee_fraction)
        q1={a:target[a]*collateral/price[a] for a in A};kind="STRATEGIC"
    else:
        # A queue is a fraction of prior units to reduce at the next open,
        # never a desired post-fee collateral fraction or a reactive current trade.
        q1={a:q0[a]*(1-pending[a]) for a in A}
        kind="SAFETY" if any(abs(q1[a]-q0[a])>0 for a in A) else "HOLD"
    fills={a:q1[a]-q0[a] for a in A}
    traded={a:abs(fills[a])*price[a] for a in A}
    fee=c*math.fsum(traded.values());equity=mark_equity-fee
    if equity<=0 or not math.isfinite(equity):raise ValueError("PHYSICAL_FEE_RUIN")
    after=weights(q1,price,equity);ra=risk(after)
    if intent is not None:
        if not math.isclose(fee/mark_equity,fee_fraction,abs_tol=1e-12,rel_tol=1e-10):raise ValueError("SELF_FINANCING_ROOT")
        if any(not math.isclose(after[a],target[a],abs_tol=1e-11,rel_tol=1e-10) for a in A):raise ValueError("TARGET_RECONCILIATION")
    else:
        if any(abs(q1[a])>abs(q0[a])+1e-12 or q1[a]*q0[a]<0 for a in A):raise ValueError("OFFCLOCK_UNIT_INCREASE")
    peak=max(state["peak"],mark_equity,equity)
    drawdown=max(1-mark_equity/max(state["peak"],mark_equity),1-equity/peak)
    queue=reduction_queue(after)
    flags=[]
    if rb["hard_breach"]:flags.append("PREMARK_HARD_CAP")
    if ra["hard_breach"]:flags.append("POSTFILL_HARD_CAP")
    if drawdown>.35:flags.append("OBSERVED_DRAWDOWN")
    nextstate={"index":i,"equity":equity,"peak":peak,"prices":price,"units":q1,"pending":queue,"pending_decided_index":i}
    receipt={"scope":SCOPED,"index":i,"scale":scale,"kind":kind,"prior_equity":state["equity"],"prior_units":q0,
        "open":price,"price_pnl":pnl,"funding_cash":fterms,"market_pnl":gross,"funding_total":funding,
        "pre_equity":mark_equity,"pre_weights":before,"pre_risk":rb,"fill_units":fills,"fill_notional":traded,
        "fee":fee,"post_equity":equity,"post_units":q1,"post_weights":after,"post_risk":ra,"peak":peak,
        "observed_drawdown":drawdown,"prior_pending":pending,"next_pending":queue,"risk_failures":flags,
        "eligible_for_candidate":False}
    return nextstate,receipt
def replay(initial,events,scale):
    state=initial;rows=[]
    for event in events:
        state,row=step(state,event,scale);rows.append(row)
        # Retain the actual risk event receipt; never erase it with a subsequent trim.
        if row["risk_failures"]:return {"status":"REJECTED_SYNTHETIC_RISK","rows":rows,"ending_state":state}
    return {"status":"SYNTHETIC_LEDGER_COMPLETE","rows":rows,"ending_state":state}
def digest(result):
    return hashlib.sha256(json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def completed_hour_envelope(state,mark_bar):
    """Independent synthetic risk observation AFTER bar completion.

    Enumerates 3^4 corners. Do not claim synchronized highs/lows or use this
    receipt to make an order at the earlier open. No real marks are accepted.
    """
    if mark_bar.get("scope")!=SCOPED or mark_bar.get("index")!=state["index"] or mark_bar.get("completed") is not True:raise ValueError("MARK_ENVELOPE_NOT_COMPLETED")
    low=positive(mark_bar["low"]);high=positive(mark_bar["high"]);opening=positive(state["prices"])
    if any(not low[a]<=opening[a]<=high[a] for a in A):raise ValueError("MARK_ENVELOPE_INVERTED")
    units=vector(state["units"]);minimum=state["equity"];maximum_gross=maximum_asset=0.;breach_count=ruin_count=0
    for corner in itertools.product(*[(low[a],opening[a],high[a]) for a in A]):
        p=dict(zip(A,corner));e=state["equity"]+math.fsum(units[a]*(p[a]-opening[a]) for a in A);minimum=min(minimum,e)
        if e<=0:ruin_count+=1;continue
        x=risk(weights(units,p,e));maximum_gross=max(maximum_gross,x["gross"]);maximum_asset=max(maximum_asset,x["max_asset"]);breach_count+=int(x["hard_breach"])
    dd=1-minimum/max(state["peak"],state["equity"])
    return {"scope":SCOPED,"index":state["index"],"corners":81,"min_equity":minimum,"max_gross":maximum_gross,
        "max_asset":maximum_asset,"ruin_corners":ruin_count,"cap_breach_corners":breach_count,
        "drawdown_from_observed_peak":dd,"fails_conservative_screen":ruin_count>0 or breach_count>0 or dd>.35,
        "same_open_order_allowed":False,"eligible_for_candidate":False}
