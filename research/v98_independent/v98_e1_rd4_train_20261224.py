"""RD4 non-overlapping block jackknife and empirical minimax risk complete engine; only pinned Clean4 TRAIN."""
import argparse,gzip,hashlib,json,math,statistics
from pathlib import Path
from .v98_phase243_training_reader import load,START_MS
from .v98_c27_independent_continuation_audit_20261224 import PIN_PRICE,PIN_FUND
from .v98_dot_epoch_e1_custody_gate_20261224 import check_economic_gate,canonical

ASSETS=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCALES=(1,2,4,8,12)
START=744  # Dec-2022 unscored; first Jan-2023 00:00 UTC
N=27048
FEE=.0007
CLOCK=24
def sign(x):return (x>0)-(x<0)
def trim(w,g):
    d={a:sign(w[a])*min(abs(w[a]),.30) for a in ASSETS}
    total=sum(abs(v) for v in d.values())
    return {a:v*(g/total if total>g else 1.) for a,v in d.items()}
def queue(w,g):
    d=trim(w,g)
    return {a:0. if abs(w[a])<1e-12 else max(0.,min(1.,1-abs(d[a])/abs(w[a]))) for a in ASSETS}
def is_strategic(i):return i>=START and (i-START)%CLOCK==0
def limits(x):
    means=[sum(x[j] for j in range(len(x)) if j!=i)/(len(x)-1) for i in range(len(x))]
    return min(means),max(means)
def robust(x):
    lo,hi=limits(x)
    return lo if lo>0 else (hi if hi<0 else 0.)
def signal(bars,rates,i,prior_eq,prior_peak):
    if i<168:raise ValueError("RD4_WARMUP")
    returns={a:[bars[a][i-121+24*j][3]/bars[a][i-145+24*j][3]-1 for j in range(6)] for a in ASSETS}
    market=[sum(returns[a][j] for a in ASSETS)/4 for j in range(6)]
    growth={a:robust(returns[a]) for a in ASSETS}
    opportunity={a:robust([v-m for v,m in zip(returns[a],market)]) for a in ASSETS}
    opportunity={a:v if abs(v)>.0168 else 0. for a,v in opportunity.items()}
    relative={a:0. for a in ASSETS}
    pairs=[(limits([x-y for x,y in zip(returns[a],returns[b])])[0],a,b) for a in ASSETS for b in ASSETS if a!=b]
    best=sorted(pairs,key=lambda t:(-t[0],t[1],t[2]))[0]
    if best[0]>.0168:relative[best[1]]=1.;relative[best[2]]=-1.
    stress={a:0. for a in ASSETS}
    previous=robust(market[:5]);shock=abs(market[-1])>2*statistics.median(abs(v) for v in market[:5])
    consensus=robust(market);state="UP" if consensus>0 else ("DOWN" if consensus<0 else "MIXED")
    if shock and market[-1]<0 and previous>0:state="STRESS";stress={a:-.25 for a in ASSETS}
    elif shock and market[-1]>0 and previous<0:state="RECOVERY";stress={a:.25 for a in ASSETS}
    proportions={"UP":(.75,.15,.10,0.),"DOWN":(.75,.15,.10,0.),"MIXED":(.50,.25,.25,0.),"STRESS":(.55,.10,.15,.20),"RECOVERY":(.55,.10,.15,.20)}[state]
    result={a:0. for a in ASSETS};sleeves=(growth,opportunity,relative,stress)
    for j,s in enumerate(sleeves):
        norm=sum(abs(v) for v in s.values())
        if norm:
            for a in ASSETS:result[a]+=proportions[j]*s[a]/norm
    loss=max(0.,-min(sum(result[a]*returns[a][j] for a in ASSETS) for j in range(6)))
    g=min(.85,.03/loss) if loss>0 else .85
    target=trim({a:g*v for a,v in result.items()},g)
    return {"target":target,"scores":dict(zip(("growth","opportunity","relative","stress"),sleeves)),
            "state":state,"gross_budget":g,"worst_empirical_block_loss":loss,"market_blocks":market,
            "market_robust_signal":consensus,"regime":regime_at(bars,i)}
