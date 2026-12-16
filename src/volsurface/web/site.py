"""E2: The Daily Smile, a static site built from pipeline outputs (DESIGN.md, D-49).

Every number on a page is a receipt-backed span made by `Book.n`: the value, its unit, the
source file(s) with sha256 and trade date, and one line on how it was computed. Only dates the
pipeline may build as of `as_of` are read (non-negotiable 1). Repaired (SSVI) values are drawn
only next to raw ones, inside a container carrying the REPAIRED label (non-negotiable 2)."""

from __future__ import annotations

import json
import math
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from volsurface import config
from volsurface.cli import build_cutoff
from volsurface.rates import file_sha256
from volsurface.repair import LABEL, SSVI
from volsurface.svi import SVIParams
from volsurface.web.headline import KICKERS, Metrics, headlines, metrics

WEB = Path(__file__).parent
INK, ACCENT, PAPER2 = "#1C1410", "#8E1F12", "#E8BFA8"
MONO = "Geist Mono, ui-monospace, monospace"
SERIF = "Source Serif 4, Georgia, serif"
KIND = {
    "butterfly": "Butterfly arbitrage",
    "calendar": "Calendar arbitrage",
    "negative_variance": "Negative variance",
    "lee_wing": "Lee wing (quoted)",
}


def _sig(v: float, n: int) -> str:
    """n significant figures, never in exponent form; U+2212 for the minus sign."""
    t = np.format_float_positional(v, precision=n, unique=False, fractional=False, trim="k")
    return t.replace("-", "\u2212")


def _sign(v: float, nd: int = 2) -> str:
    r = round(v, nd)
    return ("+" if r >= 0 else "−") + f"{abs(r):.{nd}f}"


FMT: dict[str, Callable[[Any], str]] = {
    "vp": lambda v: f"{v:.2f}",
    "dvp": _sign,
    "int": lambda v: f"{int(v)}",
    "pct": lambda v: f"{100 * v:.0f}%",
    "date": lambda v: f"{v:%a} {v.day} {v:%b %Y}",
    "strike": lambda v: f"{round(v):,}".replace(",", " "),
    "k": lambda v: _sign(v, 3),
    "px": lambda v: f"{v:.2f}",
    "g": lambda v: f"{v:.4f}",
    "sg4": lambda v: _sig(v, 4),
    "ex": lambda v: _sign(v, 2),
    "sz": lambda v: f"{v:.6f}".replace("-", "\u2212"),
    "frac": lambda v: f"{v:.2f}",
    "d1": lambda v: f"{v:.1f}",
    "str": str,
}


def fdate(d: date) -> str:
    return FMT["date"](d)


