"""Parse NSE UDiFF F&O bhavcopy zips into a typed, provenance-tagged NIFTY table.

Every row carries source_file, source_url, source_sha256, row_id (file#line), trade_date and
available_at. `load_asof` is the only read path and filters on available_at <= as_of.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from volsurface.config import AVAILABLE_AT_TIME, IST
from volsurface.fetch import url_for

UNDERLYING = "NIFTY"
NAME_RE = re.compile(r"BhavCopy_NSE_FO_0_0_0_(\d{8})_F_0000\.csv\.zip$")

# UDiFF column -> our column
COLS = {
    "TradDt": "trade_date",
    "FinInstrmTp": "instr_type",
    "TckrSymb": "symbol",
    "XpryDt": "expiry",
    "StrkPric": "strike",
    "OptnTp": "option_type",
    "OpnPric": "open",
    "HghPric": "high",
    "LwPric": "low",
    "ClsPric": "close",
    "SttlmPric": "settle",
    "OpnIntrst": "oi",
    "ChngInOpnIntrst": "chg_oi",
    "TtlTradgVol": "volume",
    "UndrlygPric": "spot",
}
REQUIRED = list(COLS)

SCHEMA: dict[str, str] = {
    "row_id": "string",
    "source_file": "string",
    "source_url": "string",
    "source_sha256": "string",
    "line_no": "int64",
    "trade_date": "datetime64[ns]",
    "available_at": "datetime64[ns, Asia/Kolkata]",
    "instrument": "string",  # OPT | FUT
    "expiry": "datetime64[ns]",
    "strike": "float64",
    "option_type": "string",  # CE | PE | <NA> for futures
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "settle": "float64",
    "oi": "int64",
    "chg_oi": "int64",
    "volume": "int64",
    "spot": "float64",
    "future_price": "float64",  # settle of the NIFTY future with the same expiry, NaN if none
    "future_row_id": "string",
}


def available_at_for(trade_date: date) -> pd.Timestamp:
    """D-04: public at 18:00 IST on the trade date."""
    return pd.Timestamp(datetime.combine(trade_date, AVAILABLE_AT_TIME, tzinfo=IST))


def parse_zip(path: Path, source_url: str | None = None) -> pd.DataFrame:
    m = NAME_RE.search(path.name)
    if not m:
        raise ValueError(f"not a UDiFF F&O bhavcopy file name: {path.name}")
    file_date = datetime.strptime(m.group(1), "%Y%m%d").date()
    blob = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        (inner,) = z.namelist()
        raw = pd.read_csv(z.open(inner), dtype=str, keep_default_na=False)
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"{path.name}: UDiFF columns missing {missing}")
    raw["line_no"] = raw.index + 2  # 1-based file line; line 1 is the header
    raw = raw[(raw["TckrSymb"] == UNDERLYING) & raw["FinInstrmTp"].isin(["IDO", "IDF"])]
    df = raw[[*REQUIRED, "line_no"]].rename(columns=COLS)

    out = pd.DataFrame(index=df.index)
    out["source_file"] = path.name
    out["source_url"] = source_url or url_for(file_date)
    out["source_sha256"] = hashlib.sha256(blob).hexdigest()
    out["line_no"] = df["line_no"].astype("int64")
    out["row_id"] = path.name + "#" + out["line_no"].astype(str)
    out["trade_date"] = pd.to_datetime(df["trade_date"])
    if (out["trade_date"].dt.date != file_date).any():
        raise ValueError(f"{path.name}: TradDt disagrees with the file name date")
    out["available_at"] = available_at_for(file_date)
    out["instrument"] = df["instr_type"].map({"IDO": "OPT", "IDF": "FUT"})
    out["expiry"] = pd.to_datetime(df["expiry"])
    out["strike"] = pd.to_numeric(df["strike"].replace("", None), errors="coerce")
    out["option_type"] = df["option_type"].replace("", None)
    for c in ("open", "high", "low", "close", "settle", "spot"):
        out[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("oi", "chg_oi", "volume"):
        out[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype("int64")

    fut = out[out["instrument"] == "FUT"].set_index("expiry")
    out["future_price"] = out["expiry"].map(fut["settle"])
    out["future_row_id"] = out["expiry"].map(fut["row_id"])
    return out[list(SCHEMA)].astype(SCHEMA).reset_index(drop=True)


def ingest(raw_dir: Path, store_dir: Path, only: Path | None = None) -> list[Path]:
    """Parse every cached zip (or just `only`) into store_dir/nifty_fo/<trade_date>.parquet
    (idempotent)."""
    from volsurface.fetch import load_manifest

    manifest = load_manifest(raw_dir)
    out_dir = store_dir / "nifty_fo"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for path in [only] if only else sorted(raw_dir.glob("BhavCopy_NSE_FO_*.csv.zip")):
        url = manifest.get(path.name, {}).get("url")
        df = parse_zip(path, str(url) if url else None)
        if df.empty:
            continue
        target = out_dir / f"{df['trade_date'].iloc[0].date()}.parquet"
        df.to_parquet(target, index=False)
        written.append(target)
    return written


def load_asof(store_dir: Path, as_of: datetime, trade_date: date | None = None) -> pd.DataFrame:
    """All stored rows that were public at `as_of` (available_at <= as_of). The only read path.
    `trade_date` only narrows which files are read (B0: speed); the as-of filter still applies."""
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    pat = f"{trade_date.isoformat()}.parquet" if trade_date else "*.parquet"
    files = sorted((store_dir / "nifty_fo").glob(pat))
    if not files:
        return pd.DataFrame({c: pd.Series(dtype=t) for c, t in SCHEMA.items()})
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    return df[df["available_at"] <= pd.Timestamp(as_of)].reset_index(drop=True)


def asof_end_of_day(d: date) -> datetime:
    return datetime.combine(d, datetime.max.time(), tzinfo=IST)
