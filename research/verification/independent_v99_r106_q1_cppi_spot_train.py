"""Independent Q1 per-hour source/decision/accounting oracle; no imports of engine."""
import csv,json,math,sys
from datetime import datetime,timezone
from pathlib import Path
from research.verification.independent_d1_native_train_receipts import verify

START=int(datetime(2021,12,9,tzinfo=timezone.utc).timestamp()*1000)
END=int(datetime(2023,10,1,tzinfo=timezone.utc).timestamp()*1000)
HOUR=3600000
HOURS=(END-START)//HOUR
EDGES=[int(datetime.fromisoformat(x).replace(tzinfo=timezone.utc).timestamp()*1000) for x in (
    "2021-12-09T00:00:00","2022-04-20T04:00:00","2022-08-30T09:00:00",
    "2023-01-09T14:00:00","2023-05-21T19:00:00","2023-10-01T00:00:00")]
COSTS={"severe":.0025,"supersevere":.006}
REGIMES=[f"{a}_{b}" for a in ("bull","bear","sideways") for b in ("low","high")]

def load(root):
    if verify(root)["status"]!="INDEPENDENT_FOUR_LEG_TRAIN_SOURCE_COMPLETE_NO_ECONOMICS":
        raise ValueError("Q1_ORACLE_SOURCE_VETO")
    out=[]
    for inst in ("BTC-USDT","ETH-USDT"):
        data=json.loads((root/inst/"train_opens.json").read_bytes())
        if len(data)!=HOURS or any(type(r["ts"])!=int or r["ts"]!=START+i*HOUR for i,r in enumerate(data)):
            raise ValueError("Q1_ORACLE_OUTSIDE_OR_INCOMPLETE_TRAIN_GRID")
        v=[float(r["open"]) for r in data]
        if any(not math.isfinite(x) or x<=0 for x in v):raise ValueError("Q1_ORACLE_BAD_PRICE")
        out.append(v)
    return out

def approx(a,b,label):
    if isinstance(b,bool) or not math.isfinite(float(b)) or abs(a-float(b))>1e-8:
        raise ValueError("Q1_ORACLE_MISMATCH:"+label+":"+str(a)+":"+str(b))

def sigma(a):
    # Centered second moment; no dependence on engine's statistics module.
    avg=math.fsum(a)/len(a)
    return math.sqrt(math.fsum((x-avg)**2 for x in a)/len(a))

def risk_state(p,t):
    if t<720:return None
    history=[v[t-720:t] for v in p]
    rets=[[math.log(q/a) for a,q in zip(v,v[1:])] for v in history]
    mean=[math.fsum(z)/len(z) for z in rets]
    v=[math.fsum((u-m)**2 for u in z) for z,m in zip(rets,mean)]
    r=(math.fsum((x-mean[0])*(y-mean[1]) for x,y in zip(*rets))/math.sqrt(v[0]*v[1])
       if min(v)>0 else None)
    vol=[sigma(z[-72:])*math.sqrt(24.) for z in rets]
    stress=r is None or (r>=.75 and max(vol)>=.04)
    change=history[0][-1]/history[0][0]-1.
    regime=("bear" if change<-.05 else "bull" if change>.05 else "sideways")+("_high" if vol[0]>=.04 else "_low")
    d=[math.sqrt(math.fsum(x*x for x in z if x<0)/len(z)) for z in rets]
    return d,stress,regime

def allocation(d,stress,capital,peak):
    if d[0]<=1e-12 or d[1]<=1e-12:return [0.,0.]
    g=min(.45 if stress else .90,max(0.,3.-2.4*peak/capital))
    f=max(.35,min(.65,d[1]/(d[0]+d[1])))
    return [g*f,g*(1-f)]

