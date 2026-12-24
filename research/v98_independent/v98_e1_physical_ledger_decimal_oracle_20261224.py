"""Independent Decimal dollar-notional oracle; no primary ledger imports."""
from decimal import Decimal,localcontext
import math
A=["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT"]
SCOPE="SYNTHETIC_ONLY_NOT_EXCHANGE_EXECUTION"
def D(x):return Decimal(str(x))
def num(x):return float(x)
def vec(x):return {a:D(x[a]) for a in A}
def rv(q,p,e):return {a:q[a]*p[a]/e for a in A}
def risk(w):
    g=sum(map(abs,w.values()));asset=max(map(abs,w.values()))
    return {"gross":num(g),"max_asset":num(asset),"hard_breach":g>D("1.0000000001") or asset>D(".4000000001")}
def recursive_check(expected,actual,where="root"):
    if isinstance(expected,dict):
        if not isinstance(actual,dict) or set(expected)!=set(actual):raise ValueError("ORACLE_KEYS_"+where)
        for k in expected:recursive_check(expected[k],actual[k],where+"/"+k)
    elif isinstance(expected,list):
        if not isinstance(actual,list) or len(expected)!=len(actual):raise ValueError("ORACLE_LENGTH_"+where)
        for i,(x,y) in enumerate(zip(expected,actual)):recursive_check(x,y,where+f"/{i}")
    elif isinstance(expected,(bool,str,int)):
        if type(expected)!=type(actual) or expected!=actual:raise ValueError("ORACLE_LABEL_"+where)
    elif type(actual) not in (int,float) or not math.isclose(float(expected),float(actual),rel_tol=1e-9,abs_tol=1e-9):
        raise ValueError("ORACLE_NUMBER_"+where)
def decimal_replay(initial,events,scale):
    with localcontext() as ctx:
        ctx.prec=60
        eq=D(initial["equity"]);peak=D(initial["peak"]);p0=vec(initial["prices"]);q=vec(initial["units"]);queued=vec(initial["pending"]);idx=initial["index"];rows=[]
        for ev in events:
            if ev["scope"]!=SCOPE or ev["index"]!=idx+1:raise ValueError("ORACLE_SCOPE")
            i=ev["index"];p=vec(ev["open"])
            pnl={a:q[a]*p[a]-q[a]*p0[a] for a in A}
            carry={a:Decimal(0) for a in A}
            for a,e in ev["funding"].items():carry[a]=-(q[a]*D(e["rate"]))*D(e["mark"])
            pre=eq+sum(pnl.values())+sum(carry.values());w0=rv(q,p,pre);rb=risk(w0)
            rate=D(".0007")*D(scale)
            if ev.get("intent") is not None:
                if ev["intent"]["decided_index"]!=i-1:raise ValueError("ORACLE_INTENT_CLOCK")
                target=vec(ev["intent"]["target"]);fee=Decimal(0)
                # Dollar-unit fixed point, not primary normalized bisection.
                for _ in range(50):
                    f=rate*sum(abs(target[a]*(pre-fee)-q[a]*p[a]) for a in A)
                    if abs(f-fee)<D("1e-45"):fee=f;break
                    fee=f
                q1={a:target[a]*(pre-fee)/p[a] for a in A};kind="STRATEGIC"
            else:
                q1={a:q[a]-q[a]*queued[a] for a in A}
                kind="SAFETY" if any(q1[a]!=q[a] for a in A) else "HOLD"
            fills={a:q1[a]-q[a] for a in A};trade={a:abs(fills[a])*p[a] for a in A}
            fee=rate*sum(trade.values());ending=pre-fee;w1=rv(q1,p,ending);ra=risk(w1)
            nextpeak=max(peak,pre,ending);dd=max(1-pre/max(peak,pre),1-ending/nextpeak)
            absclip={a:min(abs(w1[a]),D(".30")) for a in A};g=sum(absclip.values())
            ratio=min(D(1),D(".85")/g) if g else D(1)
            nextqueue={a:Decimal(0) if abs(w1[a])<D("1e-15") else max(D(0),min(D(1),1-absclip[a]*ratio/abs(w1[a]))) for a in A}
            nextqueue={a:Decimal(0) if v<D("1e-12") else v for a,v in nextqueue.items()}
            flags=[]
            if rb["hard_breach"]:flags.append("PREMARK_HARD_CAP")
            if ra["hard_breach"]:flags.append("POSTFILL_HARD_CAP")
            if dd>D(".35"):flags.append("OBSERVED_DRAWDOWN")
            def cv(v):return {a:num(v[a]) for a in A}
            row={"scope":SCOPE,"index":i,"scale":scale,"kind":kind,"prior_equity":num(eq),"prior_units":cv(q),"open":cv(p),
                 "price_pnl":cv(pnl),"funding_cash":cv(carry),"market_pnl":num(sum(pnl.values())),"funding_total":num(sum(carry.values())),
                 "pre_equity":num(pre),"pre_weights":cv(w0),"pre_risk":rb,"fill_units":cv(fills),"fill_notional":cv(trade),"fee":num(fee),
                 "post_equity":num(ending),"post_units":cv(q1),"post_weights":cv(w1),"post_risk":ra,"peak":num(nextpeak),"observed_drawdown":num(dd),
                 "prior_pending":cv(queued),"next_pending":cv(nextqueue),"risk_failures":flags,"eligible_for_candidate":False}
            rows.append(row);eq,peak,p0,q,queued,idx=ending,nextpeak,p,q1,nextqueue,i
            if flags:break
        end={"index":idx,"equity":num(eq),"peak":num(peak),"prices":cv(p0),"units":cv(q),"pending":cv(queued),"pending_decided_index":idx}
        return {"status":"REJECTED_SYNTHETIC_RISK" if rows and rows[-1]["risk_failures"] else "SYNTHETIC_LEDGER_COMPLETE","rows":rows,"ending_state":end}
def check(initial,events,scale,actual):
    expected=decimal_replay(initial,events,scale);recursive_check(expected,actual)
    return {"oracle":"INDEPENDENT_DECIMAL_DOLLAR_UNIT_FIXED_POINT","rows":len(expected["rows"])}
def envelope_oracle(state,bar):
    with localcontext() as ctx:
        ctx.prec=60
        low=vec(bar["low"]);high=vec(bar["high"]);opening=vec(state["prices"]);q=vec(state["units"]);eq=D(state["equity"])
        vals={a:(low[a],opening[a],high[a]) for a in A};minimum=eq;gmax=amax=D(0);breach=ruin=0
        for j in range(81):
            p={a:vals[a][(j//(3**k))%3] for k,a in enumerate(A)}
            e=eq+sum(q[a]*p[a] for a in A)-sum(q[a]*opening[a] for a in A)
            minimum=min(e,minimum)
            if e<=0:ruin+=1;continue
            vals_w=[abs(q[a]*p[a]/e) for a in A]
            g=sum(vals_w);m=max(vals_w);gmax=max(gmax,g);amax=max(amax,m)
            breach+=int(g>D("1.0000000001") or m>D(".4000000001"))
        dd=1-minimum/max(D(state["peak"]),eq)
        return {"scope":SCOPE,"index":state["index"],"corners":81,"min_equity":num(minimum),"max_gross":num(gmax),
            "max_asset":num(amax),"ruin_corners":ruin,"cap_breach_corners":breach,"drawdown_from_observed_peak":num(dd),
            "fails_conservative_screen":ruin>0 or breach>0 or dd>D(".35"),
            "same_open_order_allowed":False,"eligible_for_candidate":False}
