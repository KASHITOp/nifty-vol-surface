"""Persist a built surface: quotes, SVI params, flags and summary, all with provenance."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from volsurface.surface import Surface


def _clean(x: Any) -> Any:
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, pd.Timestamp):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def provenance_header(s: Surface) -> dict[str, Any]:
    q = s.quotes
    files = q[["source_file", "source_url", "source_sha256"]].drop_duplicates().to_dict("records")
    return {
        "trade_date": str(s.trade_date.date()),
        "available_at": s.available_at.isoformat(),
        "source_files": files,
        "r": s.r,
        "rate_row": s.rate_row,
    }


def slices_record(s: Surface) -> list[dict[str, Any]]:
    out = []
    for sl in s.slices:
        rec: dict[str, Any] = {
            "expiry": str(sl.expiry.date()),
            "T": sl.T,
            "F": sl.F,
            "forward_method": sl.forward_method,
            "status": sl.status,
            "reason": sl.reason,
            **sl.extra,
            "k_range": [sl.k_min, sl.k_max],
            **sl.provenance(),
        }
        if sl.fit is not None:
            rec |= {
                "svi": sl.fit.params.as_dict(),
                "n": sl.fit.n,
                "rmse_vol": sl.fit.rmse_sqrtw / math.sqrt(sl.T),
                "fit_converged": sl.fit.success,
            }
        out.append(rec)
    return out


def violations_record(s: Surface) -> list[dict[str, Any]]:
    rows = {sl.expiry: sl.row_ids for sl in s.slices}
    return [
        {
            "expiry": str(e.date()) if e is not None else None,
            **v.as_dict(),
            "category": "WING_WARNING" if v.wing_warning else "arbitrage",
            "row_ids": rows.get(e, []) if e is not None else [],
        }
        for e, v in s.violations
    ]


def summary_record(s: Surface) -> dict[str, Any]:
    kinds = [v.kind for _, v in s.violations if not v.wing_warning]
    rmse = [sl.fit.rmse_sqrtw / math.sqrt(sl.T) for sl in s.fitted() if sl.fit is not None]
    return {
        "trade_date": str(s.trade_date.date()),
        "available_at": s.available_at.isoformat(),
        "source_files": s.source_files,
        "n_option_rows": len(s.quotes),
        "n_used_in_fit": int(s.quotes["use_in_fit"].sum()),
        "n_expiries_fitted": len(s.fitted()),
        "rmse_vol_mean": sum(rmse) / len(rmse) if rmse else None,
        "rmse_vol_max": max(rmse) if rmse else None,
        "rmse_vol_by_expiry": {
            str(sl.expiry.date()): sl.fit.rmse_sqrtw / math.sqrt(sl.T)
            for sl in s.fitted()
            if sl.fit is not None
        },
        "arbitrage": {
            k: kinds.count(k) for k in ("butterfly", "calendar", "negative_variance", "lee_wing")
        },
        "wing_warning": sum(v.wing_warning for _, v in s.violations),
        "n_mispricing": len(s.mispricing),
        "n_insufficient_data": sum(sl.status != "fitted" for sl in s.slices),
    }


def save_surface(s: Surface, store_dir: Path) -> Path:
    d = store_dir / "surface" / str(s.trade_date.date())
    d.mkdir(parents=True, exist_ok=True)
    s.quotes.to_parquet(d / "quotes.parquet", index=False)
    s.mispricing.to_csv(d / "mispricing.csv", index=False)
    s.term.to_csv(d / "term_structure.csv", index=False)
    s.parity.to_csv(d / "parity_residuals.csv", index=False)
    s.ledger.to_csv(d / "exclusion_ledger.csv", index=False)
    meta = {
        **provenance_header(s),
        "slices": slices_record(s),
        "violations": violations_record(s),
        "summary": summary_record(s),
    }
    (d / "surface.json").write_text(json.dumps(_clean(meta), indent=2, default=str))
    return d


def update_summary(path: Path, records: dict[str, dict[str, Any]]) -> None:
    """Merge {trade_date: summary_record} into summary.json (single writer: the parent)."""
    data: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
    data |= {d: _clean(rec) for d, rec in records.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(data.items())), indent=2, default=str))
