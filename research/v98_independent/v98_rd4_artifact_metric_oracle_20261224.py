"""Independent artifact-ledger metric oracle for frozen RD4 TRAIN-only output.

Never imports strategy, signal, replay, source or market APIs. Audits exact raw
JSONL hashes, scored dates, five cost metrics, annual fold metrics and reported
strict gate disposition from the immutable complete ledger artifact.
"""
import argparse
import gzip
import hashlib
import json
import math
import statistics
from pathlib import Path
from .v98_dot_epoch_e1_custody_gate_20261224 import check_economic_gate,canonical

A=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")
SCALES=("1x","2x","4x","8x","12x")
N=26304
START=744

def eq(x):
    return x.get("terminal_close_equity",x["equity"])

def independent_cell(rs):
    if len(rs)%24:raise ValueError("METRICS_DAY_COUNT")
    initial=rs[0]["prior_equity"];ending=eq(rs[-1])
    day_ends=[eq(rs[i]) for i in range(23,len(rs),24)]
    day_starts=[initial,*day_ends[:-1]]
    rets=[v/u-1 for u,v in zip(day_starts,day_ends)]
    sorted_rets=sorted(rets);days=len(rets);pos=[v for v in rets if v>0];neg=[v for v in rets if v<0]
    path=[initial]
    for r in rs:path.extend((r["pre"],r["equity"],eq(r)))
    top=initial;drawdowns=[]
    for value in path:
        top=max(top,value);drawdowns.append(1-value/top)
    books=[[abs(r["weights"][a]) for a in A] for r in rs]
    grosses=list(map(math.fsum,books));maxasset=max(max(q) for q in books)
    active=[math.fsum((x/g)**2 for x in q) for g,q in zip(grosses,books) if g>1e-12]
    regime={}
    for reg in ("BULL","BEAR","SIDEWAYS"):
        subset=[r for r in rs if r["regime"]==reg]
        regime[reg]={"hours":len(subset),"return":math.prod(eq(r)/r["prior_equity"] for r in subset)-1}
    return {"hours":len(rs),"calendar_days":days,"positive_days":len(pos),
            "return":ending/initial-1,"compounded_cagr":(ending/initial)**(365.2425/days)-1,
            "max_drawdown":max(drawdowns),"daily_pf":math.fsum(pos)/-math.fsum(neg) if neg else None,
            "daily_payoff":statistics.fmean(pos)/-statistics.fmean(neg) if pos and neg else None,
            "daily_win_rate_including_flat":len(pos)/days,"turnover":math.fsum(r["turnover"] for r in rs),
            "fees":math.fsum(r["pre"]*r["fee_return"] for r in rs),
            "native_funding":math.fsum(r["prior_equity"]*r["funding_return"] for r in rs),
            "p01":sorted_rets[math.ceil(.01*days)-1],"p05":sorted_rets[math.ceil(.05*days)-1],"worst_day":sorted_rets[0],
            "concentration_hhi":statistics.fmean(active) if active else 0.,
            "max_asset_abs_weight":maxasset,"max_gross":max(grosses),"initial_equity":initial,"final_equity":ending,
            "ruin":False,"hard_cap_breaches":sum(g>1+1e-10 or max(q)>.4+1e-10 for g,q in zip(grosses,books)),
            "unaudited_rows":0,"regime_reports":regime}

def eq_metric(got,expected,path):
    if isinstance(got,dict):
        if set(got)!=set(expected):raise ValueError("METRIC_SCHEMA_"+path)
        for k,v in got.items():eq_metric(v,expected[k],path+"/"+k)
    elif type(got) in (float,int):
        if type(expected) not in (float,int) or not math.isfinite(expected) or not math.isclose(got,expected,rel_tol=1e-8,abs_tol=1e-9):
            raise ValueError("METRIC_MISMATCH_"+path)
    elif got!=expected:
        raise ValueError("METRIC_MISMATCH_"+path)

