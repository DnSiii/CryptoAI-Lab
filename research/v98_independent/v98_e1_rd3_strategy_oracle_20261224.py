"""Independent RD3 oracle from integer-indexed closes; no model import."""
import math
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
def independent_budget(balance,peak):
    if not 0<balance<=peak:raise ValueError("ORACLE_INVALID_EQUITY")
    return min(.85, max(0.,2.5*(1-.65*peak/balance)))
def expected(bars,i,balance,peak):
    if i<168:raise ValueError("ORACLE_WARMUP")
    observations=[]
    for t in range(i-167,i):
        r={a:(bars[a][t][3]-bars[a][t-1][3])/bars[a][t-1][3] for a in A}
        observations.append((math.fsum(r.values())/4,r))
    positive=[p for p in observations if p[0]>0]
    negative=[p for p in observations if p[0]<0]
    opportunity={a:0. for a in A};pair=dict(opportunity);stress=dict(opportunity)
    if min(len(positive),len(negative))>=24:
        beta={}
        for a in A:
            excess=[];betas=[]
            for group in (positive,negative):
                n=len(group);excess.append(math.fsum(r[a]-m for m,r in group)/n)
                mx=math.fsum(m for m,r in group)/n;my=math.fsum(r[a] for m,r in group)/n
                variance=math.fsum((m-mx)*(m-mx) for m,r in group)/n
                if variance>1e-12:betas.append(math.fsum((m-mx)*(r[a]-my) for m,r in group)/n/variance)
            if excess[0]>0 and excess[1]>0:opportunity[a]=math.fsum(excess)
            if len(betas)==2:beta[a]=betas[0]-betas[1]
        if len(beta)==4:
            ranked=sorted((v,a) for a,v in beta.items())
            if ranked[-1][0]-ranked[0][0]>.25:pair[ranked[-1][1]]=1.;pair[ranked[0][1]]=-1.
    path=[1.]
    for m,_ in observations:path.append(path[-1]*(1+m))
    excursions=[1-value/max(path[:j+1]) for j,value in enumerate(path)]
    current=excursions[-1];maximum=max(excursions)
    recent=math.prod(1+m for m,_ in observations[-24:])-1.
    state="NORMAL";split=(.8,.1,.05,.05)
    if current>=.08 and recent<0:
        state="STRESS";split=(.65,.05,.10,.20);stress={a:-.25 for a in A}
    elif maximum>=.08 and current<=.04 and recent>0:
        state="RECOVERY";split=(.75,.10,.05,.10);stress={a:.25 for a in A}
    sleeves={"growth":{a:.25 for a in A},"opportunity":opportunity,"relative":pair,"stress":stress}
    norms=[math.fsum(abs(v) for v in sleeve.values()) for sleeve in sleeves.values()]
    g=independent_budget(balance,peak)
    target={}
    for a in A:
        contribution=math.fsum(sleeve[a]*b/n for b,sleeve,n in zip(split,sleeves.values(),norms) if n)
        target[a]=math.copysign(min(abs(g*contribution),.30),contribution)
    actual=math.fsum(abs(v) for v in target.values())
    if actual>g:target={a:v*g/actual for a,v in target.items()}
    m=math.fsum((bars[a][i-1][3]-bars[a][i-168][3])/bars[a][i-168][3] for a in A)/4
    regime="BULL" if m>.02 else ("BEAR" if m<-.02 else "SIDEWAYS")
    return {"target":target,"scores":sleeves,"up_count":len(positive),"down_count":len(negative),
            "state":state,"gross_budget":g,"market_drawdown":current,"market_max_drawdown":maximum,
            "recent_market_return":recent,"regime":regime}
def check_strategy(bars,rates,i,balance,peak,actual,weights):
    def walk(a,b):
        if isinstance(a,dict):
            if not isinstance(b,dict) or a.keys()!=b.keys():raise ValueError("RD3_ORACLE_KEYS")
            for k in a:walk(a[k],b[k])
        elif isinstance(a,str) or isinstance(a,int):
            if a!=b:raise ValueError("RD3_ORACLE_CLASSIFICATION")
        elif not isinstance(b,(int,float)) or not math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10):raise ValueError("RD3_ORACLE_NUMERIC")
    e=expected(bars,i,balance,peak);walk(e,actual);walk(e["target"],weights)
