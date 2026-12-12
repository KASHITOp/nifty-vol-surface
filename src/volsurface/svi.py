"""Raw SVI (Gatheral 2004) on total implied variance w(k) = sigma_iv^2 T, k = ln(K/F):

    w(k) = a + b (rho (k - m) + sqrt((k - m)^2 + sigma^2))

Constraints: b >= 0, |rho| < 1, sigma > 0, a + b sigma sqrt(1 - rho^2) >= 0 (w >= 0 everywhere).
Fit: quasi-explicit (Zeliade): exact constrained linear least squares in (a, c, d) for each
(m, sigma), outer search over (m, sigma) by grid + zoom refine (D-31).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize_scalar

Arr = NDArray[np.float64]
RHO_MAX = 0.999
B_MAX = 50.0  # identifiability: b <= 50
S_MAX = 5.0  # identifiability: sigma <= 5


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


def _wls(B: Arr, t: Arr, sw: Arr) -> tuple[Arr, Arr]:
    """Batched weighted least squares: B (G, n, p), t (G, n) -> coefficients (G, p), SSE (G,)."""
    Bw, tw = B * sw[None, :, None], t * sw[None, :]
    Bt = Bw.transpose(0, 2, 1)
    try:  # normal equations: p <= 3 columns, so far cheaper than an SVD per problem
        x = np.linalg.solve(Bt @ Bw, Bt @ tw[..., None])[..., 0]
    except np.linalg.LinAlgError:  # an exactly singular face somewhere in the batch
        x = (np.linalg.pinv(Bw) @ tw[..., None])[..., 0]
    r = (Bw @ x[..., None])[..., 0] - tw
    return x, (r * r).sum(1)


def _inner(k: Arr, w: Arr, sw: Arr, m: Arr, s: Arr) -> tuple[Arr, Arr]:
    """Exact inner problem at each (m, sigma): min sum wt (a + d y + c sqrt(y^2+1) - w)^2 over
    (a, c, d) with c >= 0, |d| <= RHO_MAX c, c <= B_MAX sigma and min_w = a + sqrt(c^2 - d^2) >= 0.
    The feasible set is convex, so the optimum is the best feasible stationary point over the
    faces of the linear constraints; if that violates min_w >= 0, the optimum lies on min_w = 0.
    Returns (a, c, d) as (G, 3) and the objective (G,)."""
    G, n = len(m), len(k)
    y = (k[None, :] - m[:, None]) / s[:, None]
    S = np.sqrt(y * y + 1)
    one = np.ones((G, n))
    W = np.broadcast_to(w, (G, n))
    cmax = B_MAX * s
    best_f = np.full(G, np.inf)
    best = np.zeros((G, 3))
    tol = 1e-12

    def take(ok: NDArray[np.bool_], f: Arr, a: Arr, c: Arr, d: Arr) -> None:
        upd = ok & (f < best_f)
        best_f[upd] = f[upd]
        best[upd] = np.column_stack([a, c, d])[upd]

    x, f = _wls(np.stack([one, y, S], -1), W, sw)  # interior: (a, d, c)
    a, d, c = x.T
    take((c >= -tol) & (np.abs(d) <= RHO_MAX * c + tol) & (c <= cmax + tol), f, a, c, d)
    for sg in (1.0, -1.0):  # |d| = RHO_MAX c
        x, f = _wls(np.stack([one, S + sg * RHO_MAX * y], -1), W, sw)
        a, c = x.T
        take((c >= -tol) & (c <= cmax + tol), f, a, c, sg * RHO_MAX * c)
        x, f = _wls(one[..., None], W - cmax[:, None] * (S + sg * RHO_MAX * y), sw)
        take(np.ones(G, bool), f, x[:, 0], cmax, sg * RHO_MAX * cmax)  # c = cmax corner
    x, f = _wls(np.stack([one, y], -1), W - cmax[:, None] * S, sw)  # c = cmax
    take(np.abs(x[:, 1]) <= RHO_MAX * cmax + tol, f, x[:, 0], cmax, x[:, 1])
    x, f = _wls(one[..., None], W, sw)  # c = d = 0
    take(np.ones(G, bool), f, x[:, 0], np.zeros(G), np.zeros(G))

    a, c, d = best.T
    bad = a + np.sqrt(np.maximum(c * c - d * d, 0)) < -1e-14
    for g in np.flatnonzero(bad):
        best[g], best_f[g] = _on_min_w_zero(y[g], S[g], w, sw, float(cmax[g]))
    return best, best_f


def _on_min_w_zero(y: Arr, S: Arr, w: Arr, sw: Arr, cmax: float) -> tuple[Arr, float]:
    """min_w = 0 face: a = -c sqrt(1 - rho^2), d = rho c, so w = c h_rho with
    h_rho = S + rho y - sqrt(1 - rho^2); c is closed-form for each rho. Dense rho grid, then
    a bounded 1-d refine in the bracket around the best grid point."""
    wt = sw * sw

    def obj(rho: Arr) -> tuple[Arr, Arr]:
        h = S[None, :] + rho[:, None] * y[None, :] - np.sqrt(1 - rho * rho)[:, None]
        hh = (wt * h * h).sum(1)
        c = np.clip(np.where(hh > 0, (wt * h * w).sum(1) / np.where(hh > 0, hh, 1), 0), 0, cmax)
        r = c[:, None] * h - w[None, :]
        return (wt * r * r).sum(1), c

    grid = np.linspace(-RHO_MAX, RHO_MAX, 401)
    f, _ = obj(grid)
    i = int(np.argmin(f))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    res = minimize_scalar(
        lambda r: float(obj(np.array([r]))[0][0]),
        bounds=(lo, hi),
        method="bounded",
        options={"xatol": 1e-12},
    )
    rho = float(res.x) if float(res.fun) < f[i] else float(grid[i])
    fr, cr = obj(np.array([rho]))
    c = float(cr[0])
    return np.array([-c * math.sqrt(1 - rho * rho), c, rho * c]), float(fr[0])


def fit_svi(
    k: Arr,
    w: Arr,
    weights: Arr | None = None,
    sigma_min: float = 1e-4,
    m_margin: float = 1.0,
    n_grid_m: int = 41,
    n_grid_s: int = 30,
    n_refine: int = 5,
) -> SVIFit:
    """Quasi-explicit SVI (Zeliade 2009, D-31). With y = (k - m)/sigma,
    w = a + d y + c sqrt(y^2 + 1), c = b sigma, d = rho b sigma: for fixed (m, sigma) the fit is
    a constrained LINEAR least-squares problem in (a, c, d), solved exactly (_inner). The outer
    (m, sigma) search is a fixed grid plus a batched zoom refine from the best grid points.
    Same objective as before: sum of normalised vega weights x (w_model - w)^2. Same feasible
    set as before: b in [0, B_MAX], |rho| <= RHO_MAX, min_w >= 0, m within the quoted k-range
    (+- m_margin spans; shipped 1, D-40), sigma in [sigma_min, 5]. Zeliade's extra
    c <= 4 sigma, |d| <= 4 sigma - c are Lee-type wing constraints and are deliberately NOT
    imposed (flags only). Deterministic: no random starts, no warm start from another date."""
    k = np.asarray(k, dtype=float)
    w = np.asarray(w, dtype=float)
    if len(k) < 5:
        raise ValueError("SVI needs at least 5 points")
    wt = np.ones_like(k) if weights is None else np.asarray(weights, dtype=float)
    wt = wt / wt.sum()
    sw = np.sqrt(wt)
    kmin, kmax = float(k.min()), float(k.max())
    span = max(kmax - kmin, 1e-3)
    m_lo, m_hi = kmin - m_margin * span, kmax + m_margin * span  # D-34: 0 = quoted range
    ls_lo, ls_hi = math.log(sigma_min), math.log(S_MAX)

    mg, lg = np.meshgrid(np.linspace(m_lo, m_hi, n_grid_m), np.linspace(ls_lo, ls_hi, n_grid_s))
    M, LS = mg.ravel(), lg.ravel()
    _, fg = _inner(k, w, sw, M, np.exp(LS))

    # local refine: zoom a 9 x 9 window around each of the n_refine best grid points, all in one
    # batched call per round; the window halves each round, keeping the best point (D-31)
    top = np.argsort(fg, kind="stable")[:n_refine]
    cm, cl, cf = M[top].copy(), LS[top].copy(), fg[top].copy()
    hm = (m_hi - m_lo) / (n_grid_m - 1)
    hl = (ls_hi - ls_lo) / (n_grid_s - 1)
    off = np.linspace(-1.0, 1.0, 9)
    om, ol = (x.ravel() for x in np.meshgrid(off, off))
    nfev = len(M)
    while hm > 1e-10 * span or hl > 1e-10:
        gm = np.clip(cm[:, None] + hm * om[None, :], m_lo, m_hi)
        gl = np.clip(cl[:, None] + hl * ol[None, :], ls_lo, ls_hi)
        _, f = _inner(k, w, sw, gm.ravel(), np.exp(gl.ravel()))
        f = f.reshape(gm.shape)
        nfev += f.size
        j = np.argmin(f, axis=1)
        rows = np.arange(len(cm))
        better = f[rows, j] < cf
        cm[better], cl[better], cf[better] = (
            gm[rows, j][better],
            gl[rows, j][better],
            f[rows, j][better],
        )
        hm, hl = hm / 2, hl / 2
    i = int(np.argmin(cf))
    best_v = np.array([cm[i], cl[i]])
    m, s = float(best_v[0]), math.exp(float(best_v[1]))
    abc, _ = _inner(k, w, sw, np.array([m]), np.array([s]))
    a, c, d = (float(x) for x in abc[0])
    p = SVIParams(a, c / s, d / c if c > 0 else 0.0, m, s)
    rmse_w = math.sqrt(float(np.sum(wt * (p.w(k) - w) ** 2)))
    rmse_sqrtw = math.sqrt(float(np.mean((np.sqrt(np.maximum(p.w(k), 0)) - np.sqrt(w)) ** 2)))
    return SVIFit(p, len(k), rmse_w, rmse_sqrtw, True, nfev)