class Book:
    """The receipts of one page: id -> {value, text, unit, src, how, repaired}."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.items: dict[str, dict[str, Any]] = {}

    def n(
        self,
        value: Any,
        fmt: str,
        src: list[dict[str, str]],
        how: str,
        unit: str = "",
        repaired: bool = False,
    ) -> Markup:
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return Markup('<span class="na" title="not available">—</span>')
        assert src and all(s["file"] and s["sha256"] and s["trade_date"] for s in src), how
        rid = f"{self.prefix}{len(self.items)}"
        text = FMT[fmt](value)
        jv = (
            value.isoformat()
            if isinstance(value, date)
            else (
                float(value)
                if isinstance(value, (float, np.floating))
                else int(value)
                if isinstance(value, (int, np.integer))
                else str(value)
            )
        )
        self.items[rid] = {
            "value": jv,
            "text": text,
            "unit": unit,
            "src": src,
            "how": how,
            "repaired": repaired,
        }
        rep = ' data-repaired="1"' if repaired else ""
        return Markup(
            f'<span class="num" data-src="{rid}" tabindex="0" role="button" '
            f'aria-haspopup="dialog"{rep}>{escape(text)}</span>'
        )

    def rcpt(self, src: list[dict[str, str]], how: str, repaired: bool = False) -> Markup:
        """A receipt button for a chart: no number of its own."""
        rid = f"{self.prefix}{len(self.items)}"
        self.items[rid] = {
            "value": None,
            "text": "",
            "unit": "",
            "src": src,
            "how": how,
            "repaired": repaired,
        }
        rep = ' data-repaired="1"' if repaired else ""
        return Markup(
            f'<button type="button" class="rcpt" data-src="{rid}" '
            f'aria-haspopup="dialog"{rep}>Receipt</button>'
        )

    def json(self) -> Markup:
        return Markup(json.dumps(self.items, ensure_ascii=False).replace("</", "<\\/"))


def _js(obj: Any) -> Markup:
    """JSON for a <script type="application/json"> block (no HTML escaping, no early </)."""
    return Markup(json.dumps(obj, ensure_ascii=False).replace("</", "<\\/"))


_SHA: dict[Path, str] = {}


def fsrc(root: Path, rel: str, span: str) -> dict[str, str]:
    """A derived or reference file as a source (its sha256 at build time)."""
    p = root / rel
    if p not in _SHA:
        _SHA[p] = file_sha256(p)
    return {"file": rel, "sha256": _SHA[p], "trade_date": span}


@dataclass
class Day:
    d: date
    path: Path
    surf: dict[str, Any]
    ts: pd.DataFrame
    mis: pd.DataFrame
    m: Metrics

    @property
    def src(self) -> list[dict[str, str]]:
        return [
            {
                "file": f["source_file"],
                "sha256": f["source_sha256"],
                "trade_date": self.surf["trade_date"],
            }
            for f in self.surf["source_files"]
        ]

    @property
    def arb(self) -> list[dict[str, Any]]:
        return [v for v in self.surf["violations"] if v.get("category") != "WING_WARNING"]

    @property
    def wing(self) -> list[dict[str, Any]]:
        return [v for v in self.surf["violations"] if v.get("category") == "WING_WARNING"]


def load_days(store: Path, as_of: datetime) -> list[Day]:
    """Built dates public by as_of only (non-negotiable 1: available_at <= as_of)."""
    out = []
    for p in sorted((store / "surface").iterdir()):
        f = p / "surface.json"
        if not f.is_file():
            continue
        surf = json.loads(f.read_text(encoding="utf-8"))
        d = date.fromisoformat(surf["trade_date"])
        if datetime.fromisoformat(surf["available_at"]) > as_of or build_cutoff(d) > as_of:
            continue  # the no-lookahead guard
        ts, mis = pd.read_csv(p / "term_structure.csv"), pd.read_csv(p / "mispricing.csv")
        v = surf["violations"]
        n_wing = sum(x.get("category") == "WING_WARNING" for x in v)
        out.append(Day(d, p, surf, ts, mis, metrics(ts, len(v) - n_wing, n_wing, len(mis))))
    return out


# ---------- charts: one ink-on-paper template (DESIGN.md section 4) ----------


def _axis(title: str, **kw: Any) -> dict[str, Any]:
    return {
        "title": {"text": title, "font": {"family": SERIF, "size": 13, "color": INK}},
        "showgrid": False,
        "zeroline": False,
        "showline": True,
        "linecolor": INK,
        "linewidth": 1,
        "ticks": "outside",
        "tickcolor": INK,
        "ticklen": 4,
        "tickfont": {"family": MONO, "size": 11, "color": INK},
        **kw,
    }


def _layout(**kw: Any) -> dict[str, Any]:
    return {
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": SERIF, "color": INK},
        "showlegend": False,
        "margin": {"l": 56, "r": 12, "t": 10, "b": 46},
        "hovermode": "closest",
        "hoverlabel": {
            "font": {"family": MONO, "size": 12},
            "bgcolor": "#F2D3C2",
            "bordercolor": INK,
        },
        **kw,
    }


def _r(x: np.ndarray, nd: int = 4) -> list[float | None]:
    return [None if not math.isfinite(v) else round(float(v), nd) for v in x]


def _iv(s: dict[str, Any], p: SVIParams, k: np.ndarray) -> np.ndarray:
    return np.asarray(100 * np.sqrt(np.maximum(p.w(k), 0) / s["T"]))


def _inside(lo: float, hi: float, n: int) -> np.ndarray:
    """n points over [lo, hi] rounded to 4 dp, rounding inward so none leaves the interval."""
    return np.round(np.linspace(math.ceil(lo * 1e4) / 1e4, math.floor(hi * 1e4) / 1e4, n), 4)


def surface_fig(fitted: list[tuple[dict[str, Any], SVIParams]], repaired: bool) -> dict[str, Any]:
    """3D surface as one ribbon per expiry over ITS OWN quoted range, joined by a mesh only over
    the interval quoted by BOTH neighbours. Nothing is interpolated across a gap and no vertex
    lies outside the quoted range of the expiry it belongs to (E3, tests/test_site.py).
    Across: standardized moneyness z = ln(K/F)/sqrt(T) (E4), a display transform only; the fits
    and ranges stay in ln(K/F) and are divided by sqrt(T) here."""
    fitted = sorted(fitted, key=lambda sp: sp[0]["T"])
    top = ACCENT if repaired else INK
    name = LABEL if repaired else "Raw SVI fit"
    meta = "repaired" if repaired else "raw"
    days = [round(s["T"] * 365, 1) for s, _ in fitted]
    data: list[dict[str, Any]] = []
    zr = [
        (s["k_range"][0] / math.sqrt(s["T"]), s["k_range"][1] / math.sqrt(s["T"]))
        for s, _ in fitted
    ]
    for (s, p), d, (z0, z1) in zip(fitted, days, zr, strict=True):
        z = _inside(z0, z1, 80)
        data.append(
            {
                "type": "scatter3d",
                "mode": "lines",
                "x": _r(z),
                "y": [d] * len(z),
                "z": _r(_iv(s, p, z * math.sqrt(s["T"])), 3),
                "line": {"color": top, "width": 5},
                "name": name,
                "meta": meta,
                "hovertemplate": (
                    "ln(K/F)/√T %{x:.2f}<br>%{y:.0f} days<br>IV %{z:.2f}<extra></extra>"
                ),
            }
        )
    for i in range(len(fitted) - 1):
        a, b = fitted[i], fitted[i + 1]
        lo, hi = max(zr[i][0], zr[i + 1][0]), min(zr[i][1], zr[i + 1][1])
        if not lo < hi:
            continue  # no common quoted interval: no mesh, the two ribbons stand apart
        z = _inside(lo, hi, 40)
        data.append(
            {
                "type": "surface",
                "x": _r(z),
                "y": [days[i], days[i + 1]],
                "z": [
                    _r(_iv(a[0], a[1], z * math.sqrt(a[0]["T"])), 3),
                    _r(_iv(b[0], b[1], z * math.sqrt(b[0]["T"])), 3),
                ],
                "showscale": False,
                "colorscale": [[0, PAPER2], [1, top]],
                "opacity": 0.9,
                "name": name,
                "meta": meta,
                "hoverinfo": "skip",
            }
        )
    ax = {
        "showbackground": False,
        "showgrid": True,
        "gridcolor": PAPER2,
        "zeroline": False,
        "showline": True,
        "linecolor": INK,
        "tickfont": {"family": MONO, "size": 10},
        "nticks": 5,
    }
    return {
        "data": data,
        "layout": _layout(
            margin={"l": 0, "r": 0, "t": 0, "b": 0},
            scene={
                "xaxis": {
                    **ax,
                    "title": {"text": "ln(K/F)/√T", "font": {"family": SERIF, "size": 12}},
                },
                "yaxis": {**ax, "title": {"text": ""}},
                "zaxis": {**ax, "title": {"text": ""}},
                "camera": {
                    "eye": {"x": 1.05, "y": -1.2, "z": 0.55},
                    "center": {"x": 0, "y": 0, "z": -0.12},
                },
                "aspectmode": "manual",
                "aspectratio": {"x": 1.5, "y": 1.1, "z": 0.6},
            },
        ),
    }


def smile_fig(
    s: dict[str, Any],
    p: SVIParams,
    q: pd.DataFrame,
    rep: SVIParams | None,
    flags: list[tuple[float, float]] = (),  # type: ignore[assignment]
    bands: list[tuple[float, float]] = (),  # type: ignore[assignment]
) -> dict[str, Any]:
    k0, k1 = s["k_range"]
    kk = np.linspace(k0, k1, 120)  # display clip: quoted range only (D-42)
    F, T = s["F"], s["T"]

    def iv(pp: SVIParams) -> list[float | None]:
        return _r(100 * np.sqrt(np.maximum(pp.w(kk), 0) / T), 3)

    data: list[dict[str, Any]] = [
        {
            "type": "scatter",
            "mode": "markers",
            "x": _r(F * np.exp(q["k"].to_numpy()), 1),
            "y": _r(100 * q["iv"].to_numpy(), 3),
            "name": "Market close",
            "marker": {"color": INK, "size": 5},
            "meta": "raw",
            "hovertemplate": "K %{x:,.0f}<br>IV %{y:.2f}<extra>close</extra>",
        },
        {
            "type": "scatter",
            "mode": "lines",
            "x": _r(F * np.exp(kk), 1),
            "y": iv(p),
            "name": "Raw SVI fit",
            "line": {"color": INK, "width": 1.6},
            "meta": "raw",
            "hovertemplate": "K %{x:,.0f}<br>SVI %{y:.2f}<extra>raw fit</extra>",
        },
    ]
    if rep is not None:
        data.append(
            {
                "type": "scatter",
                "mode": "lines",
                "x": _r(F * np.exp(kk), 1),
                "y": iv(rep),
                "name": LABEL,
                "meta": "repaired",
                "line": {"color": ACCENT, "width": 1.6, "dash": "dash"},
                "hovertemplate": "K %{x:,.0f}<br>%{y:.2f}<extra>REPAIRED</extra>",
            }
        )
    if flags:  # open ring + tiny label on every Off-the-Curve strike of this expiry
        data.append(
            {
                "type": "scatter",
                "mode": "markers+text",
                "x": [round(x, 1) for x, _ in flags],
                "y": [round(y, 3) for _, y in flags],
                "text": ["flagged"] * len(flags),
                "textposition": "top center",
                "textfont": {"family": SERIF, "size": 10, "color": INK},
                "marker": {
                    "symbol": "circle-open",
                    "size": 14,
                    "color": INK,
                    "line": {"width": 1.6, "color": INK},
                },
                "name": "Flagged strike",
                "meta": "raw",
                "hovertemplate": "K %{x:,.0f}<br>IV %{y:.2f}<extra>flagged</extra>",
            }
        )
    shapes = [
        {
            "type": "rect",
            "xref": "x",
            "yref": "paper",
            "x0": round(F * math.exp(a), 1),
            "x1": round(F * math.exp(c), 1),
            "y0": 0,
            "y1": 1,
            "fillcolor": "rgba(28,20,16,0.10)",
            "line": {"width": 1, "color": INK, "dash": "dot"},
            "layer": "below",
        }
        for a, c in bands
    ]
    return {
        "data": data,
        "layout": _layout(
            xaxis=_axis("Strike", tickformat=",d"), yaxis=_axis("IV, vol pts"), shapes=shapes
        ),
    }


def series_fig(xs: list[str], ys: list[float | None], title: str) -> dict[str, Any]:
    return {
        "data": [
            {
                "type": "scatter",
                "mode": "lines+markers",
                "x": xs,
                "y": ys,
                "line": {"color": INK, "width": 1.4},
                "marker": {"color": INK, "size": 3},
                "connectgaps": False,
                "meta": "raw",
                "name": title,
                "hovertemplate": "%{x|%a %d %b %Y}<br>%{y:.2f}<extra></extra>",
            }
        ],
        "layout": _layout(xaxis=_axis("", tickformat="%d %b"), yaxis=_axis("vol pts")),
    }


def _bbox(cells: list[str], pad: float = 8) -> str:
    xy = np.array(
        [
            [float(c) for c in p.split(",")]
            for cell in cells
            for p in re.findall(r"[\d.]+,[\d.]+", cell)
        ]
    )
    x0, y0 = xy.min(axis=0) - pad
    x1, y1 = xy.max(axis=0) + pad
    return f"{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}"


def teaser_svg(fitted: list[tuple[dict[str, Any], SVIParams]], what: str = "raw") -> Markup:
    """Front-page wireframe of the raw surface, drawn back to front; no numbers, no script.
    Across: ln(K/F)/sqrt(T), so short and long expiries have comparable widths. Into the page:
    expiries in order. A cell is drawn only where both its expiries were quoted."""
    zs = np.linspace(-0.6, 0.6, 25)
    rows = []
    for s, p in fitted:
        k = zs * math.sqrt(s["T"])
        iv = 100 * np.sqrt(np.maximum(p.w(k), 0) / s["T"])
        rows.append(np.where((k >= s["k_range"][0]) & (k <= s["k_range"][1]), iv, np.nan))
    v = np.array(rows)
    lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
    n = len(rows)

    def pt(i: int, j: int) -> str:
        u, w = j / (len(zs) - 1), i / max(n - 1, 1)
        h = (v[i, j] - lo) / (hi - lo or 1)
        return f"{70 + u * 400 + w * 110:.1f},{290 - w * 120 - h * 120:.1f}"

    cells = []
    for i in range(n - 2, -1, -1):  # far rows first; nearer cells cover them
        for j in range(len(zs) - 1):
            q = v[i : i + 2, j : j + 2]
            if np.isfinite(q).all():
                cells.append(
                    f'<polygon points="{pt(i, j)} {pt(i, j + 1)} {pt(i + 1, j + 1)} '
                    f'{pt(i + 1, j)}"/>'
                )
    return Markup(
        f'<svg class="teaser{" rep" if what != "raw" else ""}" viewBox="{_bbox(cells)}" role="img" '
        f'aria-label="Wireframe drawing of the {what} implied-volatility surface: moneyness '
        "across, expiries running back, volatility "
        'up; cells appear only where the market quoted."><g class="mesh">'
        + "".join(cells)
        + "</g></svg>"
    )


# ---------- page contexts ----------


def _fitted(day: Day) -> list[tuple[dict[str, Any], SVIParams]]:
    return [(s, SVIParams(**s["svi"])) for s in day.surf["slices"] if s["status"] == "fitted"]


def meaning(kind: str, v: float | None) -> str:
    """What a LEVEL says, from the level's own sign (never from the change). Plain words."""
    if v is None:
        return "not bracketed by the fitted expiries tonight"
    z = round(v, 2) == 0
    if kind == "atm":
        return "annualised vol priced for the month ahead"
    if kind == "rr":
        return (
            "puts and calls priced level"
            if z
            else ("puts richer than calls" if v < 0 else "calls richer than puts")
        )
    if kind == "slope":
        return (
            "flat"
            if z
            else (
                "upward-sloping (not inverted)" if v > 0 else "inverted: the near month costs more"
            )
        )
    raise ValueError(kind)


