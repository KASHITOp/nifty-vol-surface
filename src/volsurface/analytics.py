"""Sticky-strike Greeks, mispricing flags, ATM term structure and 25-delta RR / BF."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import ndtr

from volsurface import black76
from volsurface.config import MISPRICE_SIGMAS, MISPRICE_VOL_PTS
from volsurface.svi import SVIParams

PROVENANCE = ["row_id", "source_file", "source_url", "trade_date", "available_at"]


def add_greeks(q: pd.DataFrame, r: float) -> pd.DataFrame:
    """Black-76 Greeks at the fitted SVI vol of each strike (sticky strike: sigma(K) does not
    move when F moves). Rows without a fitted vol get NaN."""
    out = q.copy()
    ok = out["svi_iv"].notna() & (out["T"] > 0)
    g = black76.greeks(
        out.loc[ok, "F"],
        out.loc[ok, "strike"],
        out.loc[ok, "T"],
        r,
        out.loc[ok, "svi_iv"],
        out.loc[ok, "option_type"] == "CE",
    )
    for name in ("delta", "gamma", "vega", "theta"):
        out[name] = np.nan
        out.loc[ok, name] = g[name]
    out["theta_day"] = out["theta"] / 365.0
    out["vega_1pt"] = out["vega"] / 100.0
    return out


def robust_sigma(x: pd.Series) -> float:
    return float(1.4826 * (x - x.median()).abs().median())


def residuals(
    q: pd.DataFrame, vol_pts: float = MISPRICE_VOL_PTS, n_sigma: float = MISPRICE_SIGMAS
) -> pd.DataFrame:
    """Fitted rows with resid = iv - svi_iv, its expiry's flag threshold, and the flag.
    The one definition of a mispricing flag (pipeline and Phase C event study)."""
    fit = q[q["use_in_fit"] & q["svi_iv"].notna()].copy()
    fit["resid"] = fit["iv"] - fit["svi_iv"]
    fit["resid_sigma"] = fit.groupby("expiry")["resid"].transform(robust_sigma)
    fit["threshold"] = np.maximum(vol_pts, n_sigma * fit["resid_sigma"])
    fit["flag"] = fit["resid"].abs() > fit["threshold"]
    return fit


def mispricing(
    q: pd.DataFrame, vol_pts: float = MISPRICE_VOL_PTS, n_sigma: float = MISPRICE_SIGMAS
) -> pd.DataFrame:
    """Rows used in a fit whose |iv - svi_iv| exceeds both vol_pts and n_sigma robust sigmas
    of their expiry's residuals. Each flag keeps full provenance."""
    fit = residuals(q, vol_pts, n_sigma)
    hit = fit[fit["flag"]].copy()
    hit["direction"] = np.where(hit["resid"] > 0, "rich", "cheap")
    cols = [
        *PROVENANCE,
        "expiry",
        "strike",
        "option_type",
        "close",
        "settle",
        "volume",
        "iv",
        "svi_iv",
        "resid",
        "resid_sigma",
        "threshold",
        "direction",
    ]
    return hit[cols].sort_values(["expiry", "strike"]).reset_index(drop=True)


def _k_for_fwd_delta(p: SVIParams, target: float, lo: float, hi: float) -> float:
    """k where the undiscounted call forward delta N(d1) equals target."""

    def f(k: float) -> float:
        w = float(p.w(k))
        return float(ndtr((-k + 0.5 * w) / math.sqrt(w))) - target

    try:
        return float(brentq(f, lo, hi, xtol=1e-12))
    except ValueError:
        return math.nan


def smile_metrics(p: SVIParams, T: float, k_lo: float, k_hi: float) -> dict[str, float]:
    """ATM (k = 0) vol, 25-delta risk reversal and butterfly from the fitted smile (D-16)."""
    atm = float(p.iv(0.0, T))
    kc = _k_for_fwd_delta(p, 0.25, k_lo, k_hi)  # 25d call
    kp = _k_for_fwd_delta(p, 0.75, k_lo, k_hi)  # 25d put: N(d1) - 1 = -0.25
    vc = float(p.iv(kc, T)) if math.isfinite(kc) else math.nan
    vp = float(p.iv(kp, T)) if math.isfinite(kp) else math.nan
    return {
        "atm_iv": atm,
        "k_25c": kc,
        "k_25p": kp,
        "iv_25c": vc,
        "iv_25p": vp,
        "rr25": vc - vp,
        "bf25": 0.5 * (vc + vp) - atm,
    }