def regime_at(bars,i):
    mean=sum(bars[a][i-1][3]/bars[a][i-168][3]-1 for a in ASSETS)/4
    return "BULL" if mean>.02 else ("BEAR" if mean<-.02 else "SIDEWAYS")
def replay(bars,rates,scale):
    eq=peak=10000.;w={a:0. for a in ASSETS};q={a:0. for a in ASSETS};rows=[];active_g=.85
    for i in range(START,N):
        prior_eq=eq;prior_peak=peak
        change={a:bars[a][i][0]/bars[a][i-1][0]-1 for a in ASSETS}
        gross=sum(w[a]*change[a] for a in ASSETS)
        funding=sum(-w[a]*rates[a].get(i,0.) for a in ASSETS)
        factor=1+gross+funding
        if not math.isfinite(factor) or factor<=0:raise ValueError("RD4_RUIN_MARK")
        marked={a:w[a]*(1+change[a])/factor for a in ASSETS}
        if is_strategic(i):
            decision=signal(bars,rates,i,prior_eq,prior_peak);target=decision["target"];active_g=decision["gross_budget"];kind="strategic"
        else:
            decision=None;target={a:marked[a]*(1-q[a]) for a in ASSETS};kind="safety" if any(q.values()) else "hold"
        turn=sum(abs(target[a]-marked[a]) for a in ASSETS);fee=turn*FEE*scale
        if fee>=1 or not math.isfinite(fee):raise ValueError("RD4_RUIN_COST")
        pre=eq*factor;eq=pre*(1-fee);peak=max(peak,pre,eq)
        q=queue(target,active_g);w=dict(target)
        rows.append({"index":i,"equity":eq,"pre":pre,"gross_return":gross,"funding_return":funding,
                     "turnover":turn,"fee_return":fee,"marked":marked,"weights":w,"queue":dict(q),
                     "kind":kind,"regime":regime_at(bars,i),"prior_equity":prior_eq,"decision":decision})
    final_factor=1+sum(w[a]*(bars[a][-1][3]/bars[a][-1][0]-1) for a in ASSETS)
    if not math.isfinite(final_factor) or final_factor<=0:raise ValueError("RD4_RUIN_FINAL")
    rows[-1]["terminal_close_equity"]=eq*final_factor
    return rows