def tonight_smile(day: Day, b: Book) -> dict[str, Any] | None:
    """The fitted expiry nearest 30 days: market dots and the raw SVI line as a small static SVG
    (no Plotly on the front page). Numbers live in the header line, each a receipt."""
    fitted = _fitted(day)
    if not fitted:
        return None
    s, p = min(fitted, key=lambda sp: abs(sp[0]["T"] - 30 / 365))
    q = pd.read_parquet(day.path / "quotes.parquet")
    q = q[q["use_in_fit"] & q["iv"].notna()]
    q = q[q["expiry"].astype(str).str[:10] == s["expiry"]]
    k0, k1 = s["k_range"]
    kk = np.linspace(k0, k1, 60)
    line = _iv(s, p, kk)
    ks, ivs = q["k"].to_numpy(float), 100 * q["iv"].to_numpy(float)
    lo, hi = min(float(ivs.min()), float(line.min())), max(float(ivs.max()), float(line.max()))
    pad = (hi - lo) * 0.08 or 1.0
    lo, hi = lo - pad, hi + pad
    w, h = 300.0, 170.0

    def xy(k: float, v: float) -> tuple[float, float]:
        return 10 + (k - k0) / (k1 - k0) * (w - 20), 8 + (1 - (v - lo) / (hi - lo)) * (h - 20)

    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4"/>'
        for x, y in (xy(k, v) for k, v in zip(ks, ivs, strict=True))
    )
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (xy(k, v) for k, v in zip(kk, line, strict=True)))
    svg = Markup(
        f'<svg class="mini" viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="Market closes '
        "as dots and the raw SVI line, implied volatility against strike, for the expiry nearest "
        'one month, over the quoted strikes only."><path class="axis" d="M10 '
        f'{h - 12:.0f}H{w - 10:.0f}M10 {h - 12:.0f}V6"/><g class="dots">{dots}</g>'
        f'<polyline class="fit" points="{pts}"/></svg>'
    )
    src = day.src
    return {
        "svg": svg,
        "expiry": b.n(date.fromisoformat(s["expiry"]), "date", src, "expiry nearest 30 days"),
        "n": b.n(len(q), "int", src, "quotes of this expiry used in its fit", "quotes"),
        "atm": b.n(
            float(_iv(s, p, np.array([0.0]))[0]), "vp", src, "raw SVI IV at ln(K/F) = 0", "vol pts"
        ),
        "rcpt": b.rcpt(
            src,
            "dots: closing-price IVs of the fitted expiry nearest 30 days; line: its raw SVI fit; "
            "drawn over the quoted strikes only; no repaired layer here",
        ),
    }


