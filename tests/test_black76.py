from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import quad

from volsurface import black76 as b
from volsurface.smile import add_iv, parity_residuals


def test_haug_reference_value() -> None:
    # Haug, The Complete Guide to Option Pricing Formulas (2nd ed.), Black-76 example:
    # F = 19, K = 19, T = 0.75, r = 10%, sigma = 28% -> c = p = 1.7011
    for is_call in (True, False):
        assert float(b.price(19, 19, 0.75, 0.10, 0.28, is_call)) == pytest.approx(1.7011, abs=5e-5)


@pytest.mark.parametrize(
    ("F", "K", "T", "r", "s"),
    [
        (26000, 25000, 0.05, 0.0545, 0.14),
        (26000, 27500, 0.30, 0.0545, 0.12),
        (100, 80, 2.0, 0.03, 0.45),
    ],
)
def test_matches_lognormal_integration(F: float, K: float, T: float, r: float, s: float) -> None:
    """Independent check: discounted expectation of the payoff under a lognormal F_T."""
    sd = s * math.sqrt(T)

    def dens(x: float) -> float:
        return math.exp(-0.5 * ((math.log(x / F) + 0.5 * sd * sd) / sd) ** 2) / (
            x * sd * math.sqrt(2 * math.pi)
        )

    hi = F * math.exp(12 * sd)
    call = math.exp(-r * T) * quad(lambda x: (x - K) * dens(x), K, hi, epsabs=1e-12, limit=200)[0]
    put = math.exp(-r * T) * quad(lambda x: (K - x) * dens(x), 1e-12, K, epsabs=1e-12, limit=200)[0]
    assert float(b.price(F, K, T, r, s, True)) == pytest.approx(call, rel=1e-7, abs=1e-8)
    assert float(b.price(F, K, T, r, s, False)) == pytest.approx(put, rel=1e-7, abs=1e-8)


def test_put_call_parity_identity() -> None:
    F, r = 26000.0, 0.0545
    K = np.linspace(22000, 30000, 41)
    for T, s in itertools.product([0.01, 0.2, 1.5], [0.08, 0.3]):
        c = b.price(F, K, T, r, s, True)
        p = b.price(F, K, T, r, s, False)
        np.testing.assert_allclose(c - p, math.exp(-r * T) * (F - K), atol=1e-8)


def test_iv_round_trip_grid() -> None:
    F, r = 100.0, 0.05
    n = 0
    for m, s, T, is_call in itertools.product(
        [0.7, 0.85, 0.95, 1.0, 1.05, 1.2, 1.3],
        [0.03, 0.1, 0.2, 0.5, 1.0, 2.0],
        [2 / 365, 7 / 365, 0.1, 0.5, 1.0, 3.0],
        [True, False],
    ):
        K = F * m
        px = float(b.price(F, K, T, r, s, is_call))
        lo, hi = b.bounds(F, K, T, r, is_call)
        if px - lo < 1e-12 * F or hi - px < 1e-12 * F:  # no vol information in the price
            continue
        iv, status = b.implied_vol(px, F, K, T, r, is_call)
        assert status == "ok", (m, s, T, is_call)
        assert float(b.price(F, K, T, r, iv, is_call)) == pytest.approx(px, abs=1e-8)
        if px - lo > 1e-6:  # vol itself is identified when there is real time value
            assert iv == pytest.approx(s, rel=1e-6)
        n += 1
    assert n > 400


@pytest.mark.parametrize(
    ("px", "is_call", "status"),
    [
        (5.0, True, "below_intrinsic"),  # call intrinsic e^{-rT}(110-100) > 5
        (200.0, True, "above_max"),  # > e^{-rT} F
        (150.0, False, "above_max"),  # put > e^{-rT} K
        (-1.0, True, "bad_input"),
        (0.0, False, "bad_input"),
    ],
)
def test_bound_violations_flagged(px: float, is_call: bool, status: str) -> None:
    iv, st = b.implied_vol(px, 110.0, 100.0, 0.25, 0.05, is_call)
    assert math.isnan(iv) and st == status


def test_price_beyond_max_vol_flagged() -> None:
    F, K, T, r = 100.0, 100.0, 0.1, 0.0
    px = float(b.price(F, K, T, r, 6.0, True))  # needs vol 6 > VOL_HI
    iv, st = b.implied_vol(px, F, K, T, r, True)
    assert math.isnan(iv) and st == "out_of_range"


def _synthetic_chain(F: float = 26000.0, T: float = 20 / 365, r: float = 0.0545) -> pd.DataFrame:
    rows = []
    for i, K in enumerate(np.arange(24000.0, 28001.0, 250.0)):
        s = 0.13 + 0.4 * math.log(K / F) ** 2
        for ot in ("CE", "PE"):
            rows.append(
                {
                    "expiry": pd.Timestamp("2026-12-29"),
                    "strike": K,
                    "option_type": ot,
                    "close": float(b.price(F, K, T, r, s, ot == "CE")),
                    "F": F,
                    "T": T,
                    "row_id": f"syn#{i}{ot}",
                    "forward_method": "future",
                    "excluded": False,
                    "true_iv": s,
                }
            )
    return pd.DataFrame(rows)


def test_add_iv_and_otm_selection() -> None:
    out = add_iv(_synthetic_chain())
    np.testing.assert_allclose(out["iv"], out["true_iv"], rtol=1e-7)
    fit = out[out["use_in_fit"]]
    assert (fit[fit["option_type"] == "PE"]["strike"] < 26000).all()
    assert (fit[fit["option_type"] == "CE"]["strike"] >= 26000).all()
    assert fit["strike"].is_unique


def test_parity_check_on_synthetic_data() -> None:
    chain = _synthetic_chain()
    res = parity_residuals(chain)
    assert res["parity_resid"].abs().max() < 1e-8
    bad = chain.copy()
    hit = (bad["strike"] == 26500.0) & (bad["option_type"] == "CE")
    bad.loc[hit, "close"] += 12.0
    res = parity_residuals(bad)
    flagged = res[res["parity_resid"].abs() > 1e-6]
    assert flagged["strike"].tolist() == [26500.0]
    assert flagged["parity_resid"].iloc[0] == pytest.approx(12.0)


def test_vectorised_iv_matches_scalar() -> None:
    F, T, r = 26000.0, 20 / 365, 0.0545
    Ks = np.linspace(20000, 32000, 61)
    rows = []
    for K in Ks:
        for c in (True, False):
            for s in (0.05, 0.13, 0.4, 2.0):
                rows.append((float(b.price(F, K, T, r, s, c)), K, c))
    rows += [
        (0.0, 26000.0, True),
        (1.0, 20000.0, True),
        (30000.0, 26000.0, True),
        (float(b.price(F, 26000.0, T, r, 6.0, True)), 26000.0, True),
    ]
    px, K, c = (np.array(x) for x in zip(*rows, strict=True))
    iv, st = b.implied_vol_vec(px, F, K, T, r, c)
    for i, (p_, k_, c_) in enumerate(rows):
        iv1, st1 = b.implied_vol(p_, F, k_, T, r, bool(c_))
        assert st[i] == st1
        if st1 != "ok":
            assert math.isnan(iv[i])
            continue
        # both reprice the input; deep ITM the price barely moves with vol, so only OTM
        # quotes (the ones the fit uses) must agree on the vol itself
        assert abs(float(b.price(F, k_, T, r, iv[i], bool(c_))) - p_) <= 1e-9 * p_
        if (k_ >= F) == bool(c_):
            assert abs(iv[i] - iv1) < 1e-12
