"""Synthetic extension: distinct marking and execution prices; no market reader."""
import math
from .v98_e1_physical_ledger_synthetic_20261224 import A,SCOPED,vector,positive,weights,risk
def execute(*,scope,pre_equity,prior_units,mark,execution,cost,desired_weights=None,queued_reductions=None):
    if scope!=SCOPED:raise ValueError("SYNTHETIC_ONLY")
    if not math.isfinite(pre_equity) or pre_equity<=0 or not math.isfinite(cost) or not 0<=cost<1:raise ValueError("PHYSICAL_INPUT")
    q0=vector(prior_units);m=positive(mark);x=positive(execution)
    before=weights(q0,m,pre_equity)
    if (desired_weights is None)==(queued_reductions is None):raise ValueError("EXACTLY_ONE_INTENT")
    if desired_weights is not None:
        t=vector(desired_weights)
        if risk(t)["hard_breach"]:raise ValueError("TARGET_CAP")
        # Dollar fixed point over post-mark equity, including immediate mark-to-fill PnL.
        bound=math.fsum(abs(t[a])*(abs(1-x[a]/m[a])+cost*x[a]/m[a]) for a in A)
        if bound>=.5:raise ValueError("UNSUPPORTED_CONTRACTION")
        def q(e):return {a:t[a]*e/m[a] for a in A}
        def mapped(e):
            units=q(e);return pre_equity+math.fsum((units[a]-q0[a])*(m[a]-x[a])-cost*abs(units[a]-q0[a])*x[a] for a in A)
        e=pre_equity
        for _ in range(128):
            new=mapped(e)
            if abs(new-e)<=1e-13*max(1.,abs(e)):e=new;break
            e=new
        if e<=0 or abs(mapped(e)-e)>1e-9*max(1.,abs(e)):raise ValueError("SELF_FINANCING_ROOT")
        q1=q(e);kind="STRATEGIC"
    else:
        reductions=vector(queued_reductions)
        if any(not 0<=v<=1 for v in reductions.values()):raise ValueError("QUEUE_RANGE")
        q1={a:q0[a]*(1-reductions[a]) for a in A};kind="QUEUED_REDUCTION"
    fills={a:q1[a]-q0[a] for a in A};notional={a:abs(fills[a])*x[a] for a in A}
    immediate=math.fsum(fills[a]*(m[a]-x[a]) for a in A);fee=cost*math.fsum(notional.values())
    ending=pre_equity+immediate-fee;after=weights(q1,m,ending)
    errors=[]
    if risk(before)["hard_breach"]:errors.append("PREMARK_HARD_CAP")
    if risk(after)["hard_breach"]:errors.append("POSTMARK_HARD_CAP")
    if desired_weights is not None and any(not math.isclose(after[a],desired_weights[a],rel_tol=1e-10,abs_tol=1e-10) for a in A):raise ValueError("WEIGHT_RECONCILIATION")
    return {"scope":SCOPED,"kind":kind,"pre_equity":pre_equity,"post_equity":ending,"prior_units":q0,"post_units":q1,
            "marked_prices":m,"execution_prices":x,"fills":fills,"fill_notional":notional,"fee":fee,"mark_to_fill_pnl":immediate,
            "pre_risk":risk(before),"post_risk":risk(after),"failures":errors,"eligible_for_candidate":False}
def completed_volume_attestation(receipt,quote_volume,completed):
    if receipt.get("scope")!=SCOPED or completed is not True:raise ValueError("VOLUME_NOT_COMPLETED")
    v=vector(quote_volume)
    if any(x<0 for x in v.values()):raise ValueError("NEGATIVE_VOLUME")
    denied=[a for a in A if v[a]==0 and abs(receipt["fills"][a])>1e-12]
    return {"scope":SCOPED,"zero_volume_fill_assets":denied,"fails_fill_evidence":bool(denied),
            "same_open_signal_allowed":False,"positive_volume_proves_fill":False,"eligible_for_candidate":False}