def execute(cash,coins,price,target,cost):
    # Solve each piecewise linear fee equation analytically, rather than
    # importing or imitating the strategy's numerical bisection.
    before=[q*p for q,p in zip(coins,price)]
    nav=cash+math.fsum(before)
    candidates=[]
    for s0 in (-1,1):
        for s1 in (-1,1):
            s=[s0,s1]
            e=(nav+cost*math.fsum(a*b for a,b in zip(s,before)))/(1+cost*math.fsum(a*w for a,w in zip(s,target)))
            if all(sign*(w*e-cur)>=-1e-10 for sign,w,cur in zip(s,target,before)):
                candidates.append(e)
    if not candidates or max(candidates)-min(candidates)>1e-8:raise ValueError("Q1_ORACLE_NO_UNIQUE_REBALANCE")
    after=candidates[0]
    values=[w*after for w in target]
    turnover=math.fsum(abs(a-b) for a,b in zip(values,before))
    fee=cost*turnover
    cash2=after-math.fsum(values)
    approx(cash2,cash-math.fsum(a-b for a,b in zip(values,before))-fee,"self_finance")
    if cash2 < -1e-8:raise ValueError("Q1_ORACLE_NEGATIVE_CASH")
    return max(0.,cash2),[v/p for v,p in zip(values,price)],turnover,fee

