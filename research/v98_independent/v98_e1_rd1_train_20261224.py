"""RD1 preregistered new V98 signed seven-slot TRAIN-only research candidate."""
import argparse,hashlib,json,math,statistics
from pathlib import Path
from .v98_phase243_training_reader import load,START_MS
from .v98_c27_independent_continuation_audit_20261224 import PIN_PRICE,PIN_FUND
from .v98_dot_epoch_e1_custody_gate_20261224 import check_economic_gate,canonical

ASSETS=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCALES=(1,2,4,8,12)
START=744  # Dec-2022 unscored; first Jan-2023 00:00 UTC
N=27048
BUDGETS=(.35,.25,.25,.15)
FEE=.0007
def sign(x):return (x>0)-(x<0)
def trim(w):
    d={a:sign(w[a])*min(abs(w[a]),.30) for a in ASSETS}
    g=sum(abs(v) for v in d.values())
    return {a:v*(.85/g if g>.85 else 1.) for a,v in d.items()}
def queue(w):
    d=trim(w)
    return {a:0. if abs(w[a])<1e-12 else max(0.,min(1.,1-abs(d[a])/abs(w[a]))) for a in ASSETS}
def sleeve_targets(bars,i,prior_eq,prior_peak):
    if i<168: raise ValueError("RD1_WARMUP")
    hist={a:[v[3] for v in bars[a][i-168:i]] for a in ASSETS}
    vols={};ret48={};growth={};opportunity={};stress={}
    for a,p in hist.items():
        def ret(n):return math.log(p[-1]/p[-n-1])
        hourly=[math.log(p[j]/p[j-1]) for j in range(len(p)-48,len(p))]
        vol=max(1e-4,math.sqrt(sum(x*x for x in hourly)/48));vols[a]=vol
        r24,r120,r48,r6,r1=(ret(k) for k in (24,120,48,6,1));ret48[a]=r48
        growth[a]=r120/vol if sign(r24)==sign(r120) else 0.
        prior=p[-25:-1];q=[v[4] for v in bars[a][i-25:i]]
        high,lo=max(prior),min(prior)
        opportunity[a]=0.
        if q[-1]>1.25*statistics.median(q[:-1]):
            if p[-1]>high: opportunity[a]=math.log(p[-1]/high)/vol
            elif p[-1]<lo: opportunity[a]=math.log(p[-1]/lo)/vol
        stress[a]=-r6/(vol*math.sqrt(6)) if abs(r6)>2.5*vol*math.sqrt(6) and sign(r1)==-sign(r6) else 0.
    order=sorted(ASSETS,key=lambda a:(ret48[a],a))
    relative={a:0. for a in ASSETS}
    if ret48[order[-1]]-ret48[order[0]]>.01:
        relative[order[-1]]=1.;relative[order[0]]=-1.
    regime=regime_at(bars,i)
    multipliers=(.6,.6,1.,1.) if regime=="SIDEWAYS" else (1.,1.,.7,.7)
    result={a:0. for a in ASSETS}
    for j,s in enumerate((growth,opportunity,relative,stress)):
        w={a:s[a] if j==2 else s[a]/vols[a] for a in ASSETS}
        norm=sum(abs(v) for v in w.values())
        if norm>0:
            for a in ASSETS:result[a]+=BUDGETS[j]*multipliers[j]*w[a]/norm
    dd=1-prior_eq/prior_peak
    multiplier=0. if dd>=.30 else (.5 if dd>=.20 else 1.)
    return trim({a:multiplier*v for a,v in result.items()})
def regime_at(bars,i):
    mean=sum(bars[a][i-1][3]/bars[a][i-168][3]-1 for a in ASSETS)/4
    return "BULL" if mean>.02 else ("BEAR" if mean<-.02 else "SIDEWAYS")
def replay(bars,rates,scale):
    eq=peak=10000.;w={a:0. for a in ASSETS};q={a:0. for a in ASSETS};rows=[]
    for i in range(START,N):
        prior_eq=eq;prior_peak=peak
        change={a:bars[a][i][0]/bars[a][i-1][0]-1 for a in ASSETS}
        gross=sum(w[a]*change[a] for a in ASSETS)
        funding=sum(-w[a]*rates[a].get(i,0.) for a in ASSETS)
        factor=1+gross+funding
        if not math.isfinite(factor) or factor<=0:raise ValueError("RD1_RUIN_MARK")
        marked={a:w[a]*(1+change[a])/factor for a in ASSETS}
        if i%24==0:
            target=sleeve_targets(bars,i,prior_eq,prior_peak);kind="strategic"
        else:
            target={a:marked[a]*(1-q[a]) for a in ASSETS};kind="safety" if any(q.values()) else "hold"
        turn=sum(abs(target[a]-marked[a]) for a in ASSETS);fee=turn*FEE*scale
        if fee>=1 or not math.isfinite(fee):raise ValueError("RD1_RUIN_COST")
        pre=eq*factor;eq=pre*(1-fee);peak=max(peak,pre,eq)
        q=queue(target);w=dict(target)
        rows.append({"index":i,"equity":eq,"pre":pre,"gross_return":gross,"funding_return":funding,
                     "turnover":turn,"fee_return":fee,"marked":marked,"weights":w,"queue":dict(q),
                     "kind":kind,"regime":regime_at(bars,i),"prior_equity":prior_eq})
    final_factor=1+sum(w[a]*(bars[a][-1][3]/bars[a][-1][0]-1) for a in ASSETS)
    if not math.isfinite(final_factor) or final_factor<=0:raise ValueError("RD1_RUIN_FINAL")
    rows[-1]["terminal_close_equity"]=eq*final_factor
    return rows
