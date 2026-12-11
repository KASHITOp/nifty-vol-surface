"""Black-76 on a futures price: prices, no-arbitrage bounds, implied vol, Greeks.

C = e^{-rT} [F N(d1) - K N(d2)],  P = e^{-rT} [K N(-d2) - F N(-d1)],
d1 = (ln(F/K) + sigma^2 T / 2) / (sigma sqrt T),  d2 = d1 - sigma sqrt T.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import brentq
from scipy.special import ndtr

VOL_LO = 1e-4
VOL_HI = 5.0

Arr = NDArray[np.float64]


def _d1d2(F: ArrayLike, K: ArrayLike, T: ArrayLike, sigma: ArrayLike) -> tuple[Arr, Arr]:
    F_, K_, T_, s_ = (np.asarray(x, dtype=float) for x in (F, K, T, sigma))
    sd = s_ * np.sqrt(T_)
    d1 = (np.log(F_ / K_) + 0.5 * sd * sd) / sd
    return d1, d1 - sd


def price(
    F: ArrayLike, K: ArrayLike, T: ArrayLike, r: ArrayLike, sigma: ArrayLike, is_call: ArrayLike
) -> Arr:
    F_, K_, T_, r_ = (np.asarray(x, dtype=float) for x in (F, K, T, r))
    d1, d2 = _d1d2(F_, K_, T_, sigma)
    df = np.exp(-r_ * T_)
    call = df * (F_ * ndtr(d1) - K_ * ndtr(d2))
    put = df * (K_ * ndtr(-d2) - F_ * ndtr(-d1))
    return np.asarray(np.where(np.asarray(is_call, dtype=bool), call, put), dtype=float)


def bounds(F: float, K: float, T: float, r: float, is_call: bool) -> tuple[float, float]:
    """Model-free no-arbitrage price bounds for a European option on a future."""
    df = math.exp(-r * T)
    if is_call:
        return df * max(F - K, 0.0), df * F
    return df * max(K - F, 0.0), df * K


def implied_vol(
    px: float, F: float, K: float, T: float, r: float, is_call: bool
) -> tuple[float, str]:
    """(iv, status). status: ok | bad_input | below_intrinsic | above_max | out_of_range.

    Prices outside the no-arbitrage bounds, or outside what vols in [VOL_LO, VOL_HI] can
    produce, return NaN with the reason; they are never forced to a vol.
    """
    if not all(math.isfinite(x) for x in (px, F, K, T, r)) or min(F, K, T) <= 0 or px <= 0:
        return math.nan, "bad_input"
    lo, hi = bounds(F, K, T, r, is_call)
    if px <= lo:
        return math.nan, "below_intrinsic"
    if px >= hi:
        return math.nan, "above_max"

    def f(s: float) -> float:
        return float(price(F, K, T, r, s, is_call)) - px

    flo, fhi = f(VOL_LO), f(VOL_HI)
    if flo > 0 or fhi < 0:
        return math.nan, "out_of_range"
    if flo == 0:
        return VOL_LO, "ok"
    iv = brentq(f, VOL_LO, VOL_HI, xtol=1e-15, rtol=4 * np.finfo(float).eps, maxiter=500)
    return float(iv), "ok"


def implied_vol_vec(
    px: ArrayLike, F: ArrayLike, K: ArrayLike, T: ArrayLike, r: float, is_call: ArrayLike
) -> tuple[Arr, NDArray[np.str_]]:
    """Vectorised implied_vol (B2, D-32): same statuses and bounds; the root is found by
    bisection on [VOL_LO, VOL_HI] to a bracket width below 1e-15 (price is increasing in vol),
    matching the scalar Brent solve (xtol 1e-15) to rounding."""
    px_, F_, K_, T_ = np.broadcast_arrays(*(np.asarray(x, dtype=float) for x in (px, F, K, T)))
    c = np.broadcast_to(np.asarray(is_call, dtype=bool), px_.shape)
    n = px_.shape
    iv = np.full(n, np.nan)
    st = np.full(n, "ok", dtype="<U15")
    with np.errstate(all="ignore"):
        good = np.isfinite(px_ + F_ + K_ + T_) & (np.minimum(np.minimum(F_, K_), T_) > 0)
        good &= px_ > 0
        st[~good] = "bad_input"
        df = np.exp(-r * T_)
        lo = df * np.maximum(np.where(c, F_ - K_, K_ - F_), 0.0)
        hi = df * np.where(c, F_, K_)
        below = good & (px_ <= lo)
        above = good & ~below & (px_ >= hi)
        st[below], st[above] = "below_intrinsic", "above_max"
        todo = good & ~below & ~above
        flo = price(F_, K_, T_, r, VOL_LO, c) - px_
        fhi = price(F_, K_, T_, r, VOL_HI, c) - px_
        oor = todo & ((flo > 0) | (fhi < 0))
        st[oor] = "out_of_range"
        todo &= ~oor
        at_lo = todo & (flo == 0)
        iv[at_lo] = VOL_LO
        todo &= ~at_lo
        a = np.full(int(todo.sum()), VOL_LO)
        b = np.full(int(todo.sum()), VOL_HI)
        args = (F_[todo], K_[todo], T_[todo], r)
        for _ in range(64):  # 4.9 / 2^64 < 1e-18
            mid = 0.5 * (a + b)
            up = price(*args, mid, c[todo]) - px_[todo] > 0
            b, a = np.where(up, mid, b), np.where(up, a, mid)
        iv[todo] = 0.5 * (a + b)
    return iv, st


def greeks(
    F: ArrayLike, K: ArrayLike, T: ArrayLike, r: ArrayLike, sigma: ArrayLike, is_call: ArrayLike
) -> dict[str, Arr]:
    """Black-76 Greeks w.r.t. the futures price F (sticky strike: sigma(K) held fixed).

    delta = dV/dF, gamma = d2V/dF2, vega = dV/dsigma (per 1.00 vol),
    theta = dV/dt with F and sigma fixed, per year (calendar time; divide by 365 for a day).
    """
    F_, K_, T_, r_, s_ = (np.asarray(x, dtype=float) for x in (F, K, T, r, sigma))
    c = np.asarray(is_call, dtype=bool)
    d1, _ = _d1d2(F_, K_, T_, s_)
    df = np.exp(-r_ * T_)
    pdf = np.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi)
    sqT = np.sqrt(T_)
    v = price(F_, K_, T_, r_, s_, c)
    return {
        "delta": np.where(c, df * ndtr(d1), -df * ndtr(-d1)),
        "gamma": df * pdf / (F_ * s_ * sqT),
        "vega": df * F_ * pdf * sqT,
        "theta": -df * F_ * pdf * s_ / (2 * sqT) + r_ * v,
    }
