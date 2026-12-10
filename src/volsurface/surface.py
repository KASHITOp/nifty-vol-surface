"""Build one trade date's surface: forwards -> filters -> IV -> SVI per expiry -> arbitrage."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from volsurface import black76
from volsurface.analytics import add_greeks, mispricing, smile_metrics
from volsurface.arbitrage import Violation, butterfly_violations, calendar_violations, check_grid
from volsurface.config import RISK_FREE_RATE
from volsurface.filters import apply_liquidity_filters
from volsurface.forwards import forwards_for_day
from volsurface.smile import add_iv, cp_gap, parity_residuals
from volsurface.svi import SVIFit, fit_svi

MIN_POINTS = 5
VEGA_WEIGHT_FLOOR = 0.05
BUTTERFLY_MARGIN = 0.25  # check g(k) on the data range extended by 25% of its span each side


@dataclass
class Slice:
    expiry: pd.Timestamp
    T: float
    F: float
    forward_method: str
    forward_rows: str
    fit: SVIFit | None
    k_min: float
    k_max: float
    row_ids: list[str]
    status: str  # fitted | insufficient_data | no_market_forward

    def provenance(self) -> dict[str, Any]:
        return {"row_ids": self.row_ids, "forward_rows": self.forward_rows.split(";")}


@dataclass
class Surface:
    trade_date: pd.Timestamp
    available_at: pd.Timestamp
    source_files: list[str]
    quotes: pd.DataFrame
    slices: list[Slice]
    violations: list[tuple[pd.Timestamp | None, Violation]] = field(default_factory=list)
    parity: pd.DataFrame = field(default_factory=pd.DataFrame)
    mispricing: pd.DataFrame = field(default_factory=pd.DataFrame)
    term: pd.DataFrame = field(default_factory=pd.DataFrame)
    cp_gap: pd.DataFrame = field(default_factory=pd.DataFrame)
    r: float = RISK_FREE_RATE

    def fitted(self) -> list[Slice]:
        return [s for s in self.slices if s.fit is not None]


def fit_weights(q: pd.DataFrame, r: float) -> np.ndarray:
    """D-13: Black-76 vega at the market IV, normalised to max 1, floored at 0.05."""
    v = black76.greeks(q["F"], q["strike"], q["T"], r, q["iv"], q["option_type"] == "CE")["vega"]
    v = v / v.max()
    return np.maximum(v, VEGA_WEIGHT_FLOOR)


def build_surface(day: pd.DataFrame, r: float = RISK_FREE_RATE) -> Surface:
    if day["trade_date"].nunique() != 1:
        raise ValueError("build_surface takes exactly one trade date")
    fwds = forwards_for_day(day, r)
    opts = day[day["instrument"] == "OPT"]
    q = add_iv(apply_liquidity_filters(opts, fwds), r)
    q["w"] = q["iv"] ** 2 * q["T"]
    q["svi_iv"] = np.nan

    slices: list[Slice] = []
    for exp, fw in sorted(fwds.items()):
        g = q[(q["expiry"] == exp) & q["use_in_fit"]].sort_values("k")
        sl = Slice(
            exp,
            fw.T,
            fw.F,
            fw.method,
            fw.source_rows,
            None,
            np.nan,
            np.nan,
            g["row_id"].astype(str).tolist(),
            "insufficient_data",
        )
        slices.append(sl)
        if fw.method == "spot_carry":  # D-18: no market forward, so no fit
            sl.status = "no_market_forward"
            continue
        if len(g) < MIN_POINTS:
            continue
        fit = fit_svi(g["k"].to_numpy(), g["w"].to_numpy(), fit_weights(g, r))
        sl.fit, sl.status = fit, "fitted"
        sl.k_min, sl.k_max = float(g["k"].min()), float(g["k"].max())
        on = q["expiry"] == exp
        q.loc[on, "svi_iv"] = fit.params.iv(q.loc[on, "k"].to_numpy(), fw.T)

    surf = Surface(
        trade_date=pd.Timestamp(day["trade_date"].iloc[0]),
        available_at=pd.Timestamp(day["available_at"].max()),
        source_files=sorted(day["source_file"].unique().tolist()),
        quotes=q,
        slices=slices,
        parity=parity_residuals(q, r),
        cp_gap=cp_gap(q),
        r=r,
    )
    check_arbitrage(surf)
    surf.quotes = add_greeks(q, r)
    surf.mispricing = mispricing(surf.quotes)
    surf.term = term_structure(surf)
    return surf


def term_structure(surf: Surface) -> pd.DataFrame:
    rows = []
    for s in surf.fitted():
        assert s.fit is not None
        span = s.k_max - s.k_min
        m = smile_metrics(s.fit.params, s.T, s.k_min - span, s.k_max + span)
        rows.append(
            {
                "expiry": s.expiry,
                "T": s.T,
                "F": s.F,
                "forward_method": s.forward_method,
                "n": s.fit.n,
                "rmse_vol": s.fit.rmse_sqrtw / np.sqrt(s.T),
                **m,
                **s.fit.params.as_dict(),
            }
        )
    return pd.DataFrame(rows)


def check_arbitrage(surf: Surface) -> None:
    """D-14: butterfly on each slice's data range +-25%; calendar between consecutive fitted
    expiries on the overlap of their data ranges (where both fits are supported by quotes)."""
    fitted = surf.fitted()
    for s in fitted:
        assert s.fit is not None
        span = s.k_max - s.k_min
        k = check_grid(s.k_min - BUTTERFLY_MARGIN * span, s.k_max + BUTTERFLY_MARGIN * span)
        surf.violations += [
            (s.expiry, v) for v in butterfly_violations(s.fit.params, k, str(s.expiry.date()))
        ]
    for near, far in itertools.pairwise(fitted):
        assert near.fit is not None and far.fit is not None
        lo, hi = max(near.k_min, far.k_min), min(near.k_max, far.k_max)
        if hi <= lo:
            continue
        label = f"{near.expiry.date()}->{far.expiry.date()}"
        surf.violations += [
            (far.expiry, v)
            for v in calendar_violations(near.fit.params, far.fit.params, check_grid(lo, hi), label)
        ]
