"""Q2 preregistered spot-led versus swap-volume pressure spot TRAIN, model only, never orders."""
from __future__ import annotations
import csv, json, math, statistics, sys
from datetime import datetime,timezone
from pathlib import Path
from research.verification.independent_d1_native_train_receipts import verify
from research.tools.v99_r106_d1_real_train_source_join import START, END, HOURS, HOUR, FOLD_EDGES, strict_json

WARMUP=721
FIRST_DECISION=840
COSTS={"severe":.0025,"supersevere":.006}
FIELDS=("hour","action","target_btc","target_eth","cash","btc_units","eth_units",
        "nav","turnover","model_cost","regime","active")
REGIMES=tuple(f"{t}_{v}" for t in ("bull","sideways","bear") for v in ("low","high"))

def source(root):
    root=Path(root)
    if verify(root)["status"]!="INDEPENDENT_FOUR_LEG_TRAIN_SOURCE_COMPLETE_NO_ECONOMICS":
        raise ValueError("Q2_SOURCE_VETO")
    all_bars=[]
    for name in ("BTC-USDT","ETH-USDT","BTC-USDT-SWAP","ETH-USDT-SWAP"):
        rows={}
        for page in sorted((root/name).glob("page_*.raw.json")):
            for raw in strict_json(page)["data"]:
                t=int(raw[0])
                if t<START:continue
                if t>=END or t in rows or raw[8]!="1":raise ValueError("Q2_SOURCE_NONTRAIN_OR_DUPLICATE")
                o,h,l,c,v=[float(raw[k]) for k in (1,2,3,4,7)]
                if not all(map(math.isfinite,(o,h,l,c,v))) or min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c):raise ValueError("Q2_BAD_OHLC_QUOTE_TURNOVER")
                rows[t]=(o,h,l,c,v)
        if sorted(rows)!=list(range(START,END,HOUR)):raise ValueError("Q2_MISSING_SOURCE_GRID")
        all_bars.append([rows[t] for t in sorted(rows)])
    p=[[x[0] for x in a] for a in all_bars[:2]]
    q=[]
    for a in all_bars:
        q.append([(0. if h==l else v*(2*c-h-l)/(h-l),v) for o,h,l,c,v in a])
    return p,q

def features(p,q,t):
    if t<WARMUP:return None
    # All feature windows end at t-2; t-1 is an entire embargo hour.
    vol=[statistics.pstdev([math.log(v[k]/v[k-1]) for k in range(t-73,t-1)])*math.sqrt(24) for v in p]
    trend=p[0][t-2]/p[0][t-721]-1
    regime=("bull" if trend>.05 else "bear" if trend<-.05 else "sideways")+("_high" if vol[0]>=.04 else "_low")
    w=(0.,0.)
    if t%168==0:
        scores=[]
        for leg in q:
            vals=leg[t-169:t-1]
            denom=math.fsum(v for n,v in vals)
            scores.append(math.fsum(n for n,v in vals)/denom if denom>0 else None)
        w=tuple((.20 if vol[i]>=.04 else .40) if scores[i] is not None and scores[i+2] is not None and scores[i]>0 and scores[i]>scores[i+2] else 0. for i in (0,1))
    return w,regime

def rebalance(cash,units,px,w,cost):
    before=[q*p for q,p in zip(units,px)]
    nav=cash+sum(before)
    def res(v):return v+cost*sum(abs(a*v-b) for a,b in zip(w,before))-nav
    lo,hi=0.,nav
    for _ in range(72):
        mid=(lo+hi)/2
        if res(mid)>0:hi=mid
        else:lo=mid
    after=(lo+hi)/2
    dest=[a*after for a in w]
    turnover=sum(abs(a-b) for a,b in zip(dest,before))
    fee=turnover*cost
    newcash=cash-sum(a-b for a,b in zip(dest,before))-fee
    if newcash<-1e-9 or abs(newcash+sum(dest)-(nav-fee))>1e-8:
        raise ValueError("Q2_SELF_FINANCING")
    return max(0.,newcash),[a/b for a,b in zip(dest,px)],turnover,fee

def fold_index(t):
    stamp=START+t*HOUR
    for k,(a,b) in enumerate(zip(FOLD_EDGES,FOLD_EDGES[1:])):
        if a<=stamp<b:return k
    raise ValueError("Q2_SEALED_BOUNDARY")

