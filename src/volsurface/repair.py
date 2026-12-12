"""E1: SSVI repaired surface (Gatheral & Jacquier 2014), side by side with the raw SVI fit.

REPAIRED — not market data. This layer only reads the raw Surface. It never changes the raw
fit, its flags or any raw output file, and it writes its own files and its own page.

w(k, θ) = θ/2 · (1 + ρφk + sqrt((φk + ρ)² + 1 − ρ²)), with φ(θ) = η θ^(−γ).
- θ_i: each fitted expiry's raw ATM total variance w_raw(0). On the repaired surface only, it
  is made non-decreasing in T by isotonic regression. The raw θ, fit and flags stay as they are.
- No calendar arbitrage (GJ Thm 4.1): θ non-decreasing, and γ ∈ [0, 1], which gives
  0 ≤ ∂θ(θφ) = (1 − γ)φ ≤ φ(1 + sqrt(1 − ρ²))/ρ².
- No butterfly arbitrage (GJ Thm 4.2, sufficient): θφ(1 + |ρ|) < 4 and θφ²(1 + |ρ|) ≤ 4.
  For a power-law φ both are monotone in θ, so the checks at θ_min and θ_max cover the
  date's θ range. η = s · η_max(ρ, γ) with s ∈ [0, 1], so every fit satisfies them.
Fit target: the raw SVI IV on each expiry's quoted (use_in_fit) strikes, so the repair moves
the raw fit as little as possible (D-45). Verified independently on a dense k grid.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from numpy.typing import NDArray
from plotly.subplots import make_subplots
from scipy.optimize import minimize

from volsurface.arbitrage import butterfly_violations, calendar_violations
from volsurface.surface import Surface
from volsurface.svi import SVIParams

Arr = NDArray[np.float64]
LABEL = "REPAIRED — not market data"
EPS = 1e-6  # strict margin on the GJ butterfly inequalities
DENSE_K = np.linspace(-1.5, 1.5, 3001)
STARTS = [(r, g, s) for r in (-0.7, -0.3, 0.2) for g in (0.25, 0.75) for s in (0.5,)]


@dataclass(frozen=True)
class SSVI:
    rho: float
    eta: float
    gamma: float
    thetas: tuple[float, ...]  # repaired (isotonic) ATM total variance per expiry
    Ts: tuple[float, ...]

    def phi(self, theta: float) -> float:
        return float(self.eta * theta ** (-self.gamma))

    def slice(self, i: int) -> SVIParams:
        """The SSVI slice as raw SVI (GJ Lemma 3.1), so the raw checks apply unchanged."""
        th, ph, r = self.thetas[i], self.phi(self.thetas[i]), self.rho
        return SVIParams(
            a=th / 2 * (1 - r * r),
            b=th * ph / 2,
            rho=r,
            m=-r / ph,
            sigma=math.sqrt(1 - r * r) / ph,
        )


def isotonic(y: Arr) -> Arr:
    """Least-squares non-decreasing fit (pool adjacent violators), equal weights."""
    blocks: list[list[float]] = []  # [mean, count]
    for v in y:
        blocks.append([float(v), 1.0])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            m2, n2 = blocks.pop()
            m1, n1 = blocks.pop()
            blocks.append([(m1 * n1 + m2 * n2) / (n1 + n2), n1 + n2])
    return np.repeat([b[0] for b in blocks], [int(b[1]) for b in blocks]).astype(float)


def eta_max(rho: float, gamma: float, th_lo: float, th_hi: float) -> float:
    c = (1 + abs(rho)) / (4 * (1 - EPS))
    lims = []
    for th in (th_lo, th_hi):
        lims.append(1 / (c * th ** (1 - gamma)))  # θφ(1+|ρ|) < 4
        lims.append(math.sqrt(1 / (c * th ** (1 - 2 * gamma))))  # θφ²(1+|ρ|) ≤ 4
    return float(min(lims))


def fit_ssvi(Ts: Arr, theta_raw: Arr, ks: list[Arr], iv_target: list[Arr]) -> SSVI:
    thetas = np.maximum(isotonic(np.asarray(theta_raw, float)), 1e-8)
    lo, hi = float(thetas.min()), float(thetas.max())

    def make(x: Arr) -> SSVI:
        r, g, s = float(x[0]), float(x[1]), float(x[2])
        return SSVI(r, s * eta_max(r, g, lo, hi), g, tuple(thetas), tuple(map(float, Ts)))

    def obj(x: Arr) -> float:
        m = make(x)
        return sum(
            float(np.sum((m.slice(i).iv(k, float(Ts[i])) - t) ** 2))
            for i, (k, t) in enumerate(zip(ks, iv_target, strict=True))
        )

    bounds = [(-0.999, 0.999), (0.0, 1.0), (1e-6, 1.0)]  # s > 0: SSVI needs φ > 0
    best = min(
        (minimize(obj, np.array(x0), method="L-BFGS-B", bounds=bounds) for x0 in STARTS),
        key=lambda res: float(res.fun),
    )
    return make(best.x)


def verify(m: SSVI, k: Arr = DENSE_K) -> list[str]:
    """Dense-grid checks with the raw pipeline's own functions: Durrleman g ≥ 0 and w > 0
    per slice (plus Lee), and w non-decreasing in T between consecutive expiries."""
    bad = [
        f"T={m.Ts[i]:.4f} {v.kind} {v.detail}"
        for i in range(len(m.Ts))
        for v in butterfly_violations(m.slice(i), k)
    ]
    bad += [
        f"T={m.Ts[i]:.4f}->{m.Ts[i + 1]:.4f} {v.kind}"
        for i in range(len(m.Ts) - 1)
        for v in calendar_violations(m.slice(i), m.slice(i + 1), k)
    ]
    return bad


@dataclass
class Repaired:
    ssvi: SSVI
    cost: pd.DataFrame
    failures: list[str]


def repair_surface(s: Surface) -> Repaired | None:
    """Repaired layer for the raw pipeline's fitted expiries only (never INSUFFICIENT_DATA)."""
    fitted = [sl for sl in s.fitted() if sl.fit is not None]
    if not fitted:
        return None
    q = s.quotes[s.quotes["use_in_fit"]]
    ks, targets, strikes = [], [], []
    for sl in fitted:
        assert sl.fit is not None
        g = q[q["expiry"] == sl.expiry].sort_values("k")
        ks.append(g["k"].to_numpy(float))
        strikes.append(g["strike"].to_numpy(float))
        targets.append(sl.fit.params.iv(ks[-1], sl.T))
    Ts = np.array([sl.T for sl in fitted])
    theta_raw = np.array([float(sl.fit.params.w(0.0)) for sl in fitted if sl.fit is not None])
    m = fit_ssvi(Ts, theta_raw, ks, targets)
    rows = []
    for i, sl in enumerate(fitted):
        d = (m.slice(i).iv(ks[i], sl.T) - targets[i]) * 100
        j = int(np.argmax(np.abs(d)))
        rows.append(
            {
                "expiry": str(sl.expiry.date()),
                "T": sl.T,
                "n_quotes": len(d),
                "theta_raw": theta_raw[i],
                "theta_repaired": m.thetas[i],
                "rmse_vp": float(np.sqrt(np.mean(d**2))),
                "max_abs_vp": float(abs(d[j])),
                "k_at_max": float(ks[i][j]),
                "strike_at_max": float(strikes[i][j]),
                "delta_at_max_vp": float(d[j]),
            }
        )
    return Repaired(m, pd.DataFrame(rows), verify(m))


