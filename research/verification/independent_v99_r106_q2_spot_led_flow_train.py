"""Independent Q2 per-hour source/decision/accounting oracle; no imports of engine."""
import csv,json,math,sys
from datetime import datetime,timezone
from pathlib import Path
from decimal import Decimal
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
        raise ValueError("Q2_ORACLE_SOURCE_VETO")
    manifest=json.loads((root/"manifest.json").read_bytes())
    by={}
    for inst in ("BTC-USDT-SWAP","ETH-USDT-SWAP","ETH-USDT","BTC-USDT"):
        arr=[None]*HOURS
        for meta in manifest["instruments"][inst]["pages"]:
            payload=json.loads((root/inst/meta["file"]).read_bytes())
            for bar in payload["data"]:
                stamp=int(bar[0]); j=(stamp-START)//HOUR
                if stamp<START:continue
                if stamp>=END or stamp%HOUR or arr[j] is not None or bar[8]!="1":
                    raise ValueError("Q2_ORACLE_SOURCE_TIME")
                o,h,l,c,v=map(Decimal,[bar[1],bar[2],bar[3],bar[4],bar[7]])
                if not all(x.is_finite() for x in (o,h,l,c,v)) or min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c):
                    raise ValueError("Q2_ORACLE_SOURCE_VALUE")
                # Independent algebra for close location and Decimal quote turnover.
                q=Decimal(0) if h==l else (Decimal(2)*(c-l)/(h-l)-1)*v
                arr[j]=(float(o),q,v)
        if any(x is None for x in arr):raise ValueError("Q2_ORACLE_SOURCE_MISSING")
        by[inst]=arr
    return by

def approx(a,b,label):
    if isinstance(b,bool) or not math.isfinite(float(b)) or abs(a-float(b))>1e-8:
        raise ValueError("Q2_ORACLE_MISMATCH:"+label+":"+str(a)+":"+str(b))

def sigma(a):
    # Centered second moment; no dependence on engine's statistics module.
    avg=math.fsum(a)/len(a)
    return math.sqrt(math.fsum((x-avg)**2 for x in a)/len(a))

def risk_state(by,t):
    if t<721:return None
    weights=[]
    for coin in ("BTC-USDT","ETH-USDT"):
        a=by[coin]; h=[math.log(row[0]) for row in a[t-74:t-1]]
        vol=sigma([y-x for x,y in zip(h,h[1:])])*math.sqrt(24)
        if coin=="BTC-USDT":
            change=a[t-2][0]/a[t-721][0]-1
            regime=("bear" if change<-.05 else "bull" if change>.05 else "sideways")+("_high" if vol>=.04 else "_low")
        w=0.
        if t%168==0:
            # Distinct ratio comparison by cross multiplication in Decimal.
            spot=a[t-169:t-1]; swap=by[coin+"-SWAP"][t-169:t-1]
            sn=sum(x[1] for x in spot); sd=sum(x[2] for x in spot)
            dn=sum(x[1] for x in swap); dd=sum(x[2] for x in swap)
            if sd>0 and dd>0 and sn>0 and sn*dd>dn*sd:
                w=.2 if vol>=.04 else .4
        weights.append(w)
    return weights,regime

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
    if not candidates or max(candidates)-min(candidates)>1e-8:raise ValueError("Q2_ORACLE_NO_UNIQUE_REBALANCE")
    after=candidates[0]
    values=[w*after for w in target]
    turnover=math.fsum(abs(a-b) for a,b in zip(values,before))
    fee=cost*turnover
    cash2=after-math.fsum(values)
    approx(cash2,cash-math.fsum(a-b for a,b in zip(values,before))-fee,"self_finance")
    if cash2 < -1e-8:raise ValueError("Q2_ORACLE_NEGATIVE_CASH")
    return max(0.,cash2),[v/p for v,p in zip(values,price)],turnover,fee

