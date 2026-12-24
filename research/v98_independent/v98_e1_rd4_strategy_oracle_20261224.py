"""RD4 independent deletion oracle, separate block indexes and arithmetic."""
import math,statistics
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
def interval(x):
    total=math.fsum(x);means=[(total-v)/(len(x)-1) for v in x]
    return min(means),max(means)
def signed(x):
    l,u=interval(x)
    return l if l>0 else (u if u<0 else 0.)
def expected(bars,i):
    if i<168:raise ValueError("ORACLE_WARMUP")
    endpoints=list(range(i-1,i-146,-24))[::-1]
    obs=[]
    for t0,t1 in zip(endpoints,endpoints[1:]):
        values={a:(bars[a][t1][3]-bars[a][t0][3])/bars[a][t0][3] for a in A}
        obs.append(values)
    if len(obs)!=6:raise ValueError("ORACLE_BLOCK_COUNT")
    market=[math.fsum(v.values())*.25 for v in obs]
    growth={a:signed([v[a] for v in obs]) for a in A}
    opportunity={a:signed([v[a]-m for v,m in zip(obs,market)]) for a in A}
    opportunity={a:v if abs(v)>.0168 else 0. for a,v in opportunity.items()}
    spread=sorted((-interval([v[a]-v[b] for v in obs])[0],a,b) for a in A for b in A if a!=b)[0]
    rv={a:0. for a in A};stress=dict(rv)
    if -spread[0]>.0168:rv[spread[1]]=1.;rv[spread[2]]=-1.
    prior=signed(market[:5]);all_blocks=signed(market)
    state="UP" if all_blocks>0 else ("DOWN" if all_blocks<0 else "MIXED")
    median=sorted(abs(v) for v in market[:5])[2]
    if abs(market[-1])>2*median:
        if market[-1]<0<prior:state="STRESS";stress={a:-.25 for a in A}
        if prior<0<market[-1]:state="RECOVERY";stress={a:.25 for a in A}
    if state in ("UP","DOWN"):split=(.75,.15,.10,0.)
    elif state=="MIXED":split=(.50,.25,.25,0.)
    else:split=(.55,.10,.15,.20)
    scores={"growth":growth,"opportunity":opportunity,"relative":rv,"stress":stress}
    norms=[math.fsum(abs(v) for v in s.values()) for s in scores.values()]
    weights={a:math.fsum(s[a]*b/n for s,b,n in zip(scores.values(),split,norms) if n) for a in A}
    loss=max([0.,*[-math.fsum(weights[a]*block[a] for a in A) for block in obs]])
    g=min(.85,.03/loss) if loss>0 else .85
    w={a:math.copysign(min(abs(v*g),.30),v) for a,v in weights.items()}
    gross=math.fsum(abs(v) for v in w.values())
    if gross>g:w={a:v*g/gross for a,v in w.items()}
    r=math.fsum((bars[a][i-1][3]-bars[a][i-168][3])/bars[a][i-168][3] for a in A)/4
    regime="BULL" if r>.02 else ("BEAR" if r<-.02 else "SIDEWAYS")
    return {"target":w,"scores":scores,"state":state,"gross_budget":g,"worst_empirical_block_loss":loss,
            "market_blocks":market,"market_robust_signal":all_blocks,"regime":regime}
def check_strategy(bars,rates,i,balance,peak,actual,weights):
    def walk(a,b):
        if isinstance(a,dict):
            if not isinstance(b,dict) or a.keys()!=b.keys():raise ValueError("RD4_ORACLE_KEYS")
            for k in a:walk(a[k],b[k])
        elif isinstance(a,list):
            if not isinstance(b,list) or len(a)!=len(b):raise ValueError("RD4_ORACLE_LIST")
            for x,y in zip(a,b):walk(x,y)
        elif isinstance(a,str):
            if a!=b:raise ValueError("RD4_ORACLE_CLASSIFICATION")
        elif not isinstance(b,(int,float)) or not math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10):raise ValueError("RD4_ORACLE_NUMERIC")
    e=expected(bars,i);walk(e,actual);walk(e["target"],weights)
    return e["gross_budget"]