def front_ctx(
    day: Day,
    prev: Day | None,
    b: Book,
    hl: tuple[str, str],
    study: dict[str, Any] | None,
) -> dict[str, Any]:
    m, src = day.m, day.src
    both = src + (prev.src if prev else [])
    cur_how = "interpolated linearly in T between the fitted expiries around"
    rid, text = hl
    d_atm = (
        None if prev is None or m.atm30 is None or prev.m.atm30 is None else m.atm30 - prev.m.atm30
    )
    d_rr = None if prev is None or m.rr30 is None or prev.m.rr30 is None else m.rr30 - prev.m.rr30
    s0 = None if prev is None else prev.m.slope
    d_sl = None if m.slope is None or s0 is None else m.slope - s0
    chg = f"change from the previous built date ({fdate(prev.d)})" if prev else ""
    f = {
        "atm30": b.n(
            m.atm30,
            "vp",
            src,
            f"30-day ATM implied vol: ATM total variance {cur_how} 30 days (term_structure.csv)",
            "vol pts",
        ),
        "rr30": b.n(
            m.rr30,
            "dvp",
            src,
            f"30-day 25-delta risk reversal, IV(25Δ call) − IV(25Δ put), {cur_how} 30 days",
            "vol pts",
        ),
        "slope": b.n(
            m.slope, "dvp", src, "90-day minus 30-day ATM vol (term-structure slope)", "vol pts"
        ),
        "d_atm": b.n(d_atm, "dvp", both, f"30-day ATM vol, {chg}", "vol pts"),
        "d_rr": b.n(d_rr, "dvp", both, f"30-day risk reversal, {chg}", "vol pts"),
        "d_slope": b.n(d_sl, "dvp", both, f"term-structure slope, {chg}", "vol pts"),
        "n_arb": b.n(
            m.n_arb,
            "int",
            src,
            "arbitrage flags on the raw fit (butterfly, calendar, "
            "quoted-wing Lee); WING_WARNINGs not counted",
            "flags",
        ),
        "n_wing": b.n(
            m.n_wing,
            "int",
            src,
            "Lee wing warnings: model extrapolation beyond the quotes, not arbitrage (D-41)",
            "warnings",
        ),
        "n_mis": b.n(
            m.n_mis,
            "int",
            src,
            "mispricing flags: |IV − SVI| > max(2 vol pts, 2 robust σ) (D-12)",
            "flags",
        ),
        "n_fit": b.n(
            sum(s["status"] == "fitted" for s in day.surf["slices"]),
            "int",
            src,
            "expiries with an SVI fit",
            "expiries",
        ),
        "n_quotes": b.n(
            day.surf["summary"]["n_used_in_fit"],
            "int",
            src,
            "option quotes that passed the filters and entered the fits",
            "quotes",
        ),
    }
    fill = {
        "d_atm": f["d_atm"],
        "d_atm_abs": b.n(
            None if d_atm is None else abs(d_atm),
            "vp",
            both,
            f"size of the 30-day ATM vol {chg}",
            "vol pts",
        ),
    }
    head = Markup(text).format(**fill)
    return {
        "f": f,
        "means": {
            "atm": meaning("atm", m.atm30),
            "rr": meaning("rr", m.rr30),
            "slope": meaning("slope", m.slope),
        },
        "rule": rid,
        "kicker": KICKERS[rid],
        "headline": head,
        "teaser": teaser_svg(_fitted(day)),
        "tonight": tonight_smile(day, b),
        "study": study,
    }