def audit(bars,rates,scale,rows):
    """Separate arithmetic over published row fields, price/funding and prior book."""
    def near(a,b):
        if not math.isfinite(a) or not math.isfinite(b) or not math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-11):
            raise ValueError("RD4_LEDGER_AUDIT")
    from .v98_e1_rd4_strategy_oracle_20261224 import check_strategy
    pos={a:0. for a in ASSETS};pending={a:0. for a in ASSETS};balance=peak=10000.;strategic_count=0;funding_settlements=0;allowed=.85
    if len(rows)!=N-START:raise ValueError("RD4_LEDGER_LENGTH")
    for t,r in enumerate(rows):
        i=START+t
        if r["index"]!=i:raise ValueError("RD4_CLOCK")
        gross=carry=0.; moves={}
        for a in ASSETS:
            moves[a]=bars[a][i][0]/bars[a][i-1][0]-1
            gross+=pos[a]*moves[a];carry-=pos[a]*rates[a].get(i,0.)
        near(gross,r["gross_return"]);near(carry,r["funding_return"]);near(balance,r["prior_equity"])
        f=1+gross+carry;before=balance*f;near(before,r["pre"])
        turnover=0.
        for a in ASSETS:
            mark=pos[a]*(1+moves[a])/f;near(mark,r["marked"][a]);after=r["weights"][a]
            turnover+=abs(after-mark)
            if (i-START)%24:near(after,mark*(1-pending[a]))
        kind="strategic" if (i-START)%24==0 else ("safety" if any(pending.values()) else "hold")
        if r["kind"]!=kind:raise ValueError("RD4_ORDER_CLOCK")
        if kind=="strategic":
            allowed=check_strategy(bars,rates,i,balance,peak,r["decision"],r["weights"]);strategic_count+=1
        elif r["decision"] is not None:raise ValueError("RD4_OFF_CLOCK_SIGNAL")
        funding_settlements+=sum(i in rates[a] for a in ASSETS)
        near(turnover,r["turnover"]);fee=turnover*.0007*scale;near(fee,r["fee_return"])
        balance=before*(1-fee);near(balance,r["equity"]);peak=max(peak,before,balance)
        pos=dict(r["weights"]); clipped={a:min(abs(pos[a]),.30) for a in ASSETS}
        gross_cap=sum(clipped.values())
        pending={a:0. if abs(pos[a])<1e-12 else max(0.,min(1.,1-clipped[a]*(allowed/gross_cap if gross_cap>allowed else 1.)/abs(pos[a]))) for a in ASSETS}
        for a in ASSETS:near(pending[a],r["queue"][a])
        # Independently recalculate causal regime using 168 completed closes.
        z=sum(bars[a][i-1][3]/bars[a][i-168][3]-1 for a in ASSETS)*.25
        if r["regime"]!=("BULL" if z>.02 else ("BEAR" if z<-.02 else "SIDEWAYS")):raise ValueError("RD4_REGIME_CLOCK")
    terminal=balance*(1+sum(pos[a]*(bars[a][-1][3]/bars[a][-1][0]-1) for a in ASSETS))
    near(terminal,rows[-1]["terminal_close_equity"])
    return {"hours":len(rows),"strategic_ticks_independently_checked":strategic_count,"native_settlement_terms_checked":funding_settlements,"oracle":"INDEPENDENT_SIGNAL_AND_ACCOUNTING"}
def cell(rows):
    start=rows[0]["prior_equity"];end=rows[-1].get("terminal_close_equity",rows[-1]["equity"])
    daily=[];prior=start;peak=start;dd=0.;reg={k:[0,1.] for k in ("BULL","BEAR","SIDEWAYS")};hhi=[];maxgross=maxasset=0.;breaches=0;fees=funding=0.;turnover=0.
    for j,r in enumerate(rows):
        val=r.get("terminal_close_equity",r["equity"]);peak=max(peak,r["pre"]);dd=max(dd,1-r["pre"]/peak)
        peak=max(peak,r["equity"]);dd=max(dd,1-r["equity"]/peak);peak=max(peak,val);dd=max(dd,1-val/peak)
        if r["index"]%24==23:daily.append(val/prior-1);prior=val
        rg=reg[r["regime"]];rg[0]+=1;rg[1]*=val/r["prior_equity"]
        a=[abs(r["weights"][a]) for a in ASSETS];g=sum(a);m=max(a)
        maxgross=max(maxgross,g);maxasset=max(maxasset,m);breaches+=int(g>1+1e-10 or m>.4+1e-10)
        if g>1e-12:hhi.append(sum((w/g)**2 for w in a))
        fees+=r["pre"]*r["fee_return"];funding+=r["prior_equity"]*r["funding_return"];turnover+=r["turnover"]
    if len(daily)*24!=len(rows):raise ValueError("RD4_DAY_LENGTH")
    up=[v for v in daily if v>0];down=[v for v in daily if v<0];n=len(daily);d=sorted(daily)
    return {"hours":len(rows),"calendar_days":n,"positive_days":len(up),"return":end/start-1,
            "compounded_cagr":(end/start)**(365.2425/n)-1,"max_drawdown":dd,"daily_pf":sum(up)/-sum(down) if down else None,
            "daily_payoff":statistics.mean(up)/-statistics.mean(down) if up and down else None,
            "daily_win_rate_including_flat":len(up)/n,"turnover":turnover,"fees":fees,"native_funding":funding,
            "p01":d[max(0,math.ceil(.01*n)-1)],"p05":d[max(0,math.ceil(.05*n)-1)],"worst_day":d[0],
            "concentration_hhi":statistics.mean(hhi) if hhi else 0.,"max_asset_abs_weight":maxasset,"max_gross":maxgross,
            "initial_equity":start,"final_equity":end,"ruin":False,"hard_cap_breaches":breaches,"unaudited_rows":0,
            "regime_reports":{k:{"hours":v[0],"return":v[1]-1} for k,v in reg.items()}}
