"""Per-row implied vols on filtered option rows, OTM smile selection and parity residuals."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from volsurface.black76 import implied_vol
from volsurface.config import OPTION_PRICE, RISK_FREE_RATE


def add_iv(opts: pd.DataFrame, r: float = RISK_FREE_RATE) -> pd.DataFrame:
    """Add iv, iv_status, otm and use_in_fit. Needs F, T (from apply_liquidity_filters).

    OTM rule (D-11): puts with K < F, calls with K >= F.
    use_in_fit = OTM and not excluded and iv_status == ok.
    """
    out = opts.copy()
    ivs, st = [], []
    for px, F, K, T, ot in zip(
        out[OPTION_PRICE], out["F"], out["strike"], out["T"], out["option_type"], strict=True
    ):
        if not (isinstance(F, float) and math.isfinite(F)):
            ivs.append(math.nan)
            st.append("no_forward")
            continue
        iv, s = implied_vol(float(px), F, float(K), float(T), r, ot == "CE")
        ivs.append(iv)
        st.append(s)
    out["iv"] = np.asarray(ivs, dtype=float)
    out["iv_status"] = pd.Series(st, index=out.index, dtype="string")
    out["no_iv"] = out["iv_status"] != "ok"
    out["otm"] = np.where(
        out["option_type"] == "PE", out["strike"] < out["F"], out["strike"] >= out["F"]
    )
    out["use_in_fit"] = out["otm"] & ~out["excluded"] & ~out["no_iv"]
    return out


def parity_residuals(opts: pd.DataFrame, r: float = RISK_FREE_RATE) -> pd.DataFrame:
    """Per (expiry, strike) with both legs: C - P - e^{-rT}(F - K), also in bp of F.

    Only meaningful against an independent forward (futures expiries); for parity-forward
    expiries it is ~0 near ATM by construction.
    """
    key = ["expiry", "strike"]
    cols = [*key, OPTION_PRICE, "row_id", "F", "T", "forward_method", "excluded"]
    c = opts[opts["option_type"] == "CE"][cols]
    p = opts[opts["option_type"] == "PE"][cols]
    m = c.merge(p[[*key, OPTION_PRICE, "row_id", "excluded"]], on=key, suffixes=("_ce", "_pe"))
    m["parity_resid"] = (
        m[f"{OPTION_PRICE}_ce"]
        - m[f"{OPTION_PRICE}_pe"]
        - np.exp(-r * m["T"]) * (m["F"] - m["strike"])
    )
    m["parity_resid_bp"] = 1e4 * m["parity_resid"] / m["F"]
    m["both_liquid"] = ~m["excluded_ce"] & ~m["excluded_pe"]
    return m.drop(columns=["excluded_ce", "excluded_pe"])


CP_GAP_BAND = 0.05  # strikes within +-5% of the forward


def cp_gap(q: pd.DataFrame) -> pd.DataFrame:
    """Diagnostic: per expiry, median |IV_call - IV_put| (vol points) over strikes within
    +-5% of F where both legs pass the filters and solve. A correct forward and discount
    factor make it ~0 (put-call parity makes both legs share one Black-76 vol)."""
    ok = q[
        ~q["excluded"]
        & (q["iv_status"] == "ok")
        & ((q["strike"] / q["F"] - 1).abs() <= CP_GAP_BAND)
    ]
    c = ok[ok["option_type"] == "CE"].set_index(["expiry", "strike"])["iv"]
    p = ok[ok["option_type"] == "PE"].set_index(["expiry", "strike"])["iv"]
    both = (c - p).dropna().abs() * 100
    if both.empty:
        return pd.DataFrame(
            {"expiry": pd.Series(dtype="datetime64[ns]"), "cp_gap_vp": [], "n_cp": []}
        )
    g = both.groupby(level="expiry")
    return pd.DataFrame({"cp_gap_vp": g.median(), "n_cp": g.size()}).reset_index()