def audit(root):
    root=Path(root).resolve()
    if "v98_independent" not in root.parts:raise ValueError("METRIC_NAMESPACE")
    report=json.loads((root/"rd4-training.json").read_bytes())
    if (report["candidate"]!="V98-FWD-E1-RD4" or report["holdout_accessed"] is not False or
        report["promotion_eligible"] is not False or set(report["ledger_sha256"])!=set(SCALES)):
        raise ValueError("METRIC_SCOPE")
    metrics=report["metrics"]; verified={}
    for k in SCALES:
        ledger=root/f"rd4_{k}_ledger.jsonl.gz"
        h=hashlib.sha256();rows=[]
        with gzip.open(ledger,"rb") as z:
            for line in z:
                h.update(line); r=json.loads(line)
                if r["index"]!=START+len(rows) or r["index"]>=START+N:
                    raise ValueError("METRIC_UNTRUSTED_INDEX")
                if r["regime"] not in ("BULL","BEAR","SIDEWAYS"):raise ValueError("METRIC_REGIME")
                if rows and not math.isclose(r["prior_equity"],rows[-1]["equity"],rel_tol=1e-11):
                    raise ValueError("METRIC_EQUITY_CHAIN")
                if "terminal_close_equity" in r and r["index"]!=START+N-1:
                    raise ValueError("METRIC_TERMINAL_MARK_IN_MIDDLE")
                rows.append(r)
        if len(rows)!=N or h.hexdigest()!=report["ledger_sha256"][k] or "terminal_close_equity" not in rows[-1]:
            raise ValueError("METRIC_LEDGER_HASH_OR_COUNT_"+k)
        got=independent_cell(rows)
        eq_metric(got,metrics["overall"][k],k+"/overall")
        start=0
        for j,count in enumerate((8760,8784,8760)):
            eq_metric(independent_cell(rows[start:start+count]),metrics["folds"][j]["scenarios"][k],k+"/fold"+str(j));start+=count
        verified[k]={"rows":N,"ledger_sha256":h.hexdigest(),"independent_metrics_reconciled":True,
                     "return":got["return"],"daily_pf":got["daily_pf"],"positive_days":got["positive_days"],
                     "max_drawdown":got["max_drawdown"],"fees":got["fees"],"native_funding":got["native_funding"]}
    # The original runner assembled the five scenarios in 1/2/4/8/12 order; JSON saved sort_keys=True.
    # Restore the predeclared iteration order before comparing the first failure label.
    # This is not a change in the economic rejection outcome or metrics.
    metrics["overall"]={k:metrics["overall"][k] for k in SCALES}
    for f in metrics["folds"]:f["scenarios"]={k:f["scenarios"][k] for k in SCALES}
    p=json.loads(Path(__file__).with_name("v98_dot_epoch_e1_custody_protocol_20261224.json").read_bytes())
    try:
        check_economic_gate(metrics,p,"training");decision="PASS_TRAINING_GATE_ONLY_NOT_VALIDATION";why=None
    except ValueError as exc:
        decision="REJECT_RD4_TRAINING_NO_RESCUE";why=str(exc)
    if decision!=report["decision"] or (why is not None and why!=report["gate_evidence"]):
        raise ValueError("METRIC_DISPOSITION_MISMATCH")
    return {"status":"RD4_INDEPENDENT_ARTIFACT_METRIC_ORACLE_PASS_TRAINING_ONLY",
            "holdout_accessed":False,"promotion_eligible":False,"verified":verified,
            "economic_decision":decision,"gate_reason":why}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--output",required=True);a=p.parse_args()
    out=Path(a.output).resolve()
    if "v98_independent" not in out.parts:raise ValueError("METRIC_OUTPUT_SCOPE")
    result=audit(a.root);out.write_bytes(canonical(result)+b"\n");print(json.dumps(result,sort_keys=True,allow_nan=False))