def replay(by,path,rate):
    p=[[x[0] for x in by[coin]] for coin in ("BTC-USDT","ETH-USDT")]
    cash=1.;coins=[0.,0.];prior=peak=1.;dd=0.
    fold=[0.]*5; days={}
    regs={r:[0,0.] for r in REGIMES}
    entries=locks=adjustments=0;volume=fee_total=0.
    with path.open(newline="") as f:
        rd=csv.DictReader(f)
        for t in range(HOURS):
            row=next(rd,None)
            if row is None or int(row["hour"])!=t:raise ValueError("Q2_ORACLE_HOUR_JOURNAL")
            state=risk_state(by,t);price=[v[t] for v in p]
            trade=fee=0.;target=[0.,0.];action="HOLD"
            if t==HOURS-1:
                action="TERMINAL"
                cash,coins,trade,fee=execute(cash,coins,price,target,rate)
            elif t>=721 and t%168==0:
                action="REBALANCE"
                target=state[0]
                if sum(target)>1e-8:locks+=1
                if sum(coins)<=1e-12 and sum(target)>1e-8:entries+=1
                cash,coins,trade,fee=execute(cash,coins,price,target,rate)
                adjustments+=int(trade>1e-12)
            nav=cash+math.fsum(q*x for q,x in zip(coins,price))
            if min(coins)<0 or cash<0 or not math.isfinite(nav) or nav<=0:raise ValueError("Q2_ORACLE_UNSAFE_ACCOUNT")
            active=int((nav-cash)/nav>1e-8)
            regime=state[1] if state is not None else "warmup"
            if row["action"]!=action or row["regime"]!=regime or int(row["active"])!=active:
                raise ValueError("Q2_ORACLE_DECISION_OR_REGIME_MISMATCH")
            for k,x in (("target_btc",target[0]),("target_eth",target[1]),("cash",cash),
                        ("btc_units",coins[0]),("eth_units",coins[1]),("nav",nav),
                        ("turnover",trade),("model_cost",fee)):
                approx(x,row[k],str(t)+":"+k)
            stamp=START+t*HOUR
            k=next((i for i in range(5) if EDGES[i]<=stamp<EDGES[i+1]),None)
            if k is None:raise ValueError("Q2_ORACLE_SEALED_TIME")
            ret=math.log(nav/prior);fold[k]+=ret;days[t//24]=days.get(t//24,0.)+ret
            if state is not None:
                regs[regime][0]+=active;regs[regime][1]+=ret
            peak=max(peak,nav);dd=min(dd,nav/peak-1.)
            prior=nav;volume+=trade;fee_total+=fee
        if next(rd,None) is not None:raise ValueError("Q2_ORACLE_EXTRA_JOURNAL_ROWS")
    if sum(coins)>1e-12:raise ValueError("Q2_ORACLE_TERMINAL_OPEN")
    daily=[math.expm1(x) for x in days.values()]
    losses=-math.fsum(x for x in daily if x<0)
    b={"cash":0.}
    for name,w in (("BTC",(1,0)),("ETH",(0,1)),("BTC_ETH_50_50",(.5,.5))):
        b[name]=math.fsum(a*v[-1]/v[840] for a,v in zip(w,p))*(1-rate)/(1+rate)-1
    return dict(roi=prior-1,fold_rois=[math.expm1(x) for x in fold],
        positive_folds=sum(x>0 for x in fold),worst_fold=min(math.expm1(x) for x in fold),
        max_drawdown=dd,daily_pf=math.fsum(x for x in daily if x>0)/losses if losses>0 else None,
        best_day_removed_roi=math.expm1(math.fsum(fold)-max(days.values())),modeled_turnover=volume,
        modeled_cost=fee_total,entries=entries,adjustments=adjustments,qualifying_weekly_decisions=locks,
        regimes={k:{"active_hours":r[0],"roi":math.expm1(r[1])} for k,r in regs.items()},
        passive_benchmarks=b,terminal_flat=True)

def compare(a,b,k=""):
    if isinstance(a,dict):
        if set(a)!=set(b):raise ValueError("Q2_ORACLE_KEYS:"+k)
        for n,v in a.items():compare(v,b[n],k+"/"+n)
    elif isinstance(a,list):
        if len(a)!=len(b):raise ValueError("Q2_ORACLE_LIST:"+k)
        for i,(x,y) in enumerate(zip(a,b)):compare(x,y,k+"/"+str(i))
    elif a is None or isinstance(a,bool):
        if a is not b:raise ValueError("Q2_ORACLE_BOOLEAN:"+k)
    else:approx(a,b,k)

def main(root,output):
    output=Path(output); root=Path(root)
    p=load(root)
    original=json.loads((output/"q2_report.json").read_text())
    for k in ("native_execution_provenance","validation_opened","final_holdout_opened","orders_enabled",
              "promotion_authorized","paper_publication_authorized"):
        if original[k] is not False:raise ValueError("Q2_ORACLE_UNSAFE_PROMOTION")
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
      "entry_terminal_both":min(a["entries"],b["entries"])>=1 and min(a["qualifying_weekly_decisions"],b["qualifying_weekly_decisions"])>=20 and a["terminal_flat"] and b["terminal_flat"],
      "source_and_accounting":True,"native_execution_provenance":False}
    for k,v in g.items():
        if k!="source_and_accounting" and original["fixed_gates"][k] is not v:raise ValueError("Q2_ORACLE_GATE_MISMATCH:"+k)
    status="Q2_MODEL_ONLY_HOLD_NATIVE_PROVENANCE" if all(v for k,v in g.items() if k!="native_execution_provenance") else "Q2_PERMANENTLY_REJECTED_NO_RETUNE"
    report=dict(status=status,preregistered_fixed_gates=g,independent_original_source_verified=True,
                independent_hourly_account_replay_pass=True,train_hours=HOURS,scenarios=vals,
                promotion_authorized=False,holdout_accessed=False,validation_opened=False,orders_enabled=False)
    (output/"q2_independent_verdict.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("usage: oracle SOURCE OUTPUT")
    main(*sys.argv[1:])
