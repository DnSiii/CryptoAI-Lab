"""Independent Decimal end-to-end synthetic physical interval oracle.

No primary replay, source reader, trade or signal imports.
"""
from decimal import Decimal,localcontext
import itertools,math
def recursive_check(expected,actual,where="root"):
    if isinstance(expected,dict):
        if not isinstance(actual,dict) or set(expected)!=set(actual):raise ValueError("ORACLE_KEYS_"+where)
        for k in expected:recursive_check(expected[k],actual[k],where+"/"+k)
    elif isinstance(expected,list):
        if not isinstance(actual,list) or len(expected)!=len(actual):raise ValueError("ORACLE_LENGTH_"+where)
        for j,(a,b) in enumerate(zip(expected,actual)):recursive_check(a,b,where+"/"+str(j))
    elif expected is None or isinstance(expected,(bool,str,int)):
        if type(expected)!=type(actual) or expected!=actual:raise ValueError("ORACLE_LABEL_"+where)
    elif type(actual) not in (int,float) or not math.isclose(float(expected),float(actual),rel_tol=1e-9,abs_tol=1e-9):raise ValueError("ORACLE_NUMBER_"+where)
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCOPE="SYNTHETIC_ONLY_NOT_EXCHANGE_EXECUTION"
def D(x):return Decimal(str(x))
def vec(x):return {a:D(x[a]) for a in A}
def cv(x):return {a:float(v) for a,v in x.items()}
def risk(q,m,e):
    w=[abs(q[a]*m[a]/e) for a in A];g=sum(w);a=max(w)
    return {"gross":float(g),"max_asset":float(a),"hard_breach":g>D("1.0000000001") or a>D(".4000000001")}
def queue(q,m,e):
    w={a:abs(q[a]*m[a]/e) for a in A};clip={a:min(w[a],D(".30")) for a in A}
    g=sum(clip.values());f=min(D(1),D(".85")/g) if g else D(1)
    p={a:Decimal(0) if w[a]<D("1e-15") else min(D(1),max(D(0),(w[a]-clip[a]*f)/w[a])) for a in A}
    return {a:Decimal(0) if v<D("1e-12") else v for a,v in p.items()}
def fill_solution(E,q,m,x,c,t):
    roots=[]
    for signs in itertools.product((-1,1),repeat=4):
        k={a:m[a]-x[a]-D(s)*c*x[a] for a,s in zip(A,signs)}
        denominator=1-sum(k[a]*t[a]/m[a] for a in A)
        if not denominator:continue
        e=(E-sum(k[a]*q[a] for a in A))/denominator
        if e<=0:continue
        delta={a:t[a]*e/m[a]-q[a] for a in A}
        if all(D(s)*delta[a]>=-D("1e-45") for a,s in zip(A,signs)) and not any(abs(v-e)<D("1e-45") for v in roots):
            roots.append(e)
    if len(roots)!=1:raise ValueError("ORACLE_UNIQUE_REGION")
    return {a:t[a]*roots[0]/m[a] for a in A}
