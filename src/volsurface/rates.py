"""Point-in-time discount rates (A2, D-22).

data/rates/rates.csv: rate_pct, instrument, auction_date, published_at_ist, source_url, notes.
A build sees only rows with published_at_ist <= its cutoff; none -> RateError (no default).
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any


class RateError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_manifest(path: Path) -> None:
    (path.parent / "manifest.json").write_text(
        json.dumps({path.name: {"sha256": file_sha256(path)}}, indent=2)
    )


def load_rate(path: Path, cutoff: datetime) -> tuple[float, dict[str, Any]]:
    """Latest row published at or before `cutoff`. Returns (r as a decimal, provenance)."""
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must be timezone-aware")
    if not path.exists():
        raise RateError(f"rates file missing: {path}")
    sha = file_sha256(path)
    man = path.parent / "manifest.json"
    if man.exists():
        want = json.loads(man.read_text()).get(path.name, {}).get("sha256")
        if want != sha:
            raise RateError(f"{path} sha256 {sha} != manifest {want}; run `volsurface ingest`")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    best: dict[str, Any] | None = None
    for i, row in enumerate(rows, start=2):
        pub = datetime.fromisoformat(row["published_at_ist"])
        if pub.tzinfo is None:
            raise RateError(f"{path}:{i} published_at_ist has no timezone")
        if pub <= cutoff and (best is None or pub >= best["_pub"]):  # the no-lookahead guard
            best = {**row, "_pub": pub, "line": i}
    if best is None:
        raise RateError(f"no rate in {path} published by {cutoff.isoformat()}")
    prov = {k: v for k, v in best.items() if k != "_pub"} | {"file": str(path.name), "sha256": sha}
    return float(best["rate_pct"]) / 100.0, prov
