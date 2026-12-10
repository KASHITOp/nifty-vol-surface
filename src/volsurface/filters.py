"""Liquidity filters (D-06). Rows are flagged, never deleted."""

from __future__ import annotations

import numpy as np
import pandas as pd

from volsurface.config import MIN_PRICE_TICKS, OPTION_PRICE, TICK, WING_SIGMA_REF, WING_Z_MAX
from volsurface.forwards import Forward


def apply_liquidity_filters(opts: pd.DataFrame, fwds: dict[pd.Timestamp, Forward]) -> pd.DataFrame:
    """Add F, T, k and flag columns to option rows; `excluded` = any flag set.

    flag_zero_volume: no contracts traded.
    flag_below_floor: close below MIN_PRICE_TICKS ticks.
    flag_theoretical_settle: settle differs from close (NSE settled at a theoretical price).
    flag_far_wing:    |k| / (WING_SIGMA_REF * sqrt(T)) > WING_Z_MAX, with k = ln(K/F).
    flag_no_forward:  expiry has no live forward (expired today).
    """
    out = opts.copy()
    exp = out["expiry"]
    out["F"] = exp.map({e: f.F for e, f in fwds.items()}).astype(float)
    out["T"] = exp.map({e: f.T for e, f in fwds.items()}).astype(float)
    out["forward_method"] = exp.map({e: f.method for e, f in fwds.items()}).astype("string")
    out["forward_rows"] = exp.map({e: f.source_rows for e, f in fwds.items()}).astype("string")
    out["k"] = np.log(out["strike"] / out["F"])
    out["flag_no_forward"] = out["F"].isna()
    out["flag_zero_volume"] = out["volume"] <= 0
    out["flag_below_floor"] = out[OPTION_PRICE] < MIN_PRICE_TICKS * TICK - 1e-12
    out["flag_theoretical_settle"] = (out["settle"] - out["close"]).abs() > TICK / 2
    z = out["k"].abs() / (WING_SIGMA_REF * np.sqrt(out["T"]))
    out["flag_far_wing"] = (z > WING_Z_MAX).fillna(False)
    flags = [
        "flag_no_forward",
        "flag_zero_volume",
        "flag_below_floor",
        "flag_theoretical_settle",
        "flag_far_wing",
    ]
    out["excluded"] = out[flags].any(axis=1)
    return out
