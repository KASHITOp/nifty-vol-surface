from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
import pytest
from scipy.special import ndtr

from volsurface import black76 as b
from volsurface.analytics import add_greeks, mispricing, smile_metrics
from volsurface.svi import SVIParams


@pytest.mark.parametrize(
    ("m", "s", "T", "is_call"),
    list(itertools.product([0.9, 1.0, 1.08], [0.12, 0.35], [7 / 365, 0.25, 1.5], [True, False])),
)
def test_greeks_match_finite_differences(m: float, s: float, T: float, is_call: bool) -> None:
    F, r = 26000.0, 0.0545
    K = F * m
    g = b.greeks(F, K, T, r, s, is_call)

    def p(F_: float = F, s_: float = s, T_: float = T) -> float:
        return float(b.price(F_, K, T_, r, s_, is_call))

    hF, hT = 0.1, 1e-6
    assert float(g["delta"]) == pytest.approx((p(F + hF) - p(F - hF)) / (2 * hF), abs=1e-7)
    assert float(g["gamma"]) == pytest.approx(
        (p(F + hF) - 2 * p() + p(F - hF)) / hF**2, rel=1e-4, abs=1e-9
    )
    # vega is the same for both legs (parity); difference the OTM leg to avoid cancellation
    otm = K >= F

    def p_otm(s_: float) -> float:
        return float(b.price(F, K, T, r, s_, otm))

    assert float(g["vega"]) == pytest.approx((p_otm(s + 1e-6) - p_otm(s - 1e-6)) / 2e-6, rel=1e-6)
    # theta = dV/dt = -dV/dT with F and sigma fixed
    assert float(g["theta"]) == pytest.approx(-(p(T_=T + hT) - p(T_=T - hT)) / (2 * hT), rel=1e-5)


def _quotes(resid: dict[float, float] | None = None, noise: float = 0.0) -> pd.DataFrame:
    p = SVIParams(a=0.0004, b=0.02, rho=-0.4, m=0.01, sigma=0.05)
    T, F = 20 / 365, 26000.0
    rng = np.random.default_rng(3)
    rows = []
    for i, K in enumerate(np.arange(23500.0, 28001.0, 100.0)):
        k = math.log(K / F)
        fit_iv = float(p.iv(k, T))
        iv = fit_iv + rng.normal(0, noise) + (resid or {}).get(K, 0.0)
        rows.append(
            {
                "row_id": f"f.zip#{i + 2}",
                "source_file": "f.zip",
                "source_url": "u",
                "trade_date": pd.Timestamp("2026-12-09"),
                "available_at": pd.Timestamp("2026-12-09 18:00", tz="Asia/Kolkata"),
                "expiry": pd.Timestamp("2026-12-29"),
                "strike": K,
                "option_type": "PE" if K < F else "CE",
                "settle": 1.0,
                "close": 1.0,
                "volume": 5,
                "iv": iv,
                "svi_iv": fit_iv,
                "use_in_fit": True,
                "F": F,
                "T": T,
                "k": k,
            }
        )
    return pd.DataFrame(rows)


def test_mispricing_silent_on_clean_data() -> None:
    assert mispricing(_quotes(noise=0.003)).empty


def test_mispricing_fires_on_planted_outliers_with_provenance() -> None:
    q = _quotes({24500.0: 0.05, 27200.0: -0.03}, noise=0.003)
    flags = mispricing(q)
    assert flags["strike"].tolist() == [24500.0, 27200.0]
    assert flags["direction"].tolist() == ["rich", "cheap"]
    assert (
        flags[["row_id", "source_file", "source_url", "trade_date", "available_at"]]
        .notna()
        .all()
        .all()
    )


def test_mispricing_needs_both_thresholds() -> None:
    # 1.5 vol pt outlier on noiseless data: beyond 2 sigma but under 2 vol pts -> silent
    assert mispricing(_quotes({25000.0: 0.015})).empty


def test_add_greeks_uses_fitted_vol() -> None:
    q = _quotes()
    out = add_greeks(q, 0.0545)
    row = out.iloc[10]
    ref = b.greeks(
        row["F"], row["strike"], row["T"], 0.0545, row["svi_iv"], row["option_type"] == "CE"
    )
    assert row["delta"] == pytest.approx(float(ref["delta"]))
    assert row["theta_day"] == pytest.approx(float(ref["theta"]) / 365)


def test_smile_metrics_flat_smile() -> None:
    T = 0.25
    flat = SVIParams(a=0.15**2 * T, b=0.0, rho=0.0, m=0.0, sigma=0.1)
    s = smile_metrics(flat, T, -1, 1)
    assert s["atm_iv"] == pytest.approx(0.15)
    assert s["rr25"] == pytest.approx(0.0, abs=1e-12)
    assert s["bf25"] == pytest.approx(0.0, abs=1e-12)


def test_smile_metrics_deltas_and_skew_sign() -> None:
    T = 20 / 365
    p = SVIParams(a=0.0004, b=0.02, rho=-0.4, m=0.01, sigma=0.05)
    s = smile_metrics(p, T, -0.5, 0.5)
    for k, target in ((s["k_25c"], 0.25), (s["k_25p"], 0.75)):
        w = float(p.w(k))
        assert float(ndtr((-k + w / 2) / math.sqrt(w))) == pytest.approx(target, abs=1e-10)
    assert s["rr25"] < 0  # put skew
    assert s["bf25"] > 0  # convex smile