def about_ctx(day: Day, b: Book) -> dict[str, Any]:
    """E5 'What Is This?': the latest smile and one live front-page number, both with receipts."""
    return {
        "tonight": tonight_smile(day, b),
        "atm": b.n(
            day.m.atm30,
            "vp",
            day.src,
            "30-day ATM implied vol, the same number as the front page's first figure "
            "(term_structure.csv)",
            "vol pts",
        ),
    }


def smile_ctx(day: Day, b: Book, root: Path, st: config.Settings) -> dict[str, Any]:
    src, q = day.src, pd.read_parquet(day.path / "quotes.parquet")
    q = q[q["use_in_fit"] & q["iv"].notna()]
    fitted = _fitted(day)
    rp = day.path / "repaired" / "ssvi.json"
    rep: dict[str, SVIParams] = {}
    cost: dict[str, Any] = {}
    if rp.is_file():
        meta = json.loads(rp.read_text(encoding="utf-8"))["ssvi"]
        sv = SSVI(meta["rho"], meta["eta"], meta["gamma"], tuple(meta["thetas"]), tuple(meta["Ts"]))
        for i, t in enumerate(sv.Ts):
            for s, _ in fitted:
                if math.isclose(s["T"], t, rel_tol=1e-9):
                    rep[s["expiry"]] = sv.slice(i)
        c = pd.read_csv(day.path / "repaired" / "repair_cost.csv")
        cost = {r["expiry"]: r for r in c.to_dict("records")}
    rsrc = src  # repaired values trace to the same bhavcopy; the file names say "repaired"
    smiles = []
    for s, p in fitted:
        e = s["expiry"]
        qe = q[q["expiry"].astype(str).str[:10] == e]
        r = rep.get(e)
        ce = cost.get(e)
        flags = [
            (float(m["strike"]), 100 * float(m["iv"]))
            for m in day.mis.to_dict("records")
            if str(m["expiry"])[:10] == e
        ]
        bands = [
            (v["k_from"], v["k_to"])
            for v in day.arb
            if v["kind"] == "butterfly" and v["expiry"] == e
        ]
        smiles.append(
            {
                "id": f"smile-{e}",
                "expiry": b.n(date.fromisoformat(e), "date", src, "expiry date in the bhavcopy"),
                "n": b.n(s["n"], "int", src, "OTM quotes used in this expiry's fit", "quotes"),
                "rmse": b.n(
                    100 * s["rmse_vol"],
                    "vp",
                    src,
                    "RMSE of the raw SVI fit to the quoted IVs (vega-weighted fit, error in IV)",
                    "vol pts",
                ),
                "atm": b.n(
                    100 * math.sqrt(max(p.w(0.0), 0) / s["T"]),
                    "vp",
                    src,
                    "raw SVI IV at ln(K/F) = 0",
                    "vol pts",
                ),
                "fig": _js(smile_fig(s, p, qe, r, flags, bands)),
                "marked": bool(flags or bands),
                "has_rep": r is not None,
                "rcpt": b.rcpt(
                    src,
                    f"dots: closing-price IVs ({len(qe)} quotes); solid: raw SVI; "
                    f"dashed: {LABEL} (SSVI, D-45); drawn over quoted strikes only",
                ),
                "rep": None
                if ce is None
                else {
                    "rmse": b.n(
                        ce["rmse_vp"],
                        "vp",
                        rsrc,
                        "RMSE(repaired − raw SVI IV) on the quoted strikes (repair_cost.csv)",
                        "vol pts",
                        repaired=True,
                    ),
                    "max": b.n(
                        ce["max_abs_vp"],
                        "vp",
                        rsrc,
                        "largest |repaired − raw| on the quoted strikes",
                        "vol pts",
                        repaired=True,
                    ),
                    "at": b.n(
                        ce["strike_at_max"],
                        "strike",
                        rsrc,
                        "strike where the repair moved the most",
                        "",
                        repaired=True,
                    ),
                },
            }
        )
    toml = [fsrc(root, "volsurface.toml", "constant")]
    insuff = []
    for s in day.surf["slices"]:
        if s["status"] == "fitted":
            continue
        e = b.n(date.fromisoformat(s["expiry"]), "date", src, "expiry date in the bhavcopy")
        if s["reason"].startswith("forward"):
            why = Markup("{} liquid put-call pairs (need {}) and no listed future").format(
                b.n(s["n_pairs"], "int", src, "liquid put-call pairs for the parity forward"),
                b.n(st.min_pairs, "int", toml, "min_pairs in volsurface.toml"),
            )
        else:
            need = b.n(st.min_per_side, "int", toml, "min_per_side in volsurface.toml")
            why = Markup("{} puts and {} calls after filters (need {} each side)").format(
                b.n(s["n_put"], "int", src, "OTM puts left after the filters"),
                b.n(s["n_call"], "int", src, "OTM calls left after the filters"),
                need,
            )
        insuff.append({"expiry": e, "why": why})
    raw3d = surface_fig(fitted, False)
    rep3d = None
    if rep and len(rep) == len(fitted):
        rep3d = surface_fig([(s, rep[s["expiry"]]) for s, _ in fitted], True)
    return {
        "smiles": smiles,
        "insuff": insuff,
        "raw3d": _js(raw3d),
        "raw_static": teaser_svg(fitted),
        "rep_static": None
        if rep3d is None
        else teaser_svg([(s, rep[s["expiry"]]) for s, _ in fitted], LABEL),
        "rep3d": None if rep3d is None else _js(rep3d),
        "raw_rcpt": b.rcpt(
            src,
            "raw SVI total variance per fitted expiry, IV = sqrt(w/T), "
            "each expiry clipped to its quoted ln(K/F) range; plotted across as "
            "ln(K/F)/√T (T in years, a display transform only)",
        ),
        "rep_rcpt": b.rcpt(
            src,
            f"{LABEL}: per-date SSVI (Gatheral–Jacquier) fitted to the raw "
            "SVI on the quoted strikes, GJ no-arbitrage conditions enforced "
            "(D-44, D-45)",
            repaired=True,
        ),
        "n_fit": b.n(len(fitted), "int", src, "expiries with an SVI fit", "expiries"),
        "n_insuff": b.n(len(insuff), "int", src, "listed expiries left INSUFFICIENT_DATA"),
    }


