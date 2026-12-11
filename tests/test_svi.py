from __future__ import annotations

import numpy as np
import pytest

from volsurface.arbitrage import (
    butterfly_violations,
    calendar_violations,
    check_grid,
    durrleman_g,
)
from volsurface.svi import SVIParams, fit_svi

# A short-dated equity-index-like slice (T = 20d): ATM vol ~ 17%, put skew.
TRUE = SVIParams(a=0.0004, b=0.02, rho=-0.4, m=0.01, sigma=0.05)
T = 20 / 365
K_GRID = np.linspace(-0.12, 0.10, 41)


def test_recovers_known_params_noiseless() -> None:
    fit = fit_svi(K_GRID, TRUE.w(K_GRID))
    got = fit.params.as_dict()
    for name, val in TRUE.as_dict().items():
        assert got[name] == pytest.approx(val, rel=1e-6, abs=1e-9), name
    assert fit.rmse_w < 1e-12


def test_recovers_long_dated_slice() -> None:
    true = SVIParams(a=0.02, b=0.12, rho=-0.6, m=0.05, sigma=0.15)
    k = np.linspace(-0.6, 0.4, 31)
    fit = fit_svi(k, true.w(k))
    for name, val in true.as_dict().items():
        assert fit.params.as_dict()[name] == pytest.approx(val, rel=1e-5, abs=1e-8), name


def test_noisy_fit_is_close_and_deterministic() -> None:
    rng = np.random.default_rng(42)
    iv = TRUE.iv(K_GRID, T) + rng.normal(0, 0.002, K_GRID.size)  # 0.2 vol pt noise
    w = iv**2 * T
    f1 = fit_svi(K_GRID, w)
    f2 = fit_svi(K_GRID, w)
    assert f1.params == f2.params
    fitted = f1.params.iv(K_GRID, T)
    # residual RMSE close to the injected noise, and the fitted curve close to the truth
    assert np.sqrt(np.mean((fitted - iv) ** 2)) < 0.0025
    assert np.max(np.abs(fitted - TRUE.iv(K_GRID, T))) < 0.002
    assert f1.params.rho == pytest.approx(TRUE.rho, abs=0.15)


def test_fit_respects_constraints() -> None:
    rng = np.random.default_rng(1)
    w = np.abs(TRUE.w(K_GRID) * (1 + rng.normal(0, 0.2, K_GRID.size)))
    p = fit_svi(K_GRID, w).params
    assert p.b >= 0 and abs(p.rho) < 1 and p.sigma > 0
    assert p.min_w() >= -1e-15


def test_durrleman_g_matches_finite_differences() -> None:
    k = np.linspace(-0.3, 0.3, 61)
    h = 1e-5
    w = TRUE.w(k)
    w1 = (TRUE.w(k + h) - TRUE.w(k - h)) / (2 * h)
    w2 = (TRUE.w(k + h) - 2 * w + TRUE.w(k - h)) / h**2
    g_fd = (1 - k * w1 / (2 * w)) ** 2 - (w1**2 / 4) * (1 / w + 0.25) + w2 / 2
    np.testing.assert_allclose(durrleman_g(TRUE, k), g_fd, rtol=1e-4, atol=1e-6)


def test_planted_butterfly_arbitrage_detected() -> None:
    # Axel Vogt's example in Gatheral & Jacquier (2014), "Arbitrage-free SVI volatility
    # surfaces", T = 1: (a, b, m, rho, sigma) = (-0.0410, 0.1331, 0.3586, 0.3060, 0.4153).
    vogt = SVIParams(a=-0.0410, b=0.1331, rho=0.3060, m=0.3586, sigma=0.4153)
    v = butterfly_violations(vogt, check_grid(-1.5, 1.5))
    bf = [x for x in v if x.kind == "butterfly"]
    assert len(bf) == 1
    assert 0.5 < bf[0].k_worst < 1.2 and bf[0].size < -0.01
    assert bf[0].k_from <= bf[0].k_worst <= bf[0].k_to


def test_clean_surface_passes() -> None:
    near = TRUE
    far = SVIParams(a=0.0015, b=0.03, rho=-0.45, m=0.015, sigma=0.08)  # T = 50d
    k = check_grid(-0.3, 0.3)
    assert butterfly_violations(near, k) == []
    assert butterfly_violations(far, k) == []
    assert calendar_violations(near, far, k) == []


def test_planted_calendar_arbitrage_detected() -> None:
    near = TRUE
    # same smile, lower right wing: later expiry has less total variance for k > ~0.05
    far = SVIParams(a=0.0012, b=0.015, rho=-0.9, m=0.0, sigma=0.05)
    k = check_grid(-0.12, 0.10)
    v = calendar_violations(near, far, k, "20d->50d")
    assert len(v) == 1
    x = v[0]
    assert x.kind == "calendar" and x.size < 0
    assert x.k_from > 0 and x.k_worst == pytest.approx(0.10)
    assert x.size == pytest.approx(float(far.w(0.10) - near.w(0.10)))


def test_lee_wing_flag() -> None:
    steep = SVIParams(a=0.01, b=1.8, rho=0.3, m=0.0, sigma=0.1)  # right slope 2.34 > 2
    kinds = {v.kind for v in butterfly_violations(steep, check_grid(-1, 1))}
    assert "lee_wing" in kinds
