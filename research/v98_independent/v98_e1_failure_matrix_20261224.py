"""Non-promoting diagnostic: list every independent economic constraint failure.

Input is exact independently verified TRAIN-only report artifact, not market data.
The canonical custody gate remains the sole admission authority.
"""
from pathlib import Path
import argparse,json,math
S=("1x","2x","4x","8x","12x")
def rows(report):
    if report["holdout_accessed"] is not False or report["promotion_eligible"] is not False or report["metrics"]["stage"]!="training":
        raise ValueError("TRAIN_SCOPE_REQUIRED")
    m=report["metrics"];out=[]
    cells=[("overall",m["overall"])]+[(f["start_utc"][:10]+".."+f["end_utc"][:10],f["scenarios"]) for f in m["folds"]]
    for label,scenarios in cells:
        if set(scenarios)!=set(S):raise ValueError("COST_COVERAGE")
        for k in S:
            x=scenarios[k];alltime=label=="overall";failure=[]
            def constraint(name,ok):
                if not ok:failure.append(name)
            if alltime or k in S[:3]:constraint("POSITIVE_NET_RETURN",x["return"]>0)
            constraint("MAX_DRAWDOWN_35_PERCENT",0<=x["max_drawdown"]<=.35)
            constraint("GROSS_CAP",0<=x["max_gross"]<=1+1e-10)
            constraint("ASSET_CAP",0<=x["max_asset_abs_weight"]<=.4+1e-10)
            constraint("NO_RUIN",x["ruin"] is False)
            constraint("NO_BREACH_OR_UNAUDITED_ROWS",x["hard_cap_breaches"]==0 and x["unaudited_rows"]==0)
            if alltime:constraint("NONZERO_TURNOVER",x["turnover"]>1e-12)
            if k=="1x":
                constraint("BASE_PF",x["daily_pf"] is not None and x["daily_pf"]>(1.02 if alltime else 1.))
                constraint("BASE_MAJORITY_CALENDAR_DAYS",x["positive_days"]*2>x["calendar_days"])
            if k in ("2x","4x"):constraint("STRESSED_PF",x["daily_pf"] is not None and x["daily_pf"]>1.)
            if alltime and k=="4x":
                for name,r in x["regime_reports"].items():
                    constraint("REGIME_"+name+"_COVERAGE",r["hours"]>=168)
                    constraint("REGIME_"+name+"_POSITIVE",r["return"]>0)
            out.append({"period":label,"scale":k,"net_return":x["return"],"max_drawdown":x["max_drawdown"],"pf":x["daily_pf"],"positive_days":x["positive_days"],"calendar_days":x["calendar_days"],"failures":failure})
    return {"candidate":report["candidate"],"canonical_decision":report["decision"],"diagnostic_only":True,
            "promotion_eligible":False,"holdout_accessed":False,"cells":out,"economic_failure_count":sum(len(r["failures"]) for r in out)}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--report",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    if "v98_independent" not in a.report.resolve().parts or "v98_independent" not in a.out.resolve().parts:raise ValueError("DIAGNOSTIC_NAMESPACE")
    d=rows(json.loads(a.report.read_bytes()));a.out.write_text(json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d,sort_keys=True,allow_nan=False))