def save_repaired(s: Surface, rep: Repaired, store_dir: Path, header: dict[str, object]) -> Path:
    d = store_dir / "surface" / str(s.trade_date.date()) / "repaired"
    d.mkdir(parents=True, exist_ok=True)
    rep.cost.to_csv(d / "repair_cost.csv", index=False)
    meta = {"label": LABEL, **header, "ssvi": asdict(rep.ssvi), "failures": rep.failures}
    (d / "ssvi.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return d


def repair_page(s: Surface, rep: Repaired, out_dir: Path, footer: str) -> Path:
    fitted = [sl for sl in s.fitted() if sl.fit is not None]
    cols = 3
    rows = math.ceil(len(fitted) / cols)
    fig = make_subplots(
        rows=rows,
        cols=cols,
        vertical_spacing=0.32 / max(rows, 1),
        subplot_titles=[f"{sl.expiry:%d-%b-%y} · {sl.T * 365:.0f}d" for sl in fitted],
    )
    for i, sl in enumerate(fitted):
        assert sl.fit is not None
        kk = np.linspace(sl.k_min, sl.k_max, 200)  # display clip to quoted range (D-42)
        K = sl.F * np.exp(kk)
        for name, y, dash in (
            ("raw SVI (market fit)", sl.fit.params.iv(kk, sl.T), "solid"),
            (f"SSVI {LABEL}", rep.ssvi.slice(i).iv(kk, sl.T), "dash"),
        ):
            fig.add_trace(
                go.Scatter(
                    x=K,
                    y=y * 100,
                    mode="lines",
                    name=name,
                    legendgroup=name,
                    showlegend=i == 0,
                    line={"dash": dash},
                ),
                row=i // cols + 1,
                col=i % cols + 1,
            )
    fig.update_layout(height=320 * rows, margin={"t": 60})
    status = (
        "Dense-grid checks passed: Durrleman g ≥ 0 per slice, w non-decreasing in T."
        if not rep.failures
        else f"CHECK FAILURES (bug, see BLOCKERS): {rep.failures}"
    )
    p = rep.ssvi
    page = "".join(
        [
            "<!doctype html><html><head><meta charset='utf-8'>",
            f"<title>{s.trade_date.date()} {LABEL}</title><style>body{{font:14px system-ui;"
            "max-width:1200px;margin:2em auto;padding:0 1em}table{border-collapse:collapse;"
            "font-size:12px}td,th{border:1px solid #ccc;padding:2px 6px}.lab{color:#b00;"
            "font-weight:bold}</style></head><body>",
            f"<h1>{s.trade_date.date()}: SSVI surface <span class='lab'>{LABEL}</span></h1>",
            "<p>An arbitrage-free SSVI surface fitted to the raw SVI smiles, shown next to them. "
            "The raw fit, its flags and the main report are unchanged. Raw is solid, repaired is "
            f"dashed. ρ={p.rho:.4f}, η={p.eta:.4f}, γ={p.gamma:.4f}. {status}</p>",
            str(fig.to_html(full_html=False, include_plotlyjs=True, div_id="fig-repaired")),
            "<h2>Repair cost per expiry (repaired − raw SVI IV on quoted strikes, vol pts)</h2>",
            rep.cost.to_html(index=False, float_format="{:.4f}".format),
            f"<footer>{footer} Plots are clipped to each expiry's quoted log-strike range "
            "(display only).</footer></body></html>",
        ]
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{s.trade_date.date()}_repaired.html"
    out.write_text(page, encoding="utf-8")
    return out