def _md_row(text: str, *cells: str) -> list[str]:
    """The cells of the markdown table row whose leading cells equal `cells`."""
    for line in text.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if c[: len(cells)] == list(cells):
            return c
    raise ValueError(f"row {cells} not found")


def _ci(cell: str) -> tuple[float, float, float]:
    m = re.fullmatch(r"(-?[\d.]+) \[(-?[\d.]+), (-?[\d.]+)\]", cell)
    if not m:
        raise ValueError(cell)
    return float(m[1]), float(m[2]), float(m[3])


def study_ctx(root: Path, b: Book, days: list[Day]) -> dict[str, Any]:
    """Study-level results (C, C2, E1). As of the last built date: shown on the latest edition
    and the global pages only, never on a back issue (it would quote the future)."""
    span = f"{days[0].d}..{days[-1].d}"
    c2p, cp, ep = (
        "reports/residual_noise_C2.md",
        "reports/backtest_C.md",
        "reports/repair_E1_cost.csv",
    )
    c2, ctext = (root / c2p).read_text(encoding="utf-8"), (root / cp).read_text(encoding="utf-8")
    s2, sc, se = [fsrc(root, c2p, span)], [fsrc(root, cp, span)], [fsrc(root, ep, span)]
    noise = []
    for rb, label in (
        ("[0.25,0.5)", "A quarter to half a point"),
        ("[0.5,1)", "Half a point to one"),
        ("[1,2)", "One to two points"),
    ):
        r = _md_row(c2, "1", rb, "all")
        frac, lo, hi = _ci(r[-1])
        noise.append(
            {
                "label": label,
                "frac": b.n(
                    frac,
                    "pct",
                    s2,
                    f"mean share of a {rb} vol pt residual gone by "
                    "the next close (frac_1, all volume buckets pooled)",
                ),
                "lo": b.n(lo, "pct", s2, "95% CI low, date-cluster bootstrap, 2000 draws"),
                "hi": b.n(hi, "pct", s2, "95% CI high, date-cluster bootstrap, 2000 draws"),
                "n": b.n(int(r[4]), "int", s2, "quote-days with an outcome at h=1"),
            }
        )
    h1 = re.search(r"\*\*H1 overall: ([^*]+)\.\*\*", c2)
    h2 = re.search(r"\*\*H2: supported in (\d+) of (\d+) bins\.\*\*", c2)
    flags = re.search(r"raised (\d+) mispricing flags", ctext)
    need = re.search(r"at least (\d+) events", ctext)
    if not (h1 and h2 and flags and need) or "**Verdict: not shown.**" not in ctext:
        raise ValueError("study reports changed shape; update study_ctx")
    cost = pd.read_csv(root / ep)
    worst = cost.iloc[int(cost["max_abs_vp"].to_numpy().argmax())]
    n_mis_now = sum(len(d.mis) for d in days)
    allsrc = [s for d in days for s in d.src]
    return {
        "noise": noise,
        "h1": h1[1],
        "h2k": b.n(int(h2[1]), "int", s2, "|r| bins where H2 holds"),
        "h2n": b.n(int(h2[2]), "int", s2, "pre-registered |r| bins"),
        "c_flags": b.n(
            int(flags[1]),
            "int",
            sc,
            "mispricing flags raised on the fit the "
            "backtest ran on (commit 992976d, old id 80adc10; B2 bound)",
            "flags",
        ),
        "c_need": b.n(int(need[1]), "int", sc, "pre-registered minimum number of events"),
        "mis_now": b.n(
            n_mis_now,
            "int",
            allsrc,
            "mispricing flags on the current raw fit, summed over all built dates (mispricing.csv)",
            "flags",
        ),
        "n_days": b.n(len(days), "int", allsrc, "built trade dates, one bhavcopy each", "days"),
        "rep_med": b.n(
            float(cost["rmse_vp"].median()),
            "vp",
            se,
            "median over expiry-slices of RMSE(repaired − raw IV) on quoted strikes",
            "vol pts",
            repaired=True,
        ),
        "rep_worst": b.n(
            float(cost["rmse_vp"].max()),
            "vp",
            se,
            "worst slice RMSE(repaired − raw IV)",
            "vol pts",
            repaired=True,
        ),
        "rep_max": b.n(
            float(worst["max_abs_vp"]),
            "vp",
            se,
            "largest single |repaired − raw| on a quoted strike, all dates",
            "vol pts",
            repaired=True,
        ),
        "rep_max_strike": b.n(
            float(worst["strike_at_max"]),
            "strike",
            se,
            "strike of that largest move",
            repaired=True,
        ),
        "rep_slices": b.n(len(cost), "int", se, "expiry-slices repaired", repaired=True),
    }