def audit(bars,rates,scale,rows):
    """Separate arithmetic over published row fields, price/funding and prior book."""
    def near(a,b):
        if not math.isfinite(a) or not math.isfinite(b) or not math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-11):
            raise ValueError("RD1_LEDGER_AUDIT")
    pos={a:0. for a in ASSETS};pending={a:0. for a in ASSETS};balance=10000.
    if len(rows)!=N-START:raise ValueError("RD1_LEDGER_LENGTH")
    for t,r in enumerate(rows):
        i=START+t
        if r["index"]!=i:raise ValueError("RD1_CLOCK")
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
            if i%24:near(after,mark*(1-pending[a]))
        kind="strategic" if i%24==0 else ("safety" if any(pending.values()) else "hold")
        if r["kind"]!=kind:raise ValueError("RD1_ORDER_CLOCK")
        near(turnover,r["turnover"]);fee=turnover*.0007*scale;near(fee,r["fee_return"])
        balance=before*(1-fee);near(balance,r["equity"])
        pos=dict(r["weights"]); clipped={a:min(abs(pos[a]),.30) for a in ASSETS}
        gross_cap=sum(clipped.values())
        pending={a:0. if abs(pos[a])<1e-12 else max(0.,min(1.,1-clipped[a]*(.85/gross_cap if gross_cap>.85 else 1.)/abs(pos[a]))) for a in ASSETS}
        for a in ASSETS:near(pending[a],r["queue"][a])
        # Independently recalculate causal regime using 168 completed closes.
        z=sum(bars[a][i-1][3]/bars[a][i-168][3]-1 for a in ASSETS)*.25
        if r["regime"]!=("BULL" if z>.02 else ("BEAR" if z<-.02 else "SIDEWAYS")):raise ValueError("RD1_REGIME_CLOCK")
    terminal=balance*(1+sum(pos[a]*(bars[a][-1][3]/bars[a][-1][0]-1) for a in ASSETS))
    near(terminal,rows[-1]["terminal_close_equity"])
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
    if len(daily)*24!=len(rows):raise ValueError("RD1_DAY_LENGTH")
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
    if data["hours"]!=N or data["holdout_accessed"] is not False or data["price_manifest_sha256"]!=PIN_PRICE or data["funding_manifest_sha256"]!=PIN_FUND:raise ValueError("RD1_UNPINNED_SOURCE")
    bars=data["bars"];rates={a:{(t-START_MS)//3600000:v for t,v in data["funding"][a].items()} for a in ASSETS}
    p=json.loads(Path(__file__).with_name("v98_dot_epoch_e1_custody_protocol_20261224.json").read_text());train=p["clean_training"]
    d={"stage":"training","start_utc":train["score_start_utc"],"end_utc":train["end_utc"],"no_fitting_or_retune":True,
       "deterministic_ledger_replay":True,"native_source_reconciled":True,"independent_audit":True,"overall":{},"folds":[],
       "native_source_receipt_sha256":hashlib.sha256((PIN_PRICE+PIN_FUND).encode()).hexdigest(),
       "price_manifest_sha256":PIN_PRICE,"funding_manifest_sha256":PIN_FUND}
    sizes=(8760,8784,8760);d["folds"]=[{"start_utc":f[0],"end_utc":f[1],"scenarios":{}} for f in train["folds"]]
    hs={}
    for scale in SCALES:
        rows=replay(bars,rates,scale);audit(bars,rates,scale,rows);digest=digest_rows(rows)
        again=replay(bars,rates,scale)
        if digest_rows(again)!=digest:raise ValueError("RD1_NONDETERMINISTIC")
        key=f"{scale}x";hs[key]=digest;d["overall"][key]=cell(rows)
        lo=0
        for j,n in enumerate(sizes):
            d["folds"][j]["scenarios"][key]=cell(rows[lo:lo+n]);lo+=n
        print("RD1_TRAINING_ONLY",key,json.dumps(d["overall"][key],sort_keys=True,allow_nan=False),flush=True)
    d["ledger_receipt_sha256"]=hashlib.sha256(canonical(hs)).hexdigest()
    try:
        proof=check_economic_gate(d,p,"training")
        decision="PASS_TRAINING_GATE_ONLY_NOT_VALIDATION";why=proof
    except ValueError as exc:decision="REJECT_RD1_TRAINING_NO_RESCUE";why=str(exc)
    report={"candidate":"V98-FWD-E1-RD1","holdout_accessed":False,"promotion_eligible":False,
            "decision":decision,"gate_evidence":why,"ledger_sha256":hs,"metrics":d}
    output=Path(output).resolve()
    if "v98_independent" not in output.parts:raise ValueError("RD1_NAMESPACE")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print("RD1_DECISION",decision,why)
if __name__=="__main__":
    z=argparse.ArgumentParser()
    for k in ("prices","manifest","funding","output"):z.add_argument("--"+k,type=Path,required=True)
    x=z.parse_args();run(x.prices,x.manifest,x.funding,x.output)
