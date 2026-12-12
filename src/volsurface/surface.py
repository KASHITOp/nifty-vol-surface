"""Build one trade date's surface: forwards -> filters -> IV -> SVI per expiry -> arbitrage."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd

from volsurface import black76
from volsurface.analytics import add_greeks, mispricing, smile_metrics
from volsurface.arbitrage import Violation, butterfly_violations, calendar_violations, check_grid
from volsurface.config import PRE_A, RISK_FREE_RATE, Settings
from volsurface.filters import apply_liquidity_filters
from volsurface.forwards import Forward, forwards_for_day, liquid_pair_rows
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
    reason: str = ""
    extra: dict[str, Any] = field(default_factory=dict)  # diagnostics: pairs, basis, rate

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
    ledger: pd.DataFrame = field(default_factory=pd.DataFrame)
    rate_row: dict[str, Any] | None = None
    r: float = RISK_FREE_RATE

    def fitted(self) -> list[Slice]:
        return [s for s in self.slices if s.fit is not None]


def fit_weights(q: pd.DataFrame, r: float) -> np.ndarray:
    """D-13: Black-76 vega at the market IV, normalised to max 1, floored at 0.05."""
    v = black76.greeks(q["F"], q["strike"], q["T"], r, q["iv"], q["option_type"] == "CE")["vega"]
    v = v / v.max()
    return np.maximum(v, VEGA_WEIGHT_FLOOR)


def implied_rate(opts: pd.DataFrame, T: float, st: Settings) -> tuple[float, int]:
    """Diagnostic (A2): regress C - P on K over liquid pairs; slope = -DF, r = -ln(DF)/T."""
    ok = liquid_pair_rows(opts, st)
    c = ok[ok["option_type"] == "CE"].set_index("strike")["close"]
    p = ok[ok["option_type"] == "PE"].set_index("strike")["close"]
    d = (c - p).dropna()
    if len(d) < 3:
        return float("nan"), len(d)
    slope = float(np.polyfit(d.index.to_numpy(dtype=float), d.to_numpy(dtype=float), 1)[0])
    return (float(-np.log(-slope) / T) if slope < 0 else float("nan")), len(d)


LEDGER_REASONS = {
    "no_forward": "flag_no_forward",
    "zero_volume": "flag_zero_volume",
    "low_oi": "flag_low_oi",
    "below_floor": "flag_below_floor",
    "theoretical_settle": "flag_theoretical_settle",
    "far_wing": "flag_far_wing",
}


def exclusion_ledger(q: pd.DataFrame) -> pd.DataFrame:
    """Per expiry, over OTM rows: rows hit by each exclusion reason (a row can hit several),
    plus no-arbitrage bound failures and rows used in the fit."""
    rows = []
    for exp, g in q.groupby("expiry"):
        o = g[g["otm"].fillna(False).astype(bool)]
        rec: dict[str, Any] = {"expiry": exp, "n_rows": len(g), "n_otm": len(o)}
        for name, col in LEDGER_REASONS.items():
            rec[name] = int(o[col].sum()) if col in o else 0
        st_ = o["iv_status"].astype(str)
        rec["no_arb_bounds"] = int(st_.isin(["below_intrinsic", "above_max"]).sum())
        rec["iv_other_fail"] = int((~st_.isin(["ok", "below_intrinsic", "above_max"])).sum())
        rec["used"] = int(o["use_in_fit"].sum())
        rows.append(rec)
    return pd.DataFrame(rows)


def build_surface(
    day: pd.DataFrame,
    r: float = RISK_FREE_RATE,
    st: Settings = PRE_A,
    rate_row: dict[str, Any] | None = None,
) -> Surface:
    if day["trade_date"].nunique() != 1:
        raise ValueError("build_surface takes exactly one trade date")
    fwds = forwards_for_day(day, r, st)
    live = {e: f for e, f in fwds.items() if f.method != "none"}
    opts = day[day["instrument"] == "OPT"]
    q = add_iv(apply_liquidity_filters(opts, live, st), r)
    q["w"] = q["iv"] ** 2 * q["T"]
    q["svi_iv"] = np.nan

    slices = [fit_slice(q, opts, exp, fw, r, st) for exp, fw in sorted(fwds.items())]

    surf = Surface(
        trade_date=pd.Timestamp(day["trade_date"].iloc[0]),
        available_at=pd.Timestamp(day["available_at"].max()),
        source_files=sorted(day["source_file"].unique().tolist()),
        quotes=q,
        slices=slices,
        parity=parity_residuals(q, r),
        cp_gap=cp_gap(q),
        ledger=exclusion_ledger(q),
        rate_row=rate_row,
        r=r,
    )
    check_arbitrage(surf)
    surf.quotes = add_greeks(q, r)
    surf.mispricing = mispricing(surf.quotes, st.vol_pts, st.n_sigma)
    surf.term = term_structure(surf)
    return surf


def fit_slice(
    q: pd.DataFrame, opts: pd.DataFrame, exp: pd.Timestamp, fw: Forward, r: float, st: Settings
) -> Slice:
    """Fit one expiry, or return it with a status and reason. Writes svi_iv into q."""
    g = q[(q["expiry"] == exp) & q["use_in_fit"]].sort_values("k")
    n_put = int((g["option_type"] == "PE").sum())
    n_call = int((g["option_type"] == "CE").sum())
    r_impl, n_impl = implied_rate(opts[opts["expiry"] == exp], fw.T, st)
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
        fw.reason,
        {
            "n_put": n_put,
            "n_call": n_call,
            "n_pairs": fw.n_pairs,
            "spread_bp": fw.spread_bp,
            "basis_bp": fw.basis_bp,
            "implied_rate": r_impl,
            "n_implied_rate": n_impl,
        },
    )
    if fw.method == "none":
        return sl
    if fw.method == "spot_carry":  # D-18: no market forward, so no fit
        sl.status = "no_market_forward"
        return sl
    sigma_min = 1e-4
    if st.a4_degenerate_guard:
        if min(n_put, n_call) < st.min_per_side:
            sl.reason = (
                f"{n_put} puts / {n_call} calls after filters; "
                f"need {st.min_per_side} on each side of F"
            )
            return sl
        dk = np.diff(np.unique(g["k"].to_numpy()))
        sigma_min = max(st.sigma_min_frac * float(np.median(dk)), 1e-4)
        sl.extra["sigma_min"] = sigma_min
    elif len(g) < MIN_POINTS:
        sl.reason = f"{len(g)} points < {MIN_POINTS}"
        return sl
    fit = fit_svi(
        g["k"].to_numpy(),
        g["w"].to_numpy(),
        fit_weights(g, r),
        sigma_min=sigma_min,
        m_margin=st.m_margin_spans,
    )
    sl.fit, sl.status, sl.reason = fit, "fitted", ""
    sl.k_min, sl.k_max = float(g["k"].min()), float(g["k"].max())
    on = q["expiry"] == exp
    q.loc[on, "svi_iv"] = fit.params.iv(q.loc[on, "k"].to_numpy(), fw.T)
    return sl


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


WING_SUPPORT_MIN = 3  # D-35


def with_wing_support(v: Violation, m: float, k_quoted: np.ndarray) -> Violation:
    """D-35: a Lee flag is PINNED when its side has >= 3 fitted quotes beyond the vertex
    (k > m for the right wing, k < m for the left), else EXTRAPOLATED. Labels only."""
    if v.kind != "lee_wing":
        return v
    n = int((k_quoted > m).sum() if " right " in v.detail else (k_quoted < m).sum())
    return replace(v, wing_support="PINNED" if n >= WING_SUPPORT_MIN else "EXTRAPOLATED")


def check_arbitrage(surf: Surface) -> None:
    """D-14: butterfly on each slice's data range +-25%; calendar between consecutive fitted
    expiries on the overlap of their data ranges (where both fits are supported by quotes)."""
    fitted = surf.fitted()
    for s in fitted:
        assert s.fit is not None
        span = s.k_max - s.k_min
        k = check_grid(s.k_min - BUTTERFLY_MARGIN * span, s.k_max + BUTTERFLY_MARGIN * span)
        kq = surf.quotes.loc[(surf.quotes["expiry"] == s.expiry) & surf.quotes["use_in_fit"], "k"]
        surf.violations += [
            (s.expiry, with_wing_support(v, s.fit.params.m, kq.to_numpy()))
            for v in butterfly_violations(s.fit.params, k, str(s.expiry.date()))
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
