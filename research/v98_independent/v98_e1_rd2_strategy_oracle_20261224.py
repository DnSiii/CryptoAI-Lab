"""Independent RD2 strategic oracle; no RD2 runner or model imports.

Recreates the frozen preregistered four alpha sleeves, causal router, allocator
and signed risk envelope from independently indexed prior observations. All
checks are on already authenticated training history, no future source reads.
"""
import math

A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")

def expected(bars,rates,i,equity,peak):
    # Independent indexing: use exact prior 168 integer hours and log-price
    # differences rather than the primary runner's ratios of adjacent closes.
    if i<168:raise ValueError("ORACLE_WARMUP")
    logs={a:{t:math.log(bars[a][t][3]) for t in range(i-168,i)} for a in A}
    d={a:{t:logs[a][t]-logs[a][t-1] for t in range(i-167,i)} for a in A}
    carry={};growth={};opportunity={};relative={a:0. for a in A};stress={a:0. for a in A};events={}
    v48={};r48={}
    for a in A:
        values=d[a]
        length=math.fsum(abs(values[t]) for t in range(i-144,i))
        signed=logs[a][i-1]-logs[a][i-145]
        e=signed/length if length!=0 else 0.
        growth[a]=e if abs(e)>.25 else 0.
        past=[t for t in range(i-168,i) if t in rates[a]][-6:]
        events[a]=past
        rate=[rates[a][t] for t in past]
        v48[a]=math.sqrt(math.fsum(values[t]**2 for t in range(i-48,i))/48)
        r48[a]=logs[a][i-1]-logs[a][i-49]
        opportunity[a]=0.
        if len(rate)==6:
            carry[a]=-math.fsum(rate)
            uniform=(min(rate)>0 or max(rate)<0)
            quiet=abs(logs[a][i-1]-logs[a][i-25])<=2*math.sqrt(24)*max(.0001,v48[a])
            average=math.fsum(map(abs,rate))/6
            if uniform and quiet and average>=.0001:opportunity[a]=carry[a]
    if len(carry)==4:
        rank=sorted(A,key=lambda a:(carry[a],a))
        low,high=rank[0],rank[-1]
        if carry[high]-carry[low]>.0006:
            relative[high]=1.;relative[low]=-1.
    volatility24=math.sqrt(math.fsum(d[a][t]**2 for t in range(i-24,i) for a in A)/96)
    volatility96=math.sqrt(math.fsum(d[a][t]**2 for t in range(i-120,i-24) for a in A)/384)
    if len([a for a in A if r48[a]<0])>=3 and volatility24>1.5*volatility96:
        for a in A:
            if r48[a]<0:stress[a]=r48[a]/v48[a]
    trend=math.fsum(math.expm1(logs[a][i-1]-logs[a][i-168]) for a in A)/4
    rg="BULL" if trend>.02 else ("BEAR" if trend<-.02 else "SIDEWAYS")
    scores={"growth":growth,"opportunity":opportunity,"relative":relative,"stress":stress}
    budget={"growth":.30,"opportunity":.30,"relative":.30,"stress":.10}
    coeff=dict(zip(("growth","opportunity","relative","stress"),
                  {"BULL":(1.,.8,.7,0.),"BEAR":(.7,.8,1.,1.),"SIDEWAYS":(.6,1.,1.,.5)}[rg]))
    pieces={a:[] for a in A}
    for name,weights in scores.items():
        gross=math.fsum(abs(weights[a]) for a in A)
        if gross:
            for a in A:pieces[a].append(weights[a]/gross*budget[name]*coeff[name])
    dd=1-equity/peak
    risk=0. if dd>=.30 else (.5 if dd>=.20 else 1.)
    capped={a:max(-.30,min(.30,risk*math.fsum(pieces[a]))) for a in A}
    gross=math.fsum(abs(capped[a]) for a in A)
    if gross>.85:
        capped={a:capped[a]*.85/gross for a in A}
    return {"target":capped,"scores":scores,"event_hours":events,"regime":rg,"rms24":volatility24,"rms96":volatility96}

def check_strategy(bars,rates,i,equity,peak,decision,actual_weights):
    if not isinstance(decision,dict):raise ValueError("ORACLE_MISSING_STRATEGY")
    oracle=expected(bars,rates,i,equity,peak)
    def same(x,y,label):
        if not isinstance(x,(int,float)) or not math.isfinite(x) or not math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10):
            raise ValueError("RD2_ORACLE_"+label+"_"+str(i))
    if decision.get("event_hours")!=oracle["event_hours"] or decision.get("regime")!=oracle["regime"]:
        raise ValueError("RD2_ORACLE_EVENT_OR_REGIME_CLOCK_"+str(i))
    if set(decision["scores"])!=set(oracle["scores"]) or set(actual_weights)!=set(A) or set(decision["target"])!=set(A):
        raise ValueError("RD2_ORACLE_SCHEMA")
    for k in ("rms24","rms96"):same(decision[k],oracle[k],k)
    for a in A:
        for name in oracle["scores"]:same(decision["scores"][name][a],oracle["scores"][name][a],name+"_"+a)
        same(decision["target"][a],oracle["target"][a],"TARGET_"+a)
        same(actual_weights[a],oracle["target"][a],"FILL_"+a)
    return True