def digest_rows(rows):
    h=hashlib.sha256()
    for r in rows:h.update(canonical(r)+b"\n")
    return h.hexdigest()
def run(prices,manifest,funding,output):
    data=load(prices,manifest,funding)
    if data["hours"]!=N or data["holdout_accessed"] is not False or data["price_manifest_sha256"]!=PIN_PRICE or data["funding_manifest_sha256"]!=PIN_FUND:raise ValueError("RD4_UNPINNED_SOURCE")
    bars=data["bars"];rates={a:{(t-START_MS)//3600000:v for t,v in data["funding"][a].items()} for a in ASSETS}
    p=json.loads(Path(__file__).with_name("v98_dot_epoch_e1_custody_protocol_20261224.json").read_text());train=p["clean_training"]
    d={"stage":"training","start_utc":train["score_start_utc"],"end_utc":train["end_utc"],"no_fitting_or_retune":True,
       "deterministic_ledger_replay":True,"native_source_reconciled":True,"independent_audit":True,"overall":{},"folds":[],
       "native_source_receipt_sha256":hashlib.sha256((PIN_PRICE+PIN_FUND).encode()).hexdigest(),
       "price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND}
    sizes=(8760,8784,8760);d["folds"]=[{"start_utc":f[0],"end_utc":f[1],"scenarios":{}} for f in train["folds"]]
    hs={};receipts={}
    output=Path(output).resolve()
    if "v98_independent" not in output.parts:raise ValueError("RD4_NAMESPACE")
    output.parent.mkdir(parents=True,exist_ok=True)
    for scale in SCALES:
        rows=replay(bars,rates,scale);receipt=audit(bars,rates,scale,rows);digest=digest_rows(rows)
        again=replay(bars,rates,scale)
        if digest_rows(again)!=digest:raise ValueError("RD4_NONDETERMINISTIC")
        key=f"{scale}x";hs[key]=digest;receipts[key]=receipt;d["overall"][key]=cell(rows)
        with (output.parent/f"rd4_{key}_ledger.jsonl.gz").open("wb") as raw:
            with gzip.GzipFile(fileobj=raw,mode="wb",mtime=0,filename="") as z:
                for row in rows:z.write(canonical(row)+b"\n")
        lo=0
        for j,n in enumerate(sizes):
            d["folds"][j]["scenarios"][key]=cell(rows[lo:lo+n]);lo+=n
        print("RD4_TRAINING_ONLY",key,json.dumps(d["overall"][key],sort_keys=True,allow_nan=False),flush=True)
    d["ledger_receipt_sha256"]=hashlib.sha256(canonical(hs)).hexdigest()
    try:
        proof=check_economic_gate(d,p,"training")
        decision="PASS_TRAINING_GATE_ONLY_NOT_VALIDATION";why=proof
    except ValueError as exc:decision="REJECT_RD4_TRAINING_NO_RESCUE";why=str(exc)
    report={"candidate":"V98-FWD-E1-RD4","holdout_accessed":False,"promotion_eligible":False,
            "decision":decision,"gate_evidence":why,"ledger_sha256":hs,"independent_oracle_receipts":receipts,"metrics":d}
    output=Path(output).resolve()
    if "v98_independent" not in output.parts:raise ValueError("RD4_NAMESPACE")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print("RD4_DECISION",decision,why)
if __name__=="__main__":
    z=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","output"):z.add_argument("--"+k,type=Path,required=True)
    x=z.parse_args();run(x.prices,x.manifest,x.funding,x.output)
