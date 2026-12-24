"""Integrated V98 engineering replay; SYNTHETIC ONLY, no historical execution path."""
import hashlib,itertools,json,math
from .v98_e1_physical_ledger_synthetic_20261224 import A,SCOPED,COSTS,vector,positive,weights,risk,reduction_queue
from .v98_e1_distinct_mark_fill_synthetic_20261224 import execute,completed_volume_attestation

MODES=("LOWER","UPPER","EXACT_SYNTHETIC_FIXTURE")

def value(x):
    if type(x) not in (int,float) or not math.isfinite(x):raise ValueError("NONFINITE")
    return float(x)

def init(mark,equity=10000.):
    e=value(equity)
    if e<=0:raise ValueError("INITIAL_EQUITY")
    return {"index":-1,"mark":positive(mark),"equity":e,"peak":e,"conservative_peak":e,"units":{a:0. for a in A},
            "pending":{a:0. for a in A},"pending_index":-1}

def local_funding_interval(q,rate,lo,hi):
    q,rate,lo,hi=map(value,(q,rate,lo,hi))
    if not (0<lo<=hi and abs(rate)<=1):raise ValueError("FUNDING_INTERVAL_DOMAIN")
    a,b=-q*rate*lo,-q*rate*hi
    if not (math.isfinite(a) and math.isfinite(b)):raise ValueError("FUNDING_INTERVAL_OVERFLOW")
    return min(a,b),max(a,b)

def settle(event,prior_units,mode):
    expected=event.get("expected_settlement_assets");source=event.get("funding_intervals")
    if not isinstance(expected,list) or len(set(expected))!=len(expected) or not set(expected)<=set(A) or not isinstance(source,dict) or set(source)!=set(expected):raise ValueError("FUNDING_COVERAGE")
    result={}
    for a in A:
        if a not in source:
            result[a]={"event":False,"lower_cash":0.,"upper_cash":0.,"selected_cash":0.};continue
        x=source[a];keys={"scope","index","rate","lower_mark","upper_mark","left_censored"}
        if set(x) not in (keys,keys|{"synthetic_exact_mark"}) or x["scope"]!=SCOPED or x["index"]!=event["index"] or type(x["left_censored"]) is not bool:raise ValueError("FUNDING_ORIGIN_OR_CLOCK")
        q=prior_units[a];r,lo,hi=map(value,(x["rate"],x["lower_mark"],x["upper_mark"]))
        if x["left_censored"] and q!=0:raise ValueError("CENSORED_EVENT_NONZERO_UNITS")
        lower,upper=local_funding_interval(q,r,lo,hi)
        if "synthetic_exact_mark" in x:
            exact=value(x["synthetic_exact_mark"])
            if not lo<=exact<=hi:raise ValueError("EXACT_FIXTURE_OUTSIDE_INTERVAL")
        elif mode=="EXACT_SYNTHETIC_FIXTURE":raise ValueError("EXACT_FIXTURE_REQUIRED")
        if mode=="EXACT_SYNTHETIC_FIXTURE":chosen=-q*r*exact
        else:chosen=lower if mode=="LOWER" else upper
        result[a]={"event":True,"lower_cash":lower,"upper_cash":upper,"selected_cash":chosen}
    return result

def envelope(units,mark,equity,prior_conservative_peak,bar):
    if bar.get("scope")!=SCOPED or bar.get("completed") is not True:raise ValueError("ENVELOPE_NOT_COMPLETED")
    low=positive(bar["low"]);high=positive(bar["high"])
    if any(not low[a]<=mark[a]<=high[a] for a in A):raise ValueError("ENVELOPE_GEOMETRY")
    minimum=maximum=equity;maxgross=maxasset=0.;ruin=cap=0
    for corner in itertools.product(*[(low[a],mark[a],high[a]) for a in A]):
        p=dict(zip(A,corner));e=equity+math.fsum(units[a]*(p[a]-mark[a]) for a in A)
        minimum=min(minimum,e);maximum=max(maximum,e)
        if e<=0:ruin+=1;continue
        r=risk(weights(units,p,e));maxgross=max(maxgross,r["gross"]);maxasset=max(maxasset,r["max_asset"]);cap+=int(r["hard_breach"])
    upper_peak=max(prior_conservative_peak,maximum)
    dd=1-minimum/upper_peak
    return {"corners":81,"min_equity":minimum,"max_equity":maximum,"max_gross":maxgross,"max_asset":maxasset,
            "ruin_corners":ruin,"cap_breach_corners":cap,"conservative_high_water_upper":upper_peak,
            "conservative_drawdown_upper":dd,"fails_screen":ruin>0 or cap>0 or dd>.35,"same_open_trade_allowed":False}

