"""E2 headline engine: a deterministic rule picks the front-page headline (DESIGN.md section 7).

It describes the date's raw surface against the previous built date and never explains causes or
predicts. Inputs are public by both dates' 18:00 IST (the previous date is earlier)."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from volsurface.config import Settings

T30, T90 = 30 / 365, 90 / 365


def _at(ts: pd.DataFrame, t0: float, col: str, total_var: bool) -> float | None:
    """Value at t0 by linear interpolation in T (ATM: in total variance); None if not bracketed."""
    x = ts[["T", col]].dropna().sort_values("T")
    if x.empty or not x["T"].iloc[0] <= t0 <= x["T"].iloc[-1]:
        return None
    t, v = x["T"].to_numpy(float), x[col].to_numpy(float)
    if total_var:
        return 100 * math.sqrt(float(np.interp(t0, t, v**2 * t)) / t0)
    return 100 * float(np.interp(t0, t, v))


@dataclass(frozen=True)
class Metrics:
    """One date's headline inputs, vol points (None = not bracketed by fitted expiries)."""

    atm30: float | None
    rr30: float | None
    atm90: float | None
    n_arb: int
    n_wing: int
    n_mis: int

    @property
    def slope(self) -> float | None:
        return None if self.atm30 is None or self.atm90 is None else self.atm90 - self.atm30


def metrics(ts: pd.DataFrame, n_arb: int, n_wing: int, n_mis: int) -> Metrics:
    """From term_structure.csv (atm_iv, rr25 as decimals) and the date's flag counts."""
    return Metrics(
        _at(ts, T30, "atm_iv", True),
        _at(ts, T30, "rr25", False),
        _at(ts, T90, "atm_iv", True),
        n_arb,
        n_wing,
        n_mis,
    )


def _d(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


@dataclass(frozen=True)
class Ctx:
    cur: Metrics
    prev: Metrics | None
    st: Settings

    @property
    def d_atm(self) -> float | None:
        return None if self.prev is None else _d(self.cur.atm30, self.prev.atm30)

    @property
    def d_rr(self) -> float | None:
        return None if self.prev is None else _d(self.cur.rr30, self.prev.rr30)

    @property
    def d_slope(self) -> float | None:
        return None if self.prev is None else _d(self.cur.slope, self.prev.slope)


def _ge(x: float | None, y: float) -> bool:
    return x is not None and x >= y


def _le(x: float | None, y: float) -> bool:
    return x is not None and x <= y


def _steady(c: Ctx) -> bool:
    return (
        c.d_atm is not None
        and c.d_rr is not None
        and abs(c.d_atm) < c.st.hl_steady
        and abs(c.d_rr) < c.st.hl_steady
    )


def _flips(c: Ctx) -> bool:
    s0 = None if c.prev is None else c.prev.slope
    return _le(c.cur.slope, -1e-12) and s0 is not None and s0 >= 0


# (id, rule, headline). First match wins; {d_atm} / {d_atm_abs} are filled with receipts.
RULES: list[tuple[str, Callable[[Ctx], bool], str]] = [
    ("FIRST_EDITION", lambda c: c.prev is None, "First Edition: The Smile Sits for Its Portrait"),
    ("THIN_PAPER", lambda c: c.cur.atm30 is None, "Thin Paper: Too Few Expiries to Read the Month"),
    (
        "VOL_JUMPS",
        lambda c: _ge(c.d_atm, c.st.hl_big_move),
        "Vol Jumps {d_atm_abs} Points in a Session",
    ),
    (
        "VOL_SHEDS",
        lambda c: _le(c.d_atm, -c.st.hl_big_move),
        "Vol Sheds {d_atm_abs} Points in a Session",
    ),
    ("CURVE_FLIPS", _flips, "Term Structure Turns Upside Down"),
    ("PUTS_PAY_UP", lambda c: _le(c.d_rr, -c.st.hl_skew_move), "Puts Pay Up Again"),
    (
        "CALLS_CATCH_UP",
        lambda c: _ge(c.d_rr, c.st.hl_skew_move),
        "Calls Catch Up; Skew Relaxes a Notch",
    ),
    (
        "FLATTENS",
        lambda c: _le(c.d_slope, -c.st.hl_slope_move),
        "Term Structure Flattens; Nobody Panics",
    ),
    (
        "STEEPENS",
        lambda c: _ge(c.d_slope, c.st.hl_slope_move),
        "Term Structure Steepens; The Long End Leans Back",
    ),
    ("VOL_EDGES_UP", lambda c: _ge(c.d_atm, c.st.hl_move), "Vol Edges Up {d_atm_abs} Points"),
    ("VOL_EASES", lambda c: _le(c.d_atm, -c.st.hl_move), "Vol Eases {d_atm_abs} Points"),
    (
        "CURVE_STAYS_FLIPPED",
        lambda c: _le(c.cur.slope, -1e-12),
        "Curve Still Upside Down; Near Month Keeps the Premium",
    ),
    ("BUSY_BLOTTER", lambda c: c.cur.n_arb >= c.st.hl_busy_blotter, "Busy Night at the Blotter"),
    ("OFF_THE_CURVE", lambda c: c.cur.n_mis >= 1, "Strikes Wander Off the Curve"),
    (
        "WINGS_WARNED",
        lambda c: c.cur.n_wing >= c.st.hl_wing_crowd,
        "Wings Extrapolated, Warnings Issued",
    ),
    ("NOTHING_MOVES", _steady, "Smile Unchanged to Two Decimals"),
    ("QUIET_BLOTTER", lambda c: c.cur.n_arb == 0, "Quiet Day at the Blotter"),
    ("SMILE_HOLDS", lambda c: True, "Smile Holds Its Shape"),
]

KICKERS = {
    "FIRST_EDITION": "Hold the front page",
    "THIN_PAPER": "Short of expiries",
    "VOL_JUMPS": "The month reprices",
    "VOL_SHEDS": "The month reprices",
    "CURVE_FLIPS": "Term structure",
    "CURVE_STAYS_FLIPPED": "Term structure",
    "PUTS_PAY_UP": "Skew watch",
    "CALLS_CATCH_UP": "Skew watch",
    "FLATTENS": "Term structure",
    "STEEPENS": "Term structure",
    "VOL_EDGES_UP": "At the money",
    "VOL_EASES": "At the money",
    "BUSY_BLOTTER": "From the Blotter",
    "OFF_THE_CURVE": "From the Blotter",
    "WINGS_WARNED": "Wing warnings",
    "NOTHING_MOVES": "Still life",
    "QUIET_BLOTTER": "From the Blotter",
    "SMILE_HOLDS": "Still life",
}


def pick(cur: Metrics, prev: Metrics | None, st: Settings) -> tuple[str, str]:
    """(rule id, headline template) for the first rule that holds."""
    c = Ctx(cur, prev, st)
    for rid, rule, text in RULES:
        if rule(c):
            return rid, text
    raise AssertionError("SMILE_HOLDS always holds")