def envelope(q,m,eq,peak,bar):
    lowers=vec(bar["low"]);uppers=vec(bar["high"]);levels={a:(lowers[a],m[a],uppers[a]) for a in A}
    minimum=maximum=eq;gross=asset=D(0);ruin=cap=0
    for row in range(81):
        corner={a:levels[a][(row//3**j)%3] for j,a in enumerate(A)}
        e=eq+sum(q[a]*corner[a] for a in A)-sum(q[a]*m[a] for a in A)
        minimum=min(minimum,e);maximum=max(maximum,e)
        if e<=0:ruin+=1;continue
        z=[abs(q[a]*corner[a]/e) for a in A];g=sum(z);mx=max(z)
        gross=max(gross,g);asset=max(asset,mx);cap+=int(g>D("1.0000000001") or mx>D(".4000000001"))
    upper=max(peak,maximum);dd=1-minimum/upper
    return {"corners":81,"min_equity":float(minimum),"max_equity":float(maximum),"max_gross":float(gross),"max_asset":float(asset),
        "ruin_corners":ruin,"cap_breach_corners":cap,"conservative_high_water_upper":float(upper),
        "conservative_drawdown_upper":float(dd),"fails_screen":ruin>0 or cap>0 or dd>D(".35"),"same_open_trade_allowed":False},upper
def expected(initial,events,scale,mode,closing=None):
    with localcontext() as ctx:
        ctx.prec=60
        eq=D(initial["equity"]);peak=D(initial["peak"]);bound_peak=D(initial["conservative_peak"]);q=vec(initial["units"])
        m0=vec(initial["mark"]);pending=vec(initial["pending"]);idx=initial["index"];rows=[];c=D(".0007")*D(scale);failed=False
        for ev in events:
            i=ev["index"];m=vec(ev["mark_open"]);x=vec(ev["fill_open"])
            if i!=idx+1 or ev["scope"]!=SCOPE:raise ValueError("ORACLE_SCOPE")
            var={a:q[a]*m[a]-q[a]*m0[a] for a in A};fund={}
            if set(ev["expected_settlement_assets"])!=set(ev["funding_intervals"]):raise ValueError("ORACLE_FUNDING_COVERAGE")
            for a in A:
                if a not in ev["funding_intervals"]:
                    fund[a]={"event":False,"lower_cash":0.,"upper_cash":0.,"selected_cash":0.};continue
                f=ev["funding_intervals"][a];r=D(f["rate"]);lo=D(f["lower_mark"]);hi=D(f["upper_mark"])
                a0=-r*lo*q[a];a1=-r*hi*q[a];lower=min(a0,a1);upper=max(a0,a1)
                chosen=lower if mode=="LOWER" else upper if mode=="UPPER" else -q[a]*r*D(f["synthetic_exact_mark"])
                fund[a]={"event":True,"lower_cash":float(lower),"upper_cash":float(upper),"selected_cash":float(chosen)}
            # Preserve Decimal arithmetic for state, not float receipt round-trips.
            terms=[]
            for a,f in ev["funding_intervals"].items():
                v=[-q[a]*D(f["rate"])*D(f[k]) for k in ("lower_mark","upper_mark")]
                terms.append(min(v) if mode=="LOWER" else max(v) if mode=="UPPER" else -q[a]*D(f["rate"])*D(f["synthetic_exact_mark"]))
            carry=sum(terms);pre=eq+sum(var.values())+carry
            rb=risk(q,m,pre)
            if ev.get("intent") is not None:
                if ev["intent"]["decided_index"]!=i-1:raise ValueError("ORACLE_INTENT")
                q1=fill_solution(pre,q,m,x,c,vec(ev["intent"]["target"]));kind="STRATEGIC"
            else:q1={a:q[a]-q[a]*pending[a] for a in A};kind="QUEUED_REDUCTION"
            delta={a:q1[a]-q[a] for a in A};notional={a:abs(delta[a])*x[a] for a in A}
            immediate=sum(delta[a]*(m[a]-x[a]) for a in A);fee=c*sum(notional.values());ending=pre+immediate-fee
            ra=risk(q1,m,ending);errors=[]
            if rb["hard_breach"]:errors.append("PREMARK_HARD_CAP")
            if ra["hard_breach"]:errors.append("POSTMARK_HARD_CAP")
            trade={"scope":SCOPE,"kind":kind,"pre_equity":float(pre),"post_equity":float(ending),"prior_units":cv(q),"post_units":cv(q1),
                "marked_prices":cv(m),"execution_prices":cv(x),"fills":cv(delta),"fill_notional":cv(notional),"fee":float(fee),
                "mark_to_fill_pnl":float(immediate),"pre_risk":rb,"post_risk":ra,"failures":errors.copy(),"eligible_for_candidate":False}
            denied=[a for a in A if D(ev["completed_quote_volume"][a])==0 and abs(delta[a])>D("1e-12")]
            volume={"scope":SCOPE,"zero_volume_fill_assets":denied,"fails_fill_evidence":bool(denied),
                    "same_open_signal_allowed":False,"positive_volume_proves_fill":False,"eligible_for_candidate":False}
            nextpeak=max(peak,pre,ending);dd=max(1-pre/max(peak,pre),1-ending/nextpeak)
            env,nextbound=envelope(q1,m,ending,max(bound_peak,pre,ending),ev["completed_mark_bar"])
            if denied:errors.append("ZERO_VOLUME_FILL")
            if dd>D(".35"):errors.append("OBSERVED_DRAWDOWN")
            if env["fails_screen"]:errors.append("CONSERVATIVE_MARK_RISK")
            nextqueue=queue(q1,m,ending)
            rows.append({"scope":SCOPE,"index":i,"scale":scale,"mode":mode,"prior_equity":float(eq),"prior_pending":cv(pending),
                         "variation_cash":cv(var),"variation_total":float(sum(var.values())),"funding":fund,"funding_total":float(carry),
                         "trade":trade,"observed_drawdown":float(dd),"completed_volume":volume,"completed_mark_envelope":env,
                         "next_pending":cv(nextqueue),"risk_failures":errors,"eligible_for_candidate":False})
            idx,eq,peak,bound_peak,q,m0,pending=i,ending,nextpeak,nextbound,q1,m,nextqueue
            if errors:failed=True;break
        ending_state={"index":idx,"mark":cv(m0),"equity":float(eq),"peak":float(peak),"conservative_peak":float(bound_peak),
                      "units":cv(q),"pending":cv(pending),"pending_index":idx}
        close=None
        if not failed and closing is not None:
            m=vec(closing["mark_close"]);e=eq+sum(q[a]*m[a] for a in A)-sum(q[a]*m0[a] for a in A)
            exposure=risk(q,m,e);dd=1-e/max(peak,e);bdd=1-e/max(bound_peak,e)
            close={"scope":SCOPE,"index":idx,"marked_equity":float(e),"marked_risk":exposure,"observed_dd":float(dd),
                   "conservative_dd_upper":float(bdd),"risk_failure":exposure["hard_breach"] or dd>D(".35") or bdd>D(".35"),
                   "fills":None,"fee":0.,"funding":None,"eligible_for_candidate":False}
        status="REJECTED_SYNTHETIC_RISK" if failed else "REJECTED_SYNTHETIC_TERMINAL" if close and close["risk_failure"] else "SYNTHETIC_COMPLETE"
        return {"status":status,"mode":mode,"rows":rows,"ending_state":ending_state,"terminal":close}

def check(initial,events,scale,mode,closing,actual):
    baseline=expected(initial,events,scale,mode,closing);recursive_check(baseline,actual)
    return {"oracle":"INDEPENDENT_DECIMAL_16_SIGN_REGION_81_CORNERS","rows":len(baseline["rows"]),"terminal_mark_checked":baseline["terminal"] is not None}
