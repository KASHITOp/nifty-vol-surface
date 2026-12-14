"""E2 headline engine: a deterministic rule picks the front-page headline (DESIGN.md section 7).

It describes the date's raw surface against the previous built date and never explains causes or
predicts. Inputs are public by both dates' 18:00 IST (the previous date is earlier)."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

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


# (id, rule, 3-5 headline variants). First match wins; {d_atm_abs} is filled with a receipt.
RULES: list[tuple[str, Callable[[Ctx], bool], tuple[str, ...]]] = [
    (
        "FIRST_EDITION",
        lambda c: c.prev is None,
        (
            "First Edition: The Smile Sits for Its Portrait",
            "First Edition: The Smile Clears Its Throat",
            "First Edition: A Smile Is Printed, and the Paper Begins",
        ),
    ),
    (
        "THIN_PAPER",
        lambda c: c.cur.atm30 is None,
        (
            "Thin Paper: Too Few Expiries to Read the Month",
            "Short Paper: The Month Goes Unread",
            "Thin Evening: Not Enough Expiries to Print a Month",
        ),
    ),
    (
        "VOL_JUMPS",
        lambda c: _ge(c.d_atm, c.st.hl_big_move),
        (
            "Vol Jumps {d_atm_abs} Points in a Session",
            "The Month Reprices Up {d_atm_abs} Points",
            "Implied Vol Leaps {d_atm_abs} Points; the Smile Takes Note",
            "Month-Ahead Vol Climbs {d_atm_abs} Points in One Sitting",
        ),
    ),
    (
        "VOL_SHEDS",
        lambda c: _le(c.d_atm, -c.st.hl_big_move),
        (
            "Vol Sheds {d_atm_abs} Points in a Session",
            "The Month Reprices Down {d_atm_abs} Points",
            "Implied Vol Drops {d_atm_abs} Points; the Smile Exhales",
            "Month-Ahead Vol Falls {d_atm_abs} Points in One Sitting",
        ),
    ),
    (
        "CURVE_FLIPS",
        _flips,
        (
            "Term Structure Turns Upside Down",
            "Curve Flips: The Near Month Now Costs More",
            "Term Structure Inverts Overnight",
        ),
    ),
    (
        "PUTS_PAY_UP",
        lambda c: _le(c.d_rr, -c.st.hl_skew_move),
        (
            "Puts Pay Up Again",
            "Downside Insurance Gets Pricier",
            "Skew Steepens; Puts Move Up the Menu",
            "Puts Cost More; Calls Keep Their Peace",
        ),
    ),
    (
        "CALLS_CATCH_UP",
        lambda c: _ge(c.d_rr, c.st.hl_skew_move),
        (
            "Calls Catch Up; Skew Relaxes a Notch",
            "Skew Eases as Calls Gain Ground",
            "The Upside Gets Its Turn at the Counter",
            "Puts Shed a Little Premium; Calls Pick It Up",
        ),
    ),
    (
        "FLATTENS",
        lambda c: _le(c.d_slope, -c.st.hl_slope_move),
        (
            "Term Structure Flattens; Nobody Panics",
            "The Curve Lies Down a Little",
            "The Long End Closes On the Near Month",
        ),
    ),
    (
        "STEEPENS",
        lambda c: _ge(c.d_slope, c.st.hl_slope_move),
        (
            "Term Structure Steepens; The Long End Leans Back",
            "The Curve Tilts Upward",
            "The Long End Pulls Away From the Near Month",
        ),
    ),
    (
        "VOL_EDGES_UP",
        lambda c: _ge(c.d_atm, c.st.hl_move),
        (
            "Vol Edges Up {d_atm_abs} Points",
            "Month-Ahead Vol Nudges Up {d_atm_abs} Points",
            "Implied Vol Creeps Higher by {d_atm_abs} Points",
        ),
    ),
    (
        "VOL_EASES",
        lambda c: _le(c.d_atm, -c.st.hl_move),
        (
            "Vol Eases {d_atm_abs} Points",
            "Month-Ahead Vol Drifts Down {d_atm_abs} Points",
            "Implied Vol Slips {d_atm_abs} Points",
        ),
    ),
    (
        "CURVE_STAYS_FLIPPED",
        lambda c: _le(c.cur.slope, -1e-12),
        (
            "Curve Still Upside Down; Near Month Keeps the Premium",
            "Inversion Persists: The Near Month Still Costs More",
            "The Upside-Down Curve Holds",
        ),
    ),
    (
        "BUSY_BLOTTER",
        lambda c: c.cur.n_arb >= c.st.hl_busy_blotter,
        (
            "Busy Night at the Blotter",
            "The Blotter Fills Up",
            "The Arbitrage Police Work Late",
        ),
    ),
    (
        "OFF_THE_CURVE",
        lambda c: c.cur.n_mis >= 1,
        (
            "Strikes Wander Off the Curve",
            "A Strike Strays From the Smile",
            "Off the Curve: A Close Disagrees With the Fit",
        ),
    ),
    (
        "WINGS_WARNED",
        lambda c: c.cur.n_wing >= c.st.hl_wing_crowd,
        (
            "Wings Extrapolated, Warnings Issued",
            "Wings Run Past the Quotes; Warnings Issued",
            "The Far Wings Go Unquoted and Unsupervised",
        ),
    ),
    (
        "NOTHING_MOVES",
        _steady,
        (
            "Smile Unchanged to Two Decimals",
            "The Smile Barely Stirs",
            "Nothing Moves, and We Printed It Anyway",
        ),
    ),
    (
        "QUIET_BLOTTER",
        lambda c: c.cur.n_arb == 0,
        (
            "Quiet Day at the Blotter",
            "Blotter Empty; the Police Take Tea",
            "Nothing to Charge Tonight",
        ),
    ),
    (
        "SMILE_HOLDS",
        lambda c: True,
        (
            "Smile Holds Its Shape",
            "The Smile Keeps Its Shape",
            "Same Smile, Slightly Different Evening",
        ),
    ),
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


def pick(cur: Metrics, prev: Metrics | None, st: Settings) -> tuple[str, tuple[str, ...]]:
    """(rule id, headline variants) for the first rule that holds."""
    c = Ctx(cur, prev, st)
    for rid, rule, variants in RULES:
        if rule(c):
            return rid, variants
    raise AssertionError("SMILE_HOLDS always holds")


def variant(rid: str, variants: tuple[str, ...], d: date, prev_text: str | None) -> str:
    """Deterministic choice: sha256(trade date, rule) picks the variant; if that repeats the
    previous edition's headline, the next variant is taken. Same input, same headline, forever."""
    i = int.from_bytes(hashlib.sha256(f"{d.isoformat()}|{rid}".encode()).digest()[:4], "big")
    k = i % len(variants)
    return variants[(k + 1) % len(variants)] if variants[k] == prev_text else variants[k]


def headlines(series: list[tuple[date, Metrics]], st: Settings) -> list[tuple[str, str]]:
    """(rule id, headline template) for each edition in date order."""
    out: list[tuple[str, str]] = []
    for i, (d, m) in enumerate(series):
        rid, vs = pick(m, series[i - 1][1] if i else None, st)
        out.append((rid, variant(rid, vs, d, out[-1][1] if out else None)))
    return out
