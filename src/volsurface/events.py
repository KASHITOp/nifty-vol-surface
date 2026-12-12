"""Phase C: lookahead-free event study of mispricing flags (rules fixed in reports/C_prereg.md).

Separate from the surface pipeline. It reads the per-date surface outputs
(store/surface/<date>/quotes.parquet) only through load_surface_asof, which drops anything
not public by the as-of time. Decisions at date t (events and both control sets) use only
data public by t 18:00 IST. Outcomes at t+h read only date t+h's own surface; the only thing
they take from date t is r_t.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from volsurface.analytics import residuals
from volsurface.config import MISPRICE_SIGMAS, MISPRICE_VOL_PTS
from volsurface.ingest import available_at_for

KEY = ["expiry", "strike", "option_type"]
HORIZONS = (1, 2, 3, 5)
DEDUPE_DAYS = 5
NEAR_LO = 0.7
MONEYNESS_STEP = 0.025
N_MATCHED = 3
N_BOOT, SEED = 2000, 20261212
COLS = [
    "trade_date",
    *KEY,
    "k",
    "T",
    "volume",
    "oi",
    "r_t",
    "thr",
    "flag",
    "row_id",
    "source_file",
    "source_sha256",
]


def surface_dates(store: Path) -> list[date]:
    """The trading-day calendar: dates with a built surface (directory names only)."""
    return sorted(date.fromisoformat(p.name) for p in (store / "surface").iterdir() if p.is_dir())


def load_surface_asof(store: Path, as_of: datetime, trade_date: date | None = None) -> pd.DataFrame:
    """Per-date surface quotes public by as_of. With trade_date, read only that date's file."""
    dirs = sorted(p for p in (store / "surface").iterdir() if p.is_dir())
    if trade_date is not None:
        dirs = [p for p in dirs if p.name == str(trade_date)]
    frames = [pd.read_parquet(p / "quotes.parquet") for p in dirs]
    if not frames:
        return pd.DataFrame()
    q = pd.concat(frames, ignore_index=True)
    return q[q["available_at"] <= as_of].reset_index(drop=True)  # the no-lookahead guard


def residual_panel(
    q: pd.DataFrame, vol_pts: float = MISPRICE_VOL_PTS, n_sigma: float = MISPRICE_SIGMAS
) -> pd.DataFrame:
    """Fitted rows with r_t and threshold in vol pts, flag per the pipeline's own rule,
    each date's thresholds from that date alone."""
    if q.empty:
        return pd.DataFrame(columns=COLS)
    out = pd.concat(
        [residuals(g, vol_pts, n_sigma) for _, g in q.groupby("trade_date", sort=True)],
        ignore_index=True,
    )
    out["r_t"] = out["resid"] * 100
    out["thr"] = out["threshold"] * 100
    return out[COLS].sort_values(["trade_date", *KEY]).reset_index(drop=True)


def _tercile(x: pd.Series) -> pd.Series:
    return pd.Series(np.floor(3 * (x.rank(method="first") - 1) / len(x)).astype(int), index=x.index)


def decisions_asof(
    store: Path,
    as_of: datetime,
    vol_pts: float = MISPRICE_VOL_PTS,
    n_sigma: float = MISPRICE_SIGMAS,
) -> tuple[pd.DataFrame, int]:
    """Events, matched controls and near-miss controls for every date public by as_of.
    Returns (observations with column `group`, raw flag count)."""
    p = residual_panel(load_surface_asof(store, as_of), vol_pts, n_sigma)
    if p.empty:
        return p.assign(group=pd.Series(dtype=str), event_id=pd.Series(dtype=int)), 0
    cal = {d: i for i, d in enumerate(sorted(p["trade_date"].unique()))}
    flags = p[p["flag"]].sort_values(["trade_date", *KEY])
    starts: list[int] = []
    for _, g in flags.groupby(KEY, sort=True):
        last = None
        for i, t in zip(g.index, g["trade_date"], strict=True):
            if last is None or cal[t] - cal[last] > DEDUPE_DAYS:  # prereg: not chained
                starts.append(i)
                last = t
    ev = p.loc[sorted(starts)].assign(group="event")
    ev["event_id"] = range(len(ev))
    obs = [ev]
    for t, day in p.groupby("trade_date", sort=True):
        day = day.assign(
            mb=np.floor(day["k"] / MONEYNESS_STEP).astype(int),
            vt=_tercile(day["volume"]),
            ot=_tercile(day["oi"]),
        )
        un = day[~day["flag"]]
        near = un[(un["r_t"].abs() >= NEAR_LO * un["thr"]) & (un["r_t"].abs() < un["thr"])]
        obs.append(near.drop(columns=["mb", "vt", "ot"]).assign(group="near_miss", event_id=-1))
        for i in ev.index[ev["trade_date"] == t]:
            e, me = ev.loc[i], day.loc[i]  # ev keeps the panel index
            c = un[(un["expiry"] == e["expiry"]) & (un["option_type"] == e["option_type"])]
            c = c.assign(
                d1=(c["mb"] - me["mb"]).abs(),
                d2=(c["vt"] - me["vt"]).abs() + (c["ot"] - me["ot"]).abs(),
                d3=(c["k"] - me["k"]).abs(),
            ).sort_values(["d1", "d2", "d3", "strike"])
            obs.append(
                c.head(N_MATCHED)
                .drop(columns=["mb", "vt", "ot", "d1", "d2", "d3"])
                .assign(group="matched", event_id=e["event_id"])
            )
    out = pd.concat(obs, ignore_index=True)
    return out.sort_values(["group", "trade_date", *KEY]).reset_index(drop=True), len(flags)


