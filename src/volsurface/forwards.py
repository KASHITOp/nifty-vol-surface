"""Forward per expiry: the matching NIFTY future, else put-call-parity implied (D-05)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from volsurface.config import DAYS_PER_YEAR, MIN_PRICE_TICKS, RISK_FREE_RATE, TICK

PARITY_STRIKES = 5


@dataclass(frozen=True)
class Forward:
    expiry: pd.Timestamp
    T: float
    F: float
    method: str  # future | parity | spot_carry
    source_rows: str  # ';'-joined row_ids the forward was computed from


def year_frac(trade_date: pd.Timestamp, expiry: pd.Timestamp) -> float:
    """D-08: ACT/365 from 15:30 IST on trade date to 15:30 IST on expiry, so whole days / 365."""
    return float((expiry - trade_date).days) / DAYS_PER_YEAR


def parity_forward(opts: pd.DataFrame, T: float, r: float) -> tuple[float, list[str]] | None:
    """Median of K + e^{rT}(C - P) on close prices, over the PARITY_STRIKES strikes with the
    smallest |C - P| among liquid strikes whose settle equals close."""
    floor = MIN_PRICE_TICKS * TICK
    ok = opts[
        (opts["volume"] > 0)
        & (opts["close"] >= floor)
        & ((opts["settle"] - opts["close"]).abs() <= TICK / 2)
    ]
    c = ok[ok["option_type"] == "CE"].set_index("strike")
    p = ok[ok["option_type"] == "PE"].set_index("strike")
    both = c.index.intersection(p.index)
    if len(both) == 0:
        return None
    diff = (c.loc[both, "close"] - p.loc[both, "close"]).astype(float)
    near = diff.abs().sort_values().index[:PARITY_STRIKES]
    fk = np.asarray(near, dtype=float) + math.exp(r * T) * diff.loc[near].to_numpy()
    rows = [*c.loc[near, "row_id"].astype(str), *p.loc[near, "row_id"].astype(str)]
    return float(np.median(fk)), rows


def forwards_for_day(day: pd.DataFrame, r: float = RISK_FREE_RATE) -> dict[pd.Timestamp, Forward]:
    """One Forward per live expiry (T > 0) in a single trade date's rows."""
    (td,) = day["trade_date"].unique()
    td = pd.Timestamp(td)
    out: dict[pd.Timestamp, Forward] = {}
    for expiry, g in day.groupby("expiry"):
        exp = pd.Timestamp(expiry)  # type: ignore[arg-type]
        T = year_frac(td, exp)
        if T <= 0:
            continue
        fut = g[g["instrument"] == "FUT"]
        if len(fut) == 1 and float(fut["settle"].iloc[0]) > 0:
            out[exp] = Forward(
                exp, T, float(fut["settle"].iloc[0]), "future", str(fut["row_id"].iloc[0])
            )
            continue
        opts = g[g["instrument"] == "OPT"]
        pf = parity_forward(opts, T, r)
        if pf is not None:
            out[exp] = Forward(exp, T, pf[0], "parity", ";".join(pf[1]))
        else:
            s = g.iloc[0]
            out[exp] = Forward(
                exp, T, float(s["spot"]) * math.exp(r * T), "spot_carry", str(s["row_id"])
            )
    return out