def step(state,event,scale,mode):
    if event.get("scope")!=SCOPED or event.get("index")!=state["index"]+1 or scale not in COSTS or mode not in MODES:raise ValueError("INTEGRATED_SCOPE")
    i=event["index"];mark=positive(event["mark_open"]);fill=positive(event["fill_open"]);q0=vector(state["units"]);pending=vector(state["pending"])
    if state["pending_index"]!=i-1:raise ValueError("QUEUE_CLOCK")
    funding=settle(event,q0,mode)
    pnl={a:q0[a]*(mark[a]-state["mark"][a]) for a in A}
    variation=math.fsum(pnl.values());fund=math.fsum(funding[a]["selected_cash"] for a in A)
    pre=state["equity"]+variation+fund
    if not math.isfinite(pre) or pre<=0:raise ValueError("PREMARK_RUIN")
    intent=event.get("intent")
    if intent is not None:
        if set(intent)!={"decided_index","target"} or intent["decided_index"]!=i-1:raise ValueError("INTENT_NOT_PRIOR")
        trade=execute(scope=SCOPED,pre_equity=pre,prior_units=q0,mark=mark,execution=fill,cost=.0007*scale,desired_weights=intent["target"])
    else:
        trade=execute(scope=SCOPED,pre_equity=pre,prior_units=q0,mark=mark,execution=fill,cost=.0007*scale,queued_reductions=pending)
    if event.get("completed_index")!=i:raise ValueError("COMPLETION_CLOCK")
    volume=completed_volume_attestation(trade,event["completed_quote_volume"],event.get("completed"))
    q1=trade["post_units"];eq=trade["post_equity"]
    peak=max(state["peak"],pre,eq)
    observed_dd=max(1-pre/max(state["peak"],pre),1-eq/peak)
    intrabar=event["completed_mark_bar"]
    if intrabar.get("index")!=i:raise ValueError("ENVELOPE_CLOCK")
    risk_bound=envelope(q1,mark,eq,max(state["conservative_peak"],pre,eq),intrabar)
    failures=list(trade["failures"])
    if volume["fails_fill_evidence"]:failures.append("ZERO_VOLUME_FILL")
    if observed_dd>.35:failures.append("OBSERVED_DRAWDOWN")
    if risk_bound["fails_screen"]:failures.append("CONSERVATIVE_MARK_RISK")
    queue=reduction_queue(weights(q1,mark,eq))
    nextstate={"index":i,"mark":mark,"equity":eq,"peak":peak,"conservative_peak":risk_bound["conservative_high_water_upper"],"units":q1,"pending":queue,"pending_index":i}
    receipt={"scope":SCOPED,"index":i,"scale":scale,"mode":mode,"prior_equity":state["equity"],"prior_pending":pending,
        "variation_cash":pnl,"variation_total":variation,"funding":funding,"funding_total":fund,"trade":trade,
        "observed_drawdown":observed_dd,"completed_volume":volume,"completed_mark_envelope":risk_bound,"next_pending":queue,
        "risk_failures":failures,"eligible_for_candidate":False}
    return nextstate,receipt

def terminal(state,closing):
    if closing.get("scope")!=SCOPED or closing.get("index")!=state["index"] or closing.get("completed") is not True or set(closing)!={"scope","index","completed","mark_close"}:raise ValueError("TERMINAL_SCOPE")
    mark=positive(closing["mark_close"])
    eq=state["equity"]+math.fsum(state["units"][a]*(mark[a]-state["mark"][a]) for a in A)
    exposure=risk(weights(state["units"],mark,eq));peak=max(state["peak"],eq)
    dd=1-eq/peak
    upper=max(state["conservative_peak"],eq)
    upper_dd=1-eq/upper
    return {"scope":SCOPED,"index":state["index"],"marked_equity":eq,"marked_risk":exposure,"observed_dd":dd,
        "conservative_dd_upper":upper_dd,"risk_failure":exposure["hard_breach"] or dd>.35 or upper_dd>.35,
        "fills":None,"fee":0.,"funding":None,"eligible_for_candidate":False}

def replay(initial,events,scale,mode,closing=None):
    state=initial;rows=[]
    for event in events:
        state,row=step(state,event,scale,mode);rows.append(row)
        if row["risk_failures"]:return {"status":"REJECTED_SYNTHETIC_RISK","mode":mode,"rows":rows,"ending_state":state,"terminal":None}
    close=terminal(state,closing) if closing is not None else None
    if close is not None:
        lastbar=events[-1]["completed_mark_bar"]
        if any(not lastbar["low"][a]<=closing["mark_close"][a]<=lastbar["high"][a] for a in A):raise ValueError("TERMINAL_OUTSIDE_COMPLETED_ENVELOPE")
    return {"status":"REJECTED_SYNTHETIC_TERMINAL" if close and close["risk_failure"] else "SYNTHETIC_COMPLETE",
        "mode":mode,"rows":rows,"ending_state":state,"terminal":close}

def digest(result):
    return hashlib.sha256(json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
