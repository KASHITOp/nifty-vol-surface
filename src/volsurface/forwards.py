"""Forward per expiry.

Pre-A (D-05): the listed future where one exists, else parity, else spot carry.
A3 (D-23): put-call-parity forward for ALL expiries from liquid pairs; fewer than
st.min_pairs pairs -> the listed future (monthlies) or no forward (INSUFFICIENT_DATA).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from volsurface.config import DAYS_PER_YEAR, PRE_A, RISK_FREE_RATE, TICK, Settings


@dataclass(frozen=True)
class Forward:
    expiry: pd.Timestamp
    T: float
    F: float  # NaN when method == "none"
    method: str  # future | parity | spot_carry | none
    source_rows: str  # ';'-joined row_ids the forward was computed from
    n_pairs: int = 0
    spread_bp: float = math.nan  # (max - min) of the per-strike F_i, bp of F
    basis_bp: float = math.nan  # listed future - parity F, bp (diagnostic only)
    reason: str = ""


def year_frac(trade_date: pd.Timestamp, expiry: pd.Timestamp) -> float:
    """D-08: ACT/365 from 15:30 IST on trade date to 15:30 IST on expiry, so whole days / 365."""
    return float((expiry - trade_date).days) / DAYS_PER_YEAR


def liquid_pair_rows(opts: pd.DataFrame, st: Settings) -> pd.DataFrame:
    """Rows eligible for parity pairs. Pre-A: traded, close >= floor, settle == close.
    A3: the A1 row rule (traded, OI >= min_oi, close > 0, settle == close); never the
    no-arbitrage bounds check, which needs the forward (circular)."""
    same = (opts["settle"] - opts["close"]).abs() <= TICK / 2
    if not st.a3_parity_all:
        return opts[(opts["volume"] > 0) & (opts["close"] >= st.min_price_ticks * TICK) & same]
    oi_ok = opts["oi"] >= st.min_oi if st.a1_liquidity else True
    return opts[(opts["volume"] > 0) & oi_ok & (opts["close"] > 0) & same]


def parity_forward(
    opts: pd.DataFrame, T: float, r: float, st: Settings = PRE_A
) -> tuple[float, list[str], int, float] | None:
    """Median of F_i = K_i + e^{rT}(C_i - P_i) over the st.parity_strikes liquid strikes with
    the smallest |C - P|. Returns (F, row_ids, n_pairs, spread_bp) or None if no pair."""
    ok = liquid_pair_rows(opts, st)
    c = ok[ok["option_type"] == "CE"].set_index("strike")
    p = ok[ok["option_type"] == "PE"].set_index("strike")
    both = c.index.intersection(p.index)
    if len(both) == 0:
        return None
    diff = (c.loc[both, "close"] - p.loc[both, "close"]).astype(float)
    kind = "stable" if st.a3_parity_all else "quicksort"  # pre-A order kept bit-identical
    near = diff.abs().sort_values(kind=kind).index[: st.parity_strikes]
    fk = np.asarray(near, dtype=float) + math.exp(r * T) * diff.loc[near].to_numpy()
    rows = [*c.loc[near, "row_id"].astype(str), *p.loc[near, "row_id"].astype(str)]
    F = float(np.median(fk))
    return F, rows, len(near), float((fk.max() - fk.min()) / F * 1e4)


def forwards_for_day(
    day: pd.DataFrame, r: float = RISK_FREE_RATE, st: Settings = PRE_A
) -> dict[pd.Timestamp, Forward]:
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
        has_fut = len(fut) == 1 and float(fut["settle"].iloc[0]) > 0
        opts = g[g["instrument"] == "OPT"]
        if not st.a3_parity_all:
            if has_fut:
                out[exp] = Forward(
                    exp, T, float(fut["settle"].iloc[0]), "future", str(fut["row_id"].iloc[0])
                )
                continue
            pf = parity_forward(opts, T, r, st)
            if pf is not None:
                out[exp] = Forward(exp, T, pf[0], "parity", ";".join(pf[1]), pf[2], pf[3])
            else:
                s = g.iloc[0]
                out[exp] = Forward(
                    exp, T, float(s["spot"]) * math.exp(r * T), "spot_carry", str(s["row_id"])
                )
            continue
        pf = parity_forward(opts, T, r, st)
        n = pf[2] if pf else 0
        if pf is not None and n >= st.min_pairs:
            basis = (float(fut["settle"].iloc[0]) / pf[0] - 1) * 1e4 if has_fut else math.nan
            out[exp] = Forward(exp, T, pf[0], "parity", ";".join(pf[1]), n, pf[3], basis)
        elif has_fut:
            out[exp] = Forward(
                exp,
                T,
                float(fut["settle"].iloc[0]),
                "future",
                str(fut["row_id"].iloc[0]),
                n,
                reason=f"parity: {n} liquid pairs < {st.min_pairs}; listed future used",
            )
        else:
            out[exp] = Forward(
                exp,
                T,
                math.nan,
                "none",
                "",
                n,
                reason=f"forward: {n} liquid pairs < {st.min_pairs} and no listed future",
            )
    return out
