"""C2: residual noise study (rules fixed in reports/C2_prereg.md). A data-quality measurement of
how much SVI residuals on bhavcopy closes revert day to day; not a trading claim.

Reads the per-date surfaces only through events.load_surface_asof (as-of guard). The bin and
bucket of an observation come from r_t and volume at t alone, with fixed edges (no quantiles).
"""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from volsurface import events

H = (1, 3)
R_EDGES = [0.0, 0.25, 0.5, 1.0, 2.0, math.inf]
R_BINS = ["[0,0.25)", "[0.25,0.5)", "[0.5,1)", "[1,2)", "[2,inf)"]
LIQ_EDGES = [0.5, 10.5, 100.5, 1000.5, math.inf]  # integer volume 1-10, 11-100, 101-1000, >1000
LIQ = ["1-10", "11-100", "101-1000", ">1000"]


def observations(store: Path, as_of: datetime) -> tuple[pd.DataFrame, dict[str, int]]:
    """Universe rows public by as_of with r_t, |r| bin and volume bucket; plus exclusion counts."""
    p = events.residual_panel(events.load_surface_asof(store, as_of))
    dropped = {"r_t == 0": int((p["r_t"] == 0).sum()), "volume < 1": int((p["volume"] < 1).sum())}
    p = p[(p["r_t"] != 0) & (p["volume"] >= 1)].copy()
    p["r_bin"] = pd.cut(p["r_t"].abs(), R_EDGES, right=False, labels=R_BINS).astype(str)
    p["liq"] = pd.cut(p["volume"], LIQ_EDGES, labels=LIQ).astype(str)
    return p.reset_index(drop=True), dropped


def with_outcomes(store: Path, obs: pd.DataFrame) -> pd.DataFrame:
    return events.outcomes(store, obs, events.surface_dates(store))


def _cell(obs: pd.DataFrame, b: str, liq: str, h: int) -> dict[str, object]:
    sub = obs[(obs["r_bin"] == b) & ((obs["liq"] == liq) | (liq == "all"))].assign(group="x")
    s = events.summarize(sub, "x", h)
    ok = sub[sub[f"st_h{h}"] == "ok"]
    return {
        "r_bin": b,
        "liq": liq,
        "h": h,
        "n_obs": s["n_obs"],
        "n": s["n"],
        "n_contracts": int(ok[events.KEY].drop_duplicates().shape[0]),
        "n_dates": int(ok["trade_date"].nunique()),
        "beyond": s["beyond"],
        "absent": s["absent"],
        "mean_R": s["mean_R"],
        "mean_R_lo": s["mean_R_lo"],
        "mean_R_hi": s["mean_R_hi"],
        "mean_frac": s["mean_frac"],
        "mean_frac_lo": s["mean_frac_lo"],
        "mean_frac_hi": s["mean_frac_hi"],
    }


def headline(obs: pd.DataFrame) -> pd.DataFrame:
    """|r| bin x liquidity bucket (plus the pooled 'all' used by H1) x h."""
    return pd.DataFrame([_cell(obs, b, liq, h) for h in H for b in R_BINS for liq in [*LIQ, "all"]])


def h1(head: pd.DataFrame) -> pd.DataFrame:
    t = head[(head["liq"] == "all") & (head["h"] == 1)][
        ["r_bin", "n", "mean_frac", "mean_frac_lo", "mean_frac_hi"]
    ].copy()
    t["H1"] = np.where(t["mean_frac_lo"] > 0, "supported", "not supported")
    return t.reset_index(drop=True)


def h2(obs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for b in R_BINS:
        sub = obs[(obs["r_bin"] == b) & obs["liq"].isin([LIQ[0], LIQ[-1]])]
        sub = sub.assign(group=np.where(sub["liq"] == LIQ[0], "low", "high"))
        d = events.difference(sub, "high", 1, treated="low", col="frac")
        rows.append(
            {
                "r_bin": b,
                "n_low": int(((sub.group == "low") & (sub.st_h1 == "ok")).sum()),
                "n_high": int(((sub.group == "high") & (sub.st_h1 == "ok")).sum()),
                "diff_frac_low_minus_high": d["diff"],
                "lo": d["lo"],
                "hi": d["hi"],
                "dropped_draws": d["dropped"],
                "H2": "supported" if float(d["lo"]) > 0 else "not supported",
            }
        )
    return pd.DataFrame(rows)
