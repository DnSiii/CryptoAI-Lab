"""Separate synthetic mark/fill oracle: analytic 16 trade-sign regions, Decimal."""
from decimal import Decimal,localcontext
import itertools,math
A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
def d(v):return Decimal(str(v))
def expected(pre,prior,mark,execution,cost,target=None,reductions=None):
    with localcontext() as ctx:
        ctx.prec=60
        E=d(pre);q={a:d(prior[a]) for a in A};m={a:d(mark[a]) for a in A};x={a:d(execution[a]) for a in A};c=d(cost)
        if target is not None:
            t={a:d(target[a]) for a in A};roots=[]
            for signs in itertools.product((-1,1),repeat=4):
                k={a:m[a]-x[a]-c*x[a]*s for a,s in zip(A,signs)}
                den=1-sum(k[a]*t[a]/m[a] for a in A)
                if den==0:continue
                e=(E-sum(k[a]*q[a] for a in A))/den
                if e<=0:continue
                q1={a:t[a]*e/m[a] for a in A}
                if all((q1[a]-q[a])*s>=-d("1e-45") for a,s in zip(A,signs)):
                    if not any(abs(e-v)<d("1e-45") for v in roots):roots.append(e)
            if len(roots)!=1:raise ValueError("ORACLE_ROOT_COUNT")
            q1={a:t[a]*roots[0]/m[a] for a in A}
        else:q1={a:q[a]*(1-d(reductions[a])) for a in A}
        delta={a:q1[a]-q[a] for a in A};notional={a:abs(delta[a])*x[a] for a in A}
        fee=c*sum(notional.values());adjust=sum(delta[a]*(m[a]-x[a]) for a in A);end=E+adjust-fee
        def cv(v):return {a:float(v[a]) for a in A}
        return {"post_units":cv(q1),"fills":cv(delta),"fill_notional":cv(notional),"fee":float(fee),"mark_to_fill_pnl":float(adjust),"post_equity":float(end)}
def check(receipt,**kwargs):
    z=expected(**kwargs)
    for k,v in z.items():
        if isinstance(v,dict):
            for a in A:
                if not math.isclose(v[a],receipt[k][a],abs_tol=1e-8,rel_tol=1e-10):raise ValueError("ORACLE_"+k+"_"+a)
        elif not math.isclose(v,receipt[k],abs_tol=1e-8,rel_tol=1e-10):raise ValueError("ORACLE_"+k)