def blotter_ctx(root: Path, days: list[Day], b: Book) -> dict[str, Any]:
    arb, wing, mis = [], [], []
    lee = b.n(
        2.0,
        "vp",
        [fsrc(root, "DECISIONS.md", "constant")],
        "Lee's moment formula bound on the wing slope of total variance (D-41)",
    )
    for day in reversed(days):
        src = day.src
        dd = b.n(day.d, "date", src, "trade date of the bhavcopy")
        for v in day.arb:
            arb.append(
                {
                    "date": dd,
                    "expiry": b.n(date.fromisoformat(v["expiry"]), "date", src, "expiry"),
                    "kind": KIND.get(v["kind"], v["kind"]),
                    "k0": b.n(v["k_from"], "k", src, "start of the violating ln(K/F) range"),
                    "k1": b.n(v["k_to"], "k", src, "end of the violating ln(K/F) range"),
                    "size": b.n(
                        v["size"],
                        "sg4",
                        src,
                        "depth of the breach: butterfly = minimum of Durrleman's g(k) "
                        "(negative is a breach); calendar = largest shortfall in total "
                        "variance w(k, T) against the nearer expiry",
                    ),
                }
            )
        for v in day.wing:
            wing.append(
                {
                    "date": dd,
                    "expiry": b.n(date.fromisoformat(v["expiry"]), "date", src, "expiry"),
                    "side": "right" if "right" in v["detail"] else "left",
                    "slope": b.n(
                        2 - v["size"],
                        "vp",
                        src,
                        "SVI asymptotic wing slope b(1±ρ) of total variance; no quotes "
                        "beyond the vertex on this side (D-41)",
                    ),
                    "excess": b.n(
                        -v["size"],
                        "ex",
                        src,
                        "wing slope minus Lee's bound of 2 (D-41)",
                    ),
                }
            )
        for r in day.mis.to_dict("records"):
            mis.append(
                {
                    "date": dd,
                    "expiry": b.n(date.fromisoformat(str(r["expiry"])[:10]), "date", src, "expiry"),
                    "strike": b.n(r["strike"], "strike", src, "strike"),
                    "type": "put" if r["option_type"] == "PE" else "call",
                    "iv": b.n(100 * r["iv"], "vp", src, "IV from the closing price", "vol pts"),
                    "fit": b.n(
                        100 * r["svi_iv"], "vp", src, "raw SVI IV at this strike", "vol pts"
                    ),
                    "resid": b.n(100 * r["resid"], "dvp", src, "IV − SVI IV", "vol pts"),
                }
            )
    allsrc = [s for d in days for s in d.src]
    return {
        "arb": arb,
        "wing": wing,
        "mis": mis,
        "lee": lee,
        "n_arb": b.n(len(arb), "int", allsrc, "arbitrage flags, all built dates", "flags"),
        "n_wing": b.n(len(wing), "int", allsrc, "wing warnings, all built dates", "warnings"),
    }


def archive_ctx(days: list[Day], b: Book, heads: list[tuple[str, str]]) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    prev: Day | None = None
    for day, (_, text) in zip(days, heads, strict=True):
        d_atm = (
            None
            if prev is None or day.m.atm30 is None or prev.m.atm30 is None
            else day.m.atm30 - prev.m.atm30
        )
        src = day.src + (prev.src if prev else [])
        a = b.n(d_atm, "dvp", src, "30-day ATM vol change from the previous built date", "vol pts")
        aa = b.n(None if d_atm is None else abs(d_atm), "vp", src, "size of that change", "vol pts")
        head = Markup(text).format(d_atm=a, d_atm_abs=aa)
        items.append(
            {
                "d": day.d,
                "date": b.n(day.d, "date", day.src, "trade date of the bhavcopy"),
                "head": head,
            }
        )
        prev = day
    xs = [str(d.d) for d in days]
    allsrc = [s for d in days for s in d.src]
    figs = [
        ("ts-atm", "One-month ATM vol", [d.m.atm30 for d in days]),
        ("ts-rr", "Quarter-delta risk reversal", [d.m.rr30 for d in days]),
        ("ts-slope", "Term slope, three months less one", [d.m.slope for d in days]),
    ]
    return {
        "items": list(reversed(items)),
        "figs": [
            {
                "id": i,
                "title": t,
                "fig": _js(series_fig(xs, [None if v is None else round(v, 4) for v in ys], t)),
                "rcpt": b.rcpt(
                    allsrc,
                    f"{t} per built date from the raw fit "
                    "(term_structure.csv), interpolated in T; gaps = not bracketed",
                ),
            }
            for i, t, ys in figs
        ],
        "n_days": b.n(len(days), "int", allsrc, "built trade dates", "days"),
    }


def corrections_ctx(root: Path, days: list[Day], b: Book, st: config.Settings) -> dict[str, Any]:
    toml = [fsrc(root, "volsurface.toml", "constant")]
    cfg = [fsrc(root, "src/volsurface/config.py", "constant")]
    dec = [fsrc(root, "DECISIONS.md", "2026-12-09")]
    d17 = next((d for d in days if str(d.d) == "2026-12-09"), days[-1])
    q = pd.read_parquet(d17.path / "quotes.parquet")
    ex = q[
        (q["strike"] == 23750)
        & (q["option_type"] == "PE")
        & (q["expiry"].astype(str).str[:10] == "2027-01-25")
    ]
    src = d17.src
    c = {
        "d17": b.n(d17.d, "date", src, "trade date of the file the correction was measured on"),
        "cutoff": b.n(
            config.AVAILABLE_AT_TIME.strftime("%H:%M"),
            "str",
            cfg,
            "hour (IST) at which a trade "
            "date's bhavcopy is treated as public (D-04): the 18:00 rule",
        ),
        "min_oi": b.n(
            st.min_oi,
            "int",
            toml,
            "open-interest floor for a quote to enter a fit (D-29)",
            "contracts",
        ),
        "ticks": b.n(st.min_price_ticks, "int", toml, "minimum option price, in ticks", "ticks"),
        "mis_vp": b.n(
            100 * config.MISPRICE_VOL_PTS,
            "int",
            cfg,
            "absolute part of the mispricing threshold (D-12)",
            "vol pts",
        ),
        "mis_sig": b.n(
            config.MISPRICE_SIGMAS,
            "int",
            cfg,
            "robust-σ part of the mispricing threshold (D-12)",
            "σ",
        ),
        "share_all": b.n(
            float(q["flag_theoretical_settle"].mean()),
            "pct",
            src,
            "option rows whose settle differs from close by more than half a tick",
        ),
        "share_traded": b.n(
            float(q[q["volume"] > 0]["flag_theoretical_settle"].mean()),
            "pct",
            src,
            "the same share among rows that traded",
        ),
        "ex_strike": b.n(23750, "strike", src, "strike of the example row"),
        "ex_expiry": b.n(date(2027, 1, 25), "date", src, "expiry of the example row"),
        "ex_close": b.n(
            float(ex["close"].iloc[0]) if len(ex) else None,
            "px",
            src,
            "ClsPric of the example row",
            "₹",
        ),
        "ex_settle": b.n(
            float(ex["settle"].iloc[0]) if len(ex) else None,
            "px",
            src,
            "SttlmPric of the example row (NSE's theoretical price)",
            "₹",
        ),
        "old_block": b.n(
            14.3,
            "d1",
            dec,
            "flat IV block produced by settle prices, recorded "
            "in D-17 (the settle-based fit is no longer built)",
            "%",
        ),
        "old_flags": b.n(
            17,
            "int",
            dec,
            "spurious mispricing flags under settle prices, recorded in D-17",
            "flags",
        ),
        "old_rmse": b.n(
            1.2, "d1", dec, "Jan-25 fit RMSE before the switch, recorded in D-17", "vol pts"
        ),
        "new_rmse": b.n(
            0.17, "frac", dec, "Jan-25 fit RMSE after the switch, recorded in D-17", "vol pts"
        ),
        "n_files": b.n(
            len(days),
            "int",
            [s for d in days for s in d.src],
            "bhavcopy files read, one per built trade date",
            "files",
        ),
    }
    rows = rate_rows(root, days)
    rsrc = [fsrc(root, "data/rates/rates.csv", f"{rows[0]['auction']}..{rows[-1]['auction']}")]
    c["tbill"] = b.n(
        "182-day", "str", rsrc, "tenor of the T-bill whose cut-off yield is the rate", ""
    )
    c["seed_rate"] = b.n(
        "5.45%", "str", dec, "the single seed rate every build used before G0 (D-09, D-22)", ""
    )
    c["last_rate"] = b.n(
        f"{float(rows[-1]['pct']):.2f}%", "str", rsrc, "latest cut-off yield in the table", ""
    )
    gap_bp = round(100 * (max(float(r["pct"]) for r in rows) - 5.45))
    c["gap_bp"] = b.n(
        gap_bp, "int", rsrc + dec, "highest table yield minus the 5.45% seed rate", "bp"
    )
    table = [
        {
            "auction": b.n(
                date.fromisoformat(r["auction"]), "date", rsrc, "auction date of the T-bill"
            ),
            "rate": b.n(f"{float(r['pct']):.4f}%", "str", rsrc, "cut-off yield, RBI press release"),
            "url": r["url"],
        }
        for r in rows
    ]
    return {"c": c, "rates": table}


