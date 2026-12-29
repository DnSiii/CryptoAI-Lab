"""Fail-closed input admission for a review-only V99 composite candidate.

No market-data acquisition, strategy scoring or live execution. Refuses an
invalid synthetic/research result rather than silently inventing continuity.
"""
from __future__ import annotations

import math
import numbers
import numpy as np
import pandas as pd


class CompositeAdmissionError(ValueError):
    """Composite evidence is not eligible for an equity/report calculation."""


def admit_composite_inputs(parent, satellite, target, rebalance_hours, transfer_cost):
    if isinstance(rebalance_hours, (bool, np.bool_)) or not isinstance(rebalance_hours, numbers.Integral) or rebalance_hours <= 0:
        raise CompositeAdmissionError("rebalance hours must be a positive integer")
    if isinstance(transfer_cost, (bool, np.bool_)) or not isinstance(transfer_cost, numbers.Real) or not math.isfinite(transfer_cost) or not (0 <= transfer_cost < 0.5):
        raise CompositeAdmissionError("transfer cost per side must be finite and in [0, 0.5)")
    if not isinstance(target, pd.Series):
        raise CompositeAdmissionError("target satellite weights must be a Series")
    if not all(isinstance(x.equity, pd.Series) for x in (parent, satellite)):
        raise CompositeAdmissionError("sleeve equity must be a Series")
    idx = parent.equity.index
    if not isinstance(idx, pd.DatetimeIndex) or len(idx) < 1 or idx.tz is None or not idx.is_unique or not idx.is_monotonic_increasing or idx.hasnans:
        raise CompositeAdmissionError("nonempty unique ascending timezone-aware timestamp index required")
    if len(idx) > 1 and not (idx[1:] - idx[:-1] == pd.Timedelta(hours=1)).all():
        raise CompositeAdmissionError("hourly continuity incomplete")
    # Never inner-join and drop missing rows. Index identity includes exact timestamps and timezone.
    for label, result in (("parent", parent), ("satellite", satellite)):
        if not result.equity.index.equals(idx):
            raise CompositeAdmissionError(f"{label} equity timestamps do not match")
        if not pd.api.types.is_float_dtype(result.equity.dtype) and not pd.api.types.is_integer_dtype(result.equity.dtype):
            raise CompositeAdmissionError(f"{label} equity must be real numeric")
        values = result.equity.to_numpy(dtype=float)
        if not np.isfinite(values).all() or np.any(values <= 0):
            raise CompositeAdmissionError(f"{label} equity nonfinite, zero or negative; ruin requires separate review")
        with np.errstate(over="ignore",divide="ignore",invalid="ignore"):
            ratios = values[1:] / values[:-1]
        if not np.isfinite(ratios).all():
            raise CompositeAdmissionError(f"{label} equity return overflow")
        positions = result.positions
        if not isinstance(positions, pd.DataFrame) or not positions.index.equals(idx) or not positions.columns.is_unique:
            raise CompositeAdmissionError(f"{label} positions missing, duplicated or misaligned")
        if not all(pd.api.types.is_float_dtype(dt) or pd.api.types.is_integer_dtype(dt) for dt in positions.dtypes):
            raise CompositeAdmissionError(f"{label} positions must be real numeric")
        if not np.isfinite(positions.to_numpy(dtype=float)).all():
            raise CompositeAdmissionError(f"{label} positions nonfinite")
    if not target.index.equals(idx):
        raise CompositeAdmissionError("target timestamps do not match")
    if not pd.api.types.is_float_dtype(target.dtype) and not pd.api.types.is_integer_dtype(target.dtype):
        raise CompositeAdmissionError("target weights must be real numeric")
    weights = target.to_numpy(dtype=float)
    if not np.isfinite(weights).all() or not ((weights >= 0) & (weights <= 1)).all():
        raise CompositeAdmissionError("target weights outside finite [0, 1]")
    # A frozen parent or satellite may not have a self-consistent zero equity
    # path; importing any ruin is deliberately blocked until a separately
    # reviewed insolvency policy exists. Do not revive a ruined sleeve or
    # infer valid results from a Python ffill.


def admit_v99_market_axes(data):
    """Reject mismatched labels before the positional V99 sleeve replay.

    Canonical loading is expected to align every panel, but the replay accepts
    FuturesData from other callers too. Membership masks may contain NaNs;
    this guard concerns axis identity only, not data-source validity.
    """
    close = data.close
    if not isinstance(close, pd.DataFrame):
        raise CompositeAdmissionError("V99 close panel must be a DataFrame")
    idx, cols = close.index, close.columns
    if (not isinstance(idx, pd.DatetimeIndex) or len(idx) < 1 or idx.tz is None
            or idx.hasnans or not idx.is_unique or not idx.is_monotonic_increasing):
        raise CompositeAdmissionError("V99 market timestamps must be unique ascending timezone-aware hours")
    if len(idx) > 1 and not (idx[1:] - idx[:-1] == pd.Timedelta(hours=1)).all():
        raise CompositeAdmissionError("V99 market hourly continuity incomplete")
    if not cols.is_unique or not len(cols) or tuple(cols) != tuple(data.symbols):
        raise CompositeAdmissionError("V99 close columns do not match ordered symbols")
    panels = [("open", data.frames.get("open")), ("high", data.frames.get("high")),
              ("low", data.frames.get("low")), ("funding", data.funding)]
    for label, panel in panels:
        if (not isinstance(panel, pd.DataFrame) or not panel.index.equals(idx)
                or not panel.columns.equals(cols)):
            raise CompositeAdmissionError(f"V99 {label} axes do not match close panel")
