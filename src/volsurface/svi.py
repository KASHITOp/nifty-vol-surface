"""Raw SVI (Gatheral 2004) on total implied variance w(k) = sigma_iv^2 T, k = ln(K/F):

    w(k) = a + b (rho (k - m) + sqrt((k - m)^2 + sigma^2))

Constraints: b >= 0, |rho| < 1, sigma > 0, a + b sigma sqrt(1 - rho^2) >= 0 (w >= 0 everywhere).
Fit: weighted least squares (trust-region, box bounds) from deterministic multi-starts
whose (a, b, rho) come from a linear least-squares solve at each (m, sigma) start.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

Arr = NDArray[np.float64]
RHO_MAX = 0.999


@dataclass(frozen=True)
class SVIParams:
    a: float
    b: float
    rho: float
    m: float
    sigma: float

    def w(self, k: Arr | float) -> Arr:
        x = np.asarray(k, dtype=float) - self.m
        return np.asarray(self.a + self.b * (self.rho * x + np.sqrt(x * x + self.sigma**2)))

    def dw(self, k: Arr | float) -> Arr:
        x = np.asarray(k, dtype=float) - self.m
        return np.asarray(self.b * (self.rho + x / np.sqrt(x * x + self.sigma**2)))

    def d2w(self, k: Arr | float) -> Arr:
        x = np.asarray(k, dtype=float) - self.m
        return np.asarray(self.b * self.sigma**2 / (x * x + self.sigma**2) ** 1.5)

    def iv(self, k: Arr | float, T: float) -> Arr:
        return np.asarray(np.sqrt(np.maximum(self.w(k), 0.0) / T))

    def min_w(self) -> float:
        return self.a + self.b * self.sigma * math.sqrt(1 - self.rho**2)

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass(frozen=True)
class SVIFit:
    params: SVIParams
    n: int
    rmse_w: float  # weighted RMSE in total variance
    rmse_sqrtw: float  # unweighted RMSE of sqrt(w) = iv*sqrt(T); divide by sqrt(T) for vol
    success: bool
    starts: int


def _lin_init(k: Arr, w: Arr, wt: Arr, m: float, s: float) -> Arr:
    x = k - m
    A = np.column_stack([np.ones_like(x), x, np.sqrt(x * x + s * s)])
    sw = np.sqrt(wt)
    (a, d, c), *_ = np.linalg.lstsq(A * sw[:, None], w * sw, rcond=None)
    b = max(float(c), 1e-6)
    rho = float(np.clip(d / b, -0.95, 0.95))
    a = max(float(a), -b * s * math.sqrt(1 - rho * rho) + 1e-10)
    return np.array([a, b, rho, m, s])


def fit_svi(
    k: Arr,
    w: Arr,
    weights: Arr | None = None,
    seed: int = 0,
    n_random: int = 8,
    sigma_min: float = 1e-4,
) -> SVIFit:
    """Constraints become box bounds by fitting v = (min_w, b, rho, m, sigma), with
    a = min_w - b sigma sqrt(1 - rho^2) and min_w >= 0; solved with trust-region least squares."""
    k = np.asarray(k, dtype=float)
    w = np.asarray(w, dtype=float)
    if len(k) < 5:
        raise ValueError("SVI needs at least 5 points")
    wt = np.ones_like(k) if weights is None else np.asarray(weights, dtype=float)
    wt = wt / wt.sum()
    sw = np.sqrt(wt)
    scale = float(np.mean(w))  # residuals in units of the typical total variance
    kmin, kmax = float(k.min()), float(k.max())
    span = max(kmax - kmin, 1e-3)

    def to_params(v: Arr) -> SVIParams:
        mw, b, rho, m, s = (float(x) for x in v)
        return SVIParams(mw - b * s * math.sqrt(1 - rho * rho), b, rho, m, s)

    def resid(v: Arr) -> Arr:
        return np.asarray(sw * (to_params(v).w(k) - w) / scale)

    def jac(v: Arr) -> Arr:
        _, b, rho, m, s = (float(x) for x in v)
        x = k - m
        R = np.sqrt(x * x + s * s)
        q = math.sqrt(1 - rho * rho)
        J = np.column_stack(
            [
                np.ones_like(k),
                -s * q + rho * x + R,
                b * s * rho / q + b * x,
                -b * (rho + x / R),
                -b * q + b * s / R,
            ]
        )
        return np.asarray(J * (sw / scale)[:, None])

    lo = np.array([0.0, 0.0, -RHO_MAX, kmin - span, sigma_min])
    hi = np.array([2 * float(w.max()), 50.0, RHO_MAX, kmax + span, 5.0])

    rng = np.random.default_rng(seed)
    starts = [
        (float(m), s)
        for m in np.linspace(kmin + 0.25 * span, kmax - 0.25 * span, 3)
        for s in (0.1 * span, 0.3 * span, span)
    ]
    starts += [
        (float(rng.uniform(kmin, kmax)), float(span * 10 ** rng.uniform(-1.5, 0.5)))
        for _ in range(n_random)
    ]
    best: tuple[float, Arr, bool] | None = None
    for m0, s0 in starts:
        a, b, rho, m, s = _lin_init(k, w, wt, m0, s0)
        v0 = np.clip([a + b * s * math.sqrt(1 - rho * rho), b, rho, m, s], lo, hi)
        res = least_squares(
            resid,
            v0,
            jac=jac,
            bounds=(lo, hi),
            method="trf",
            x_scale="jac",
            ftol=1e-12,
            xtol=1e-12,
            gtol=1e-12,
            max_nfev=500,
        )
        cost = float(np.sum(res.fun**2))
        if best is None or cost < best[0]:
            best = (cost, res.x, bool(res.success))
    assert best is not None
    _, v, ok = best
    p = to_params(v)
    rmse_w = math.sqrt(float(np.sum(wt * (p.w(k) - w) ** 2)))
    rmse_sqrtw = math.sqrt(float(np.mean((np.sqrt(np.maximum(p.w(k), 0)) - np.sqrt(w)) ** 2)))
    return SVIFit(p, len(k), rmse_w, rmse_sqrtw, ok, len(starts))