def rate_rows(root: Path, days: list[Day]) -> list[dict[str, str]]:
    """Dated RBI rates (G0), only rows public by the last built date's 18:00 IST cutoff."""
    import csv

    cut = datetime.combine(days[-1].d, config.AVAILABLE_AT_TIME, tzinfo=config.IST)
    with open(root / "data" / "rates" / "rates.csv", newline="", encoding="utf-8") as fh:
        rows = [
            r for r in csv.DictReader(fh) if datetime.fromisoformat(r["published_at_ist"]) <= cut
        ]
    return [
        {"auction": r["auction_date"], "pct": r["rate_pct"], "url": r["source_url"]}
        for r in sorted(rows, key=lambda r: r["published_at_ist"])
    ]


# ---------- build ----------


def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(WEB / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(LABEL=LABEL, fdate=fdate)
    return env


def build_site(root: Path, out: Path, as_of: datetime, base_url: str | None = None) -> list[Path]:
    """Write the static site; return the HTML pages written. Links are relative unless base_url
    (e.g. "/vol-surface/", "/" or "https://host/path/") is given: then every link starts there."""
    if base_url is not None and not base_url.startswith("/"):
        raise ValueError(f"base_url must start with /, got {base_url!r}")  # Git Bash mangles /x/
    if base_url is not None and not base_url.endswith("/"):
        base_url += "/"
    st = config.load_settings(root / "volsurface.toml")
    days = load_days(root / config.STORE_DIR, as_of)
    if not days:
        raise SystemExit(f"no built date is public as of {as_of.isoformat()}")
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    shutil.copytree(WEB / "static", out / "static")
    shutil.copy(
        Path(plotly.__file__).parent / "package_data" / "plotly.min.js",
        out / "static" / "plotly.min.js",
    )
    env, pages = _env(), []
    latest = days[-1]
    heads = headlines([(d.d, d.m) for d in days], st)

    def page(tpl: str, path: str, rootrel: str, b: Book, n_page: int, **ctx: Any) -> None:
        html = env.get_template(tpl).render(
            root=base_url or rootrel,
            receipts=b.json(),
            folio=n_page,
            latest=latest,
            n_ed=len(days),
            **ctx,
        )
        p = out / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        pages.append(p)

    for i, day in enumerate(days):
        prev = days[i - 1] if i else None
        fb, sb = Book("f"), Book("s")
        study = study_ctx(root, fb, days) if day is latest else None
        fc = front_ctx(day, prev, fb, heads[i], study)
        sc = smile_ctx(day, sb, root, st)
        common = {"day": day, "prev": prev, "ed": i + 1}
        e = f"e/{day.d}/"
        page("front.html", e + "index.html", "../../", fb, 1, here=e, **common, **fc)
        page("smile.html", e + "smile.html", "../../", sb, 2, here=e, **common, **sc)
        if day is latest:
            page("front.html", "index.html", "", fb, 1, here=e, **common, **fc)
        (out / "data" / f"{day.d}.json").write_text(
            json.dumps({**fb.items, **sb.items}, ensure_ascii=False, indent=0), encoding="utf-8"
        )
    globals_: list[tuple[str, str, int, Callable[[Book], dict[str, Any]]]] = [
        (
            "blotter.html",
            "blotter",
            3,
            lambda b: {**blotter_ctx(root, days, b), "s": study_ctx(root, b, days)},
        ),
        ("archive.html", "archive", 4, lambda b: archive_ctx(days, b, heads)),
        ("about.html", "about", 6, lambda b: about_ctx(latest, b)),
        ("masthead.html", "masthead", 7, lambda b: {}),
        (
            "corrections.html",
            "corrections",
            5,
            lambda b: {**corrections_ctx(root, days, b, st), "s": study_ctx(root, b, days)},
        ),
    ]
    for tpl, name, n_page, fn in globals_:
        b = Book(name[0])
        ctx = fn(b)
        page(
            tpl,
            f"{name}.html",
            "",
            b,
            n_page,
            here=f"e/{latest.d}/",
            day=latest,
            ed=len(days),
            prev=None,
            **ctx,
        )
        (out / "data" / f"{name}.json").write_text(
            json.dumps(b.items, ensure_ascii=False), encoding="utf-8"
        )
    return pages