def replay(p,path,rate):
    cash=1.;coins=[0.,0.];prior=peak=1.;dd=0.
    fold=[0.]*5; days={}
    regs={r:[0,0.] for r in REGIMES}
    entries=locks=adjustments=0;volume=fee_total=0.
    with path.open(newline="") as f:
        rd=csv.DictReader(f)
        for t in range(HOURS):
            row=next(rd,None)
            if row is None or int(row["hour"])!=t:raise ValueError("Q1_ORACLE_HOUR_JOURNAL")
            state=risk_state(p,t);price=[v[t] for v in p]
            trade=fee=0.;target=[0.,0.];action="HOLD"
            if t==HOURS-1:
                action="TERMINAL"
                cash,coins,trade,fee=execute(cash,coins,price,target,rate)
            elif t>=720 and t%24==0:
                action="REBALANCE"
                target=allocation(state[0],state[1],prior,peak)
                if sum(target)<=1e-8:locks+=1
                if sum(coins)<=1e-12 and sum(target)>1e-8:entries+=1
                cash,coins,trade,fee=execute(cash,coins,price,target,rate)
                adjustments+=int(trade>1e-12)
            nav=cash+math.fsum(q*x for q,x in zip(coins,price))
            if min(coins)<0 or cash<0 or not math.isfinite(nav) or nav<=0:raise ValueError("Q1_ORACLE_UNSAFE_ACCOUNT")
            active=int((nav-cash)/nav>1e-8)
            regime=state[2] if state is not None else "warmup"
            if row["action"]!=action or row["regime"]!=regime or int(row["active"])!=active:
                raise ValueError("Q1_ORACLE_DECISION_OR_REGIME_MISMATCH")
            for k,x in (("target_btc",target[0]),("target_eth",target[1]),("cash",cash),
                        ("btc_units",coins[0]),("eth_units",coins[1]),("nav",nav),
                        ("turnover",trade),("model_cost",fee)):
                approx(x,row[k],str(t)+":"+k)
            stamp=START+t*HOUR
            k=next((i for i in range(5) if EDGES[i]<=stamp<EDGES[i+1]),None)
            if k is None:raise ValueError("Q1_ORACLE_SEALED_TIME")
            ret=math.log(nav/prior);fold[k]+=ret;days[t//24]=days.get(t//24,0.)+ret
            if state is not None:
                regs[regime][0]+=active;regs[regime][1]+=ret
            peak=max(peak,nav);dd=min(dd,nav/peak-1.)
            prior=nav;volume+=trade;fee_total+=fee
        if next(rd,None) is not None:raise ValueError("Q1_ORACLE_EXTRA_JOURNAL_ROWS")
    if sum(coins)>1e-12:raise ValueError("Q1_ORACLE_TERMINAL_OPEN")
    daily=[math.expm1(x) for x in days.values()]
    losses=-math.fsum(x for x in daily if x<0)
    b={"cash":0.}
    for name,w in (("BTC",(1,0)),("ETH",(0,1)),("BTC_ETH_50_50",(.5,.5))):
        b[name]=math.fsum(a*v[-1]/v[720] for a,v in zip(w,p))*(1-rate)/(1+rate)-1
    return dict(roi=prior-1,fold_rois=[math.expm1(x) for x in fold],
        positive_folds=sum(x>0 for x in fold),worst_fold=min(math.expm1(x) for x in fold),
        max_drawdown=dd,daily_pf=math.fsum(x for x in daily if x>0)/losses if losses>0 else None,
        best_day_removed_roi=math.expm1(math.fsum(fold)-max(days.values())),modeled_turnover=volume,
        modeled_cost=fee_total,entries=entries,adjustments=adjustments,cash_lock_decision_count=locks,
        regimes={k:{"active_hours":r[0],"roi":math.expm1(r[1])} for k,r in regs.items()},
        passive_benchmarks=b,terminal_flat=True)

def compare(a,b,k=""):
    if isinstance(a,dict):
        if set(a)!=set(b):raise ValueError("Q1_ORACLE_KEYS:"+k)
        for n,v in a.items():compare(v,b[n],k+"/"+n)
    elif isinstance(a,list):
        if len(a)!=len(b):raise ValueError("Q1_ORACLE_LIST:"+k)
        for i,(x,y) in enumerate(zip(a,b)):compare(x,y,k+"/"+str(i))
    elif a is None or isinstance(a,bool):
        if a is not b:raise ValueError("Q1_ORACLE_BOOLEAN:"+k)
    else:approx(a,b,k)

def main(root,output):
    output=Path(output); root=Path(root)
    p=load(root)
    original=json.loads((output/"q1_report.json").read_text())
    for k in ("native_execution_provenance","validation_opened","final_holdout_opened","orders_enabled",
              "promotion_authorized","paper_publication_authorized"):
        if original[k] is not False:raise ValueError("Q1_ORACLE_UNSAFE_PROMOTION")
    vals={}
    for scenario,fee in COSTS.items():
        vals[scenario]=replay(p,output/(scenario+".csv"),fee)
        compare(vals[scenario],original[scenario],scenario)
    a,b=vals.values()
    g={
      "positive_both":min(a["roi"],b["roi"])>0,
      "four_positive_folds_both":min(a["positive_folds"],b["positive_folds"])>=4,
      "worst_fold_both":min(a["worst_fold"],b["worst_fold"])>=-.05,
      "maxdd_both":min(a["max_drawdown"],b["max_drawdown"])>=-.25,
      "daily_pf_both":a["daily_pf"] is not None and b["daily_pf"] is not None and min(a["daily_pf"],b["daily_pf"])>1,
      "best_day_removed_both":min(a["best_day_removed_roi"],b["best_day_removed_roi"])>0,
      "above_passive_both":a["roi"]>max(a["passive_benchmarks"].values()) and b["roi"]>max(b["passive_benchmarks"].values()),
      "four_active_positive_regimes_both":min(sum(r["active_hours"]>=48 and r["roi"]>0 for r in x["regimes"].values()) for x in vals.values())>=4,
      "entry_terminal_both":min(a["entries"],b["entries"])>=1 and a["terminal_flat"] and b["terminal_flat"],
      "source_and_accounting":True,"native_execution_provenance":False}
    for k,v in g.items():
        if k!="source_and_accounting" and original["fixed_gates"][k] is not v:raise ValueError("Q1_ORACLE_GATE_MISMATCH:"+k)
    status="Q1_MODEL_ONLY_HOLD_NATIVE_PROVENANCE" if all(v for k,v in g.items() if k!="native_execution_provenance") else "Q1_PERMANENTLY_REJECTED_NO_RETUNE"
    report=dict(status=status,preregistered_fixed_gates=g,independent_original_source_verified=True,
                independent_hourly_account_replay_pass=True,train_hours=HOURS,scenarios=vals,
                promotion_authorized=False,holdout_accessed=False,validation_opened=False,orders_enabled=False)
    (output/"q1_independent_verdict.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("usage: oracle SOURCE OUTPUT")
    main(*sys.argv[1:])
