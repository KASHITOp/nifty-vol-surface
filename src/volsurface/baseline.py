"""Machine-readable snapshots of full-date builds, for before/after comparisons.

One JSON per trade date: forward, status, SVI params, fit RMSE, objective, CP_GAP, the fitted
and market IV on every quoted strike used, every flag, and the build runtime.
"""

from __future__ import annotations

import csv
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from volsurface import config
from volsurface.ingest import load_asof
from volsurface.surface import Surface, build_surface, fit_weights


def build_cutoff(d: date) -> datetime:
    """Non-negotiable 1: a build for date t sees only inputs public by t 18:00 IST."""
    return datetime.combine(d, config.AVAILABLE_AT_TIME, tzinfo=config.IST)


def _f(x: Any) -> Any:
    return None if isinstance(x, float) and not math.isfinite(x) else x


def snapshot(s: Surface, runtime_s: float) -> dict[str, Any]:
    q = s.quotes
    gap = {
        e: (g, n) for e, g, n in s.cp_gap[["expiry", "cp_gap_vp", "n_cp"]].itertuples(index=False)
    }
    expiries = []
    for sl in s.slices:
        e: dict[str, Any] = {
            "expiry": str(sl.expiry.date()),
            "T": sl.T,
            "forward": sl.F,
            "forward_method": sl.forward_method,
            "status": sl.status,
            "cp_gap_vp": _f(float(gap[sl.expiry][0])) if sl.expiry in gap else None,
            "n_cp": int(gap[sl.expiry][1]) if sl.expiry in gap else 0,
        }
        e |= {k: v for k, v in getattr(sl, "extra", {}).items()}
        if sl.fit is not None:
            g = q[(q["expiry"] == sl.expiry) & q["use_in_fit"]].sort_values("k")
            wt = fit_weights(g, s.r)
            wt = wt / wt.sum()
            w, wm = g["w"].to_numpy(), sl.fit.params.w(g["k"].to_numpy())
            e |= {
                "n": sl.fit.n,
                "rmse_vol": sl.fit.rmse_sqrtw / math.sqrt(sl.T),
                "objective": float(np.sum(wt * ((wm - w) / np.mean(w)) ** 2)),
                "svi": sl.fit.params.as_dict(),
                "k": g["k"].round(12).tolist(),
                "strike": g["strike"].tolist(),
                "mkt_iv": g["iv"].tolist(),
                "fit_iv": sl.fit.params.iv(g["k"].to_numpy(), sl.T).tolist(),
            }
        expiries.append(e)
    flags: list[dict[str, Any]] = [
        {
            "type": v.kind,
            "expiry": str(exp.date()) if exp is not None else None,
            "strike": None,
            "option_type": None,
            "metric": _f(v.size),
            "k_worst": _f(v.k_worst),
            "detail": v.detail,
        }
        for exp, v in s.violations
    ]
    mis = [{str(k): v for k, v in r.items()} for r in s.mispricing.to_dict("records")]
    flags += [
        {
            "type": "mispricing",
            "expiry": str(pd.Timestamp(r["expiry"]).date()),
            "strike": float(r["strike"]),
            "option_type": str(r["option_type"]),
            "metric": float(r["resid"]),
            "k_worst": None,
            "detail": str(r["row_id"]),
        }
        for r in mis
    ]
    return {
        "trade_date": str(s.trade_date.date()),
        "runtime_s": runtime_s,
        "r": s.r,
        "rate_row": getattr(s, "rate_row", None),
        "source_files": sorted(set(q["source_file"])),
        "source_sha256": sorted(set(q["source_sha256"])),
        "expiries": expiries,
        "flags": flags,
    }


def _one(job: tuple[str, str, dict[str, Any]]) -> dict[str, Any]:
    root, d_iso, kw = job
    d = date.fromisoformat(d_iso)
    t0 = time.perf_counter()
    rows = load_asof(Path(root) / config.STORE_DIR, build_cutoff(d))
    day = rows[rows["trade_date"].dt.date == d]
    s = build_surface(day, **kw)
    return snapshot(s, time.perf_counter() - t0)


def all_dates(root: Path) -> list[date]:
    return sorted(
        date.fromisoformat(p.stem) for p in (root / config.STORE_DIR / "nifty_fo").glob("*.parquet")
    )


def run(
    root: Path,
    out_dir: Path,
    workers: int = 4,
    dates: list[date] | None = None,
    build_kwargs: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    jobs = [(str(root), d.isoformat(), build_kwargs or {}) for d in (dates or all_dates(root))]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        snaps = list(ex.map(_one, jobs))
    write(snaps, out_dir)
    return snaps


def write(snaps: list[dict[str, Any]], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for sn in snaps:
        (out_dir / f"{sn['trade_date']}.json").write_text(json.dumps(sn, indent=1, sort_keys=True))
    ecols = [
        "trade_date",
        "expiry",
        "status",
        "forward_method",
        "forward",
        "n",
        "rmse_vol",
        "objective",
        "cp_gap_vp",
        "n_cp",
        "a",
        "b",
        "rho",
        "m",
        "sigma",
    ]
    with open(out_dir / "expiries.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ecols, extrasaction="ignore")
        w.writeheader()
        for sn in snaps:
            for e in sn["expiries"]:
                w.writerow({"trade_date": sn["trade_date"], **e, **e.get("svi", {})})
    fcols = ["trade_date", "type", "expiry", "strike", "option_type", "metric", "k_worst", "detail"]
    with open(out_dir / "flags.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fcols)
        w.writeheader()
        for sn in snaps:
            for f in sn["flags"]:
                w.writerow({"trade_date": sn["trade_date"], **f})
    with open(out_dir / "runtime.csv", "w", newline="") as fh:
        rw = csv.writer(fh)
        rw.writerow(["trade_date", "runtime_s"])
        for sn in snaps:
            rw.writerow([sn["trade_date"], f"{sn['runtime_s']:.2f}"])


if __name__ == "__main__":
    import sys

    # usage: python -m volsurface.baseline <out_dir> [workers] [root]
    out = Path(sys.argv[1])
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    run(Path(sys.argv[3]) if len(sys.argv) > 3 else Path("."), out, workers)
    print("wrote", out)