def simulate(p,q,scenario,out):
    rate=COSTS[scenario]
    cash,units=1.,[0.,0.]
    previous=hwm=1.
    fold=[0.]*5;days={}
    regimes={k:[0,0.] for k in REGIMES}
    maxdd=0.;total_turn=total_cost=0.
    entries=adjustments=locks=0
    with open(out,"w",newline="") as file:
        wr=csv.DictWriter(file,fieldnames=FIELDS);wr.writeheader()
        for t in range(HOURS):
            f=features(p,q,t);px=[v[t] for v in p];turn=fee=0.;action="HOLD"
            w=(0.,0.)
            if t==HOURS-1:
                w=(0.,0.);action="TERMINAL"
                cash,units,turn,fee=rebalance(cash,units,px,w,rate)
            elif f is not None and t%168==0:
                w=f[0];action="REBALANCE"
                if sum(w)>1e-8:locks+=1
                if sum(units)<=1e-12 and sum(w)>1e-8:entries+=1
                cash,units,turn,fee=rebalance(cash,units,px,w,rate)
                if turn>1e-12:adjustments+=1
            nav=cash+sum(q*x for q,x in zip(units,px))
            if not math.isfinite(nav) or nav<=0 or cash<0 or min(units)<0:
                raise ValueError("Q2_ACCOUNT_INVALID")
            active=int(sum(q*x for q,x in zip(units,px))/nav>1e-8)
            lr=math.log(nav/previous)
            fold[fold_index(t)]+=lr;days[t//24]=days.get(t//24,0.)+lr
            regime=f[1] if f else "warmup"
            if f is not None:
                regimes[regime][0]+=active;regimes[regime][1]+=lr
            hwm=max(hwm,nav);maxdd=min(maxdd,nav/hwm-1)
            total_turn+=turn;total_cost+=fee
            row=dict(hour=t,action=action,target_btc=w[0],target_eth=w[1],cash=cash,
                     btc_units=units[0],eth_units=units[1],nav=nav,turnover=turn,model_cost=fee,
                     regime=regime,active=active);wr.writerow(row)
            previous=nav
    if any(q>1e-12 for q in units):raise ValueError("Q2_TERMINAL_NOT_FLAT")
    dr=[math.expm1(x) for x in days.values()]
    neg=-sum(x for x in dr if x<0)
    pf=sum(x for x in dr if x>0)/neg if neg>0 else None
    br={}
    for label,w in (("BTC",(1.,0.)),("ETH",(0.,1.)),("BTC_ETH_50_50",(.5,.5)),("cash",(0.,0.))):
        br[label]=(sum(a*v[-1]/v[FIRST_DECISION] for a,v in zip(w,p))*(1-rate)/(1+rate)-1) if label!="cash" else 0.
    return dict(roi=previous-1,fold_rois=[math.expm1(x) for x in fold],
        positive_folds=sum(x>0 for x in fold),worst_fold=min(math.expm1(x) for x in fold),
        max_drawdown=maxdd,daily_pf=pf,
        best_day_removed_roi=math.expm1(sum(fold)-max(days.values())),
        modeled_turnover=total_turn,modeled_cost=total_cost,entries=entries,adjustments=adjustments,
        qualifying_weekly_decisions=locks,
        regimes={k:dict(active_hours=v[0],roi=math.expm1(v[1])) for k,v in regimes.items()},
        passive_benchmarks=br,terminal_flat=True)

def gates(report):
    rows=[report[k] for k in COSTS]
    return {"positive_both":all(x["roi"]>0 for x in rows),
      "four_positive_folds_both":all(x["positive_folds"]>=4 for x in rows),
      "worst_fold_both":all(x["worst_fold"]>=-.05 for x in rows),
      "maxdd_both":all(x["max_drawdown"]>=-.25 for x in rows),
      "daily_pf_both":all(x["daily_pf"] is not None and x["daily_pf"]>1 for x in rows),
      "best_day_removed_both":all(x["best_day_removed_roi"]>0 for x in rows),
      "above_passive_both":all(x["roi"]>max(x["passive_benchmarks"].values()) for x in rows),
      "four_active_positive_regimes_both":all(sum(r["active_hours"]>=48 and r["roi"]>0 for r in x["regimes"].values())>=4 for x in rows),
      "entry_terminal_both":all(x["entries"]>=1 and x["qualifying_weekly_decisions"]>=20 and x["terminal_flat"] for x in rows),
      "source_and_accounting":False,"native_execution_provenance":False}

def main(root,out):
    p,q=source(root)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    report={k:simulate(p,q,k,out/(k+".csv")) for k in COSTS}
    g=gates(report)
    status=("Q2_MODEL_ONLY_PENDING_INDEPENDENT_ORACLE" if all(v for k,v in g.items() if k not in ("source_and_accounting","native_execution_provenance"))
            else "Q2_NUMERIC_REJECTION_PENDING_INDEPENDENT_ORACLE")
    report.update(schema="V99_R106_Q2_SPOT_LED_FLOW_TRAIN_V1",status=status,fixed_gates=g,original_train_hours=HOURS,
      original_source_verified=True,original_market_opens_not_fills=True,
      native_execution_provenance=False,validation_opened=False,final_holdout_opened=False,
      orders_enabled=False,promotion_authorized=False,paper_publication_authorized=False)
    (out/"q2_report.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"status":status,"roi":[report[k]["roi"] for k in COSTS],
                      "maxdd":[report[k]["max_drawdown"] for k in COSTS],"fixed_gates":g,
                      "promotion_authorized":False}))
if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("usage: Q2 SOURCE OUT")
    main(*sys.argv[1:])
