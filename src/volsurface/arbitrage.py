"""Static-arbitrage checks on SVI slices. Violations are reported, never repaired.

Butterfly (Gatheral & Jacquier 2014, after Durrleman): the slice is free of butterfly arbitrage
iff g(k) >= 0 with
    g(k) = (1 - k w'/(2w))^2 - (w'^2 / 4)(1/w + 1/4) + w''/2,
and w > 0. Calendar: total variance w(k, T) non-decreasing in T at every forward log-moneyness k.
Lee's moment bound: the wing slopes of w, b(1 +- rho), must not exceed 2.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray

from volsurface.svi import SVIParams

Arr = NDArray[np.float64]
TOL = 1e-10
GRID_N = 2001


@dataclass(frozen=True)
class Violation:
    kind: str  # butterfly | calendar | negative_variance | lee_wing
    k_from: float
    k_to: float
    k_worst: float
    size: float  # most negative g, or largest w shortfall (total variance), or slope excess
    detail: str
    wing_support: str = ""  # lee_wing only: PINNED | EXTRAPOLATED (D-35)

    @property
    def wing_warning(self) -> bool:
        """D-41: a Lee flag on an unquoted (EXTRAPOLATED) wing is a model-extrapolation
        warning, not an arbitrage flag. Kept and reported, never counted as arbitrage."""
        return self.kind == "lee_wing" and self.wing_support == "EXTRAPOLATED"

    def as_dict(self) -> dict[str, float | str]:
        return asdict(self)


def durrleman_g(p: SVIParams, k: Arr) -> Arr:
    w, w1, w2 = p.w(k), p.dw(k), p.d2w(k)
    return np.asarray((1 - k * w1 / (2 * w)) ** 2 - (w1 * w1 / 4) * (1 / w + 0.25) + w2 / 2)


def _runs(k: Arr, bad: NDArray[np.bool_], val: Arr, kind: str, detail: str) -> list[Violation]:
    out: list[Violation] = []
    idx = np.flatnonzero(bad)
    if idx.size == 0:
        return out
    for run in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1):
        j = run[np.argmin(val[run])]
        out.append(
            Violation(kind, float(k[run[0]]), float(k[run[-1]]), float(k[j]), float(val[j]), detail)
        )
    return out


def check_grid(k_lo: float, k_hi: float) -> Arr:
    return np.linspace(k_lo, k_hi, GRID_N)


def butterfly_violations(p: SVIParams, k: Arr, label: str = "") -> list[Violation]:
    w = p.w(k)
    out = _runs(k, w <= 0, w, "negative_variance", label)
    g = durrleman_g(p, k)
    out += _runs(k, (g < -TOL) & (w > 0), g, "butterfly", label)
    for side, slope in (("right", p.b * (1 + p.rho)), ("left", p.b * (1 - p.rho))):
        if slope > 2 + TOL:
            out.append(
                Violation(
                    "lee_wing",
                    float("nan"),
                    float("nan"),
                    float("nan"),
                    2 - slope,
                    f"{label} {side} wing slope {slope:.4f} > 2",
                )
            )
    return out


def calendar_violations(
    p_near: SVIParams, p_far: SVIParams, k: Arr, label: str = ""
) -> list[Violation]:
    diff = p_far.w(k) - p_near.w(k)  # must be >= 0
    return _runs(k, diff < -TOL, diff, "calendar", label)