def outcomes(store: Path, obs: pd.DataFrame, cal: list[date]) -> pd.DataFrame:
    """r_{t+h} for each observation from date t+h's own surface. Status per horizon:
    ok | beyond (t+h past the last date) | absent (contract not in t+h's universe)."""
    out = obs.copy()
    pos = {d: i for i, d in enumerate(cal)}
    cache: dict[date, dict[tuple[object, ...], float]] = {}

    def at(d: date) -> dict[tuple[object, ...], float]:
        if d not in cache:
            p = residual_panel(load_surface_asof(store, available_at_for(d), trade_date=d))
            cache[d] = {tuple(r[:3]): r[3] for r in p[[*KEY, "r_t"]].itertuples(index=False)}
        return cache[d]

    for h in HORIZONS:
        vals, status = [], []
        for t, key in zip(obs["trade_date"], obs[KEY].itertuples(index=False), strict=True):
            i = pos[pd.Timestamp(t).date()] + h
            if i >= len(cal):
                vals.append(math.nan)
                status.append("beyond")
                continue
            v = at(cal[i]).get(tuple(key))
            vals.append(math.nan if v is None else v)
            status.append("absent" if v is None else "ok")
        out[f"r_h{h}"] = vals
        out[f"st_h{h}"] = status
        out[f"R_h{h}"] = -np.sign(out["r_t"]) * (out[f"r_h{h}"] - out["r_t"])
        out[f"frac_h{h}"] = out[f"R_h{h}"] / out["r_t"].abs()
    return out


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - hw, c + hw


def _by_date(df: pd.DataFrame, col: str, dates: np.ndarray) -> list[np.ndarray]:
    g = {d: v[col].to_numpy(float) for d, v in df.groupby("trade_date")}
    return [g.get(d, np.empty(0)) for d in dates]


def _draws(n_dates: int) -> np.ndarray:
    """Cluster bootstrap draws: N_BOOT rows of date indices, resampled with replacement."""
    return np.random.default_rng(SEED).integers(0, n_dates, size=(N_BOOT, n_dates))


def _ci(xs: list[float]) -> tuple[float, float]:
    a = np.asarray([x for x in xs if not math.isnan(x)])
    if a.size == 0:
        return math.nan, math.nan
    lo, hi = np.percentile(a, [2.5, 97.5])
    return float(lo), float(hi)


def summarize(obs: pd.DataFrame, group: str, h: int) -> dict[str, float | int | str]:
    """Headline numbers for one group and horizon (prereg statistics)."""
    g = obs[obs["group"] == group]
    ok = g[g[f"st_h{h}"] == "ok"]
    n, hits = len(ok), int((ok[f"R_h{h}"] > 0).sum())
    lo, hi = wilson(hits, n)
    row: dict[str, float | int | str] = {
        "group": group,
        "h": h,
        "n_obs": len(g),
        "n": n,
        "beyond": int((g[f"st_h{h}"] == "beyond").sum()),
        "absent": int((g[f"st_h{h}"] == "absent").sum()),
        "hit": hits / n if n else math.nan,
        "hit_lo": lo,
        "hit_hi": hi,
    }
    dates = ok["trade_date"].unique()
    for name, col, f in (
        ("mean_R", f"R_h{h}", np.mean),
        ("median_R", f"R_h{h}", np.median),
        ("mean_frac", f"frac_h{h}", np.mean),
    ):
        row[name] = float(f(ok[col])) if n else math.nan
        vals = _by_date(ok, col, dates)
        boot = (
            [float(f(np.concatenate([vals[i] for i in d]))) for d in _draws(len(dates))]
            if n
            else []
        )
        row[f"{name}_lo"], row[f"{name}_hi"] = _ci(boot)
    return row


def difference(
    obs: pd.DataFrame, control: str, h: int, treated: str = "event", col: str = "R"
) -> dict[str, float | int | str]:
    """treated - control mean of {col}_h{h}, CI from one date bootstrap over the union of dates."""
    v = f"{col}_h{h}"
    ok = obs[(obs[f"st_h{h}"] == "ok") & obs["group"].isin([treated, control])]
    e, c = ok[ok["group"] == treated], ok[ok["group"] == control]
    point = float(e[v].mean() - c[v].mean()) if len(e) and len(c) else math.nan
    dates = ok["trade_date"].unique()
    ev, cv = _by_date(e, v, dates), _by_date(c, v, dates)
    diffs, dropped = [], 0
    for d in _draws(len(dates)) if len(ok) else []:
        se, sc = np.concatenate([ev[i] for i in d]), np.concatenate([cv[i] for i in d])
        if se.size == 0 or sc.size == 0:
            dropped += 1
            continue
        diffs.append(float(se.mean() - sc.mean()))
    lo, hi = _ci(diffs)
    return {"control": control, "h": h, "diff": point, "lo": lo, "hi": hi, "dropped": dropped}


def works(obs: pd.DataFrame) -> tuple[bool, list[str]]:
    """Prereg rule: event - near-miss mean R_h > 0 with CI lower bound > 0 at h=1 and h=3,
    with >= 10 deduped events having an outcome at each."""
    ok, why = True, []
    for h in (1, 3):
        n = summarize(obs, "event", h)["n"]
        d = difference(obs, "near_miss", h)
        good = int(n) >= 10 and float(d["lo"]) > 0  # nan > 0 is False
        ok &= good
        why.append(
            f"h={h}: events with outcome {n}, diff {d['diff']:.3f} [{d['lo']:.3f}, "
            f"{d['hi']:.3f}] -> {'pass' if good else 'fail'}"
        )
    return ok, why
