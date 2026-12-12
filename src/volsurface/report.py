"""One self-contained HTML report per trade date (plotly.js inlined once)."""

from __future__ import annotations

import html
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from volsurface.outputs import provenance_header, summary_record, violations_record
from volsurface.surface import Surface

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:24px auto;max-width:1200px;
color:#1d1d1f;line-height:1.45;padding:0 16px}
h1{font-size:1.6rem;margin-bottom:4px}h2{font-size:1.2rem;margin-top:36px;
border-bottom:1px solid #ddd;padding-bottom:4px}
table{border-collapse:collapse;font-size:.82rem;margin:8px 0}
th,td{border:1px solid #ddd;padding:3px 7px;text-align:right}th{background:#f4f4f6}
.meta{color:#555;font-size:.9rem}.note{color:#555;font-size:.85rem}
footer{margin-top:40px;font-size:.8rem;color:#444;border-top:1px solid #ddd;padding-top:12px}
code{font-size:.8rem}
"""


def _fig_html(fig: go.Figure, first: bool, div_id: str) -> str:
    # fixed div ids: plotly's default is a random uuid, which breaks byte-identical reports
    return str(fig.to_html(full_html=False, include_plotlyjs=first, div_id=div_id))


def _table(df: pd.DataFrame, floatfmt: str = "{:.4f}") -> str:
    if df.empty:
        return "<p class='note'>None.</p>"
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].astype(str)
    return str(out.to_html(index=False, float_format=floatfmt.format, na_rep="", escape=True))


def surface_fig(s: Surface) -> go.Figure:
    fitted = [sl for sl in s.fitted() if sl.fit is not None]
    if not fitted:
        return go.Figure(
            layout={"title": "No expiry fitted on this date (see Expiries not fitted)"}
        )
    k = np.linspace(
        float(np.median([sl.k_min for sl in fitted])),
        float(np.median([sl.k_max for sl in fitted])),
        61,
    )
    T = np.array([sl.T for sl in fitted])
    # only draw each slice where it is supported by quotes (no wing extrapolation)
    Z = np.vstack(
        [
            np.where((k >= sl.k_min) & (k <= sl.k_max), sl.fit.params.iv(k, sl.T) * 100, np.nan)
            for sl in fitted
            if sl.fit is not None
        ]
    )
    used = s.quotes[s.quotes["use_in_fit"]]
    fig = go.Figure(
        [
            go.Surface(
                x=k,
                y=T,
                z=Z,
                colorscale="Viridis",
                opacity=0.85,
                name="SVI",
                colorbar={"title": "IV %"},
            ),
            go.Scatter3d(
                x=used["k"],
                y=used["T"],
                z=used["iv"] * 100,
                mode="markers",
                marker={"size": 2, "color": "black"},
                name="market",
                text=used["row_id"],
                hovertemplate="%{text}<br>k=%{x:.4f} T=%{y:.4f}<br>IV=%{z:.2f}%<extra></extra>",
            ),
        ]
    )
    fig.update_layout(
        height=620,
        margin={"l": 0, "r": 0, "t": 30, "b": 0},
        scene={"xaxis_title": "k = ln(K/F)", "yaxis_title": "T (years)", "zaxis_title": "IV %"},
    )
    return fig


def smiles_fig(s: Surface) -> go.Figure:
    fitted = [sl for sl in s.fitted() if sl.fit is not None]
    if not fitted:
        return go.Figure(layout={"title": "No expiry fitted on this date"})
    cols = 3
    rows = math.ceil(len(fitted) / cols)
    fig = make_subplots(
        rows=rows,
        cols=cols,
        subplot_titles=[
            f"{sl.expiry:%d-%b-%y} · {sl.T * 365:.0f}d · {sl.forward_method}" for sl in fitted
        ],
        vertical_spacing=0.32 / max(rows, 1),
    )
    flagged = set(s.mispricing["row_id"]) if not s.mispricing.empty else set()
    for i, sl in enumerate(fitted):
        assert sl.fit is not None
        r, c = i // cols + 1, i % cols + 1
        q = s.quotes[(s.quotes["expiry"] == sl.expiry) & s.quotes["otm"] & s.quotes["iv"].notna()]
        span = sl.k_max - sl.k_min
        kk = np.linspace(sl.k_min - 0.25 * span, sl.k_max + 0.25 * span, 200)
        show = i == 0
        for name, sub, color in (
            ("excluded", q[~q["use_in_fit"]], "#bbb"),
            ("used in fit", q[q["use_in_fit"]], "#1f6fb2"),
        ):
            fig.add_trace(
                go.Scatter(
                    x=sub["strike"],
                    y=sub["iv"] * 100,
                    mode="markers",
                    name=name,
                    marker={"size": 5, "color": color},
                    legendgroup=name,
                    showlegend=show,
                    text=sub["row_id"],
                    hovertemplate="K=%{x}<br>IV=%{y:.2f}%<br>%{text}<extra></extra>",
                ),
                row=r,
                col=c,
            )
        mp = q[q["row_id"].isin(flagged)]
        fig.add_trace(
            go.Scatter(
                x=mp["strike"],
                y=mp["iv"] * 100,
                mode="markers",
                name="mispricing flag",
                legendgroup="mp",
                showlegend=show,
                marker={"size": 10, "color": "red", "symbol": "x"},
            ),
            row=r,
            col=c,
        )
        fig.add_trace(
            go.Scatter(
                x=sl.F * np.exp(kk),
                y=sl.fit.params.iv(kk, sl.T) * 100,
                mode="lines",
                name="SVI",
                legendgroup="svi",
                showlegend=show,
                line={"color": "#d9480f"},
            ),
            row=r,
            col=c,
        )
    fig.update_layout(height=290 * rows, margin={"t": 40})
    fig.update_annotations(font_size=12)
    fig.update_yaxes(title_text="IV %", col=1)
    return fig


def term_fig(s: Surface) -> go.Figure:
    t = s.term
    if t.empty:
        return go.Figure(layout={"title": "No expiry fitted on this date"})
    fig = make_subplots(rows=1, cols=2, subplot_titles=["ATM IV (k = 0)", "25Δ RR and BF"])
    fig.add_trace(
        go.Scatter(x=t["expiry"], y=t["atm_iv"] * 100, mode="lines+markers", name="ATM IV %"),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=t["expiry"], y=t["rr25"] * 100, mode="lines+markers", name="RR25 (vol pts)"),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Scatter(x=t["expiry"], y=t["bf25"] * 100, mode="lines+markers", name="BF25 (vol pts)"),
        row=1,
        col=2,
    )
    fig.update_layout(height=380, margin={"t": 40})
    return fig


def unfitted(s: Surface) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "expiry": str(sl.expiry.date()),
                "days": sl.T * 365,
                "forward": sl.forward_method,
                "status": sl.status,
                "reason": sl.reason,
                "n_put": sl.extra.get("n_put"),
                "n_call": sl.extra.get("n_call"),
                "n_pairs": sl.extra.get("n_pairs"),
            }
            for sl in s.slices
            if sl.fit is None
        ]
    )


def lee_counts(s: Surface) -> str:
    w = [v.wing_support for _, v in s.violations if v.kind == "lee_wing"]
    return f"{w.count('PINNED')} PINNED, {w.count('EXTRAPOLATED')} EXTRAPOLATED"


def rate_line(s: Surface) -> str:
    r = s.rate_row
    if r is None:
        return f"Rate: constant {s.r:.4%} from config (no rates file)."
    return html.escape(
        f"Rate: {r['rate_pct']}% {r['instrument']}, auction {r['auction_date']}, published "
        f"{r['published_at_ist']}, {r['file']} line {r['line']}, sha256 {r['sha256']}."
    )


def render(s: Surface, as_of: datetime) -> str:
    summ = summary_record(s)
    prov = provenance_header(s)
    term = (
        s.term[
            [
                "expiry",
                "T",
                "F",
                "forward_method",
                "n",
                "rmse_vol",
                "atm_iv",
                "rr25",
                "bf25",
                "a",
                "b",
                "rho",
                "m",
                "sigma",
            ]
        ]
        if not s.term.empty
        else s.term
    )
    viol = pd.DataFrame(violations_record(s))
    if not viol.empty:
        viol["row_ids"] = viol["row_ids"].map(len).astype(str) + " rows"
    mis = s.mispricing.copy()
    par = (
        s.parity[s.parity["both_liquid"]]
        .groupby("expiry")
        .agg(
            n=("parity_resid_bp", "size"),
            forward=("forward_method", "first"),
            mean_bp=("parity_resid_bp", "mean"),
            max_abs_bp=("parity_resid_bp", lambda x: x.abs().max()),
        )
        .reset_index()
        if not s.parity.empty
        else pd.DataFrame()
    )
    files = "".join(
        f"<li><code>{html.escape(f['source_file'])}</code> from "
        f"<code>{html.escape(f['source_url'])}</code><br>sha256 <code>{f['source_sha256']}</code>"
        "</li>"
        for f in prov["source_files"]
    )
    a = summ["arbitrage"]
    rmse = summ["rmse_vol_mean"]
    rmse_txt = f"{rmse * 100:.2f}" if rmse is not None else "n/a"
    parts = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        f"<title>NIFTY vol surface {summ['trade_date']}</title><style>{CSS}</style></head><body>",
        f"<h1>NIFTY volatility surface — {summ['trade_date']}</h1>",
        f"<p class='meta'>As of {html.escape(as_of.isoformat(timespec='seconds'))} · "
        "data public at "
        f"{prov['available_at']} · r = {s.r:.2%} · {summ['n_expiries_fitted']} expiries fitted · "
        f"{summ['n_used_in_fit']} of {summ['n_option_rows']} option rows used · mean fit RMSE "
        f"{rmse_txt} vol pts · arbitrage flags: {a['butterfly']} butterfly, {a['calendar']} "
        f"calendar, {a['lee_wing']} Lee wing, {a['negative_variance']} negative variance · "
        f"{summ['n_mispricing']} mispricing flags</p>",
        "<h2>Surface (raw SVI per expiry)</h2>",
        _fig_html(surface_fig(s), True, "fig-surface"),
        "<p class='note'>IV from Black-76 on the forward of each expiry; SVI fitted to OTM "
        "close prices. Market points shown are those used in the fit.</p>",
        "<h2>Smiles with SVI overlay</h2>",
        _fig_html(smiles_fig(s), False, "fig-smiles"),
        "<h2>Term structure</h2>",
        _fig_html(term_fig(s), False, "fig-term"),
        _table(term),
        "<h2>Arbitrage flags</h2><p class='note'>Butterfly: Durrleman g(k) &lt; 0 on the "
        "slice's data range ±25%. Calendar: total variance falls between consecutive expiries "
        "on their common data range. Flags only; nothing is repaired. Size = most negative g, "
        "or total-variance shortfall, or wing-slope excess. Lee flags carry wing_support: "
        "PINNED when that side has ≥ 3 fitted quotes beyond the SVI vertex, else EXTRAPOLATED "
        f"(the slope is not observed in the data). Lee flags: {lee_counts(s)}.</p>",
        _table(viol, "{:.6g}"),
        "<h2>Mispricing flags</h2><p class='note'>|market IV − SVI IV| above 2 vol points and "
        "above 2 robust σ of that expiry's residuals.</p>",
        _table(mis),
        "<h2>Expiries not fitted</h2><p class='note'>Shown with counts and reason; no fit, "
        "no arbitrage checks and no mispricing flags for these (D-24).</p>",
        _table(unfitted(s), "{:.1f}"),
        "<h2>Exclusion ledger</h2><p class='note'>Per expiry, OTM rows hit by each reason "
        "(a row can hit several), rows outside the no-arbitrage price bounds, and rows used. "
        "Thresholds: volsurface.toml.</p>",
        _table(s.ledger, "{:.0f}"),
        "<h2>Put-call parity residuals (liquid strikes)</h2><p class='note'>C − P − "
        "e<sup>−rT</sup>(F − K) in basis points of F. Near zero by construction for "
        "parity-forward expiries.</p>",
        _table(par, "{:.3f}"),
        f"<footer><b>Provenance.</b> Trade date {summ['trade_date']}, available at "
        f"{prov['available_at']} (D-04). Sources:<ul>{files}</ul>Every IV, SVI fit, Greek and "
        "flag links back to a <code>row_id</code> = <code>source_file#line</code> in "
        "<code>data/store/surface/&lt;date&gt;/</code>. Greeks are sticky-strike (D-16). "
        f"{rate_line(s)} "
        "Decisions: DECISIONS.md.</footer></body></html>",
    ]
    return "".join(parts)


def write_report(s: Surface, as_of: datetime, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{s.trade_date.date()}.html"
    p.write_text(render(s, as_of), encoding="utf-8")
    return p
