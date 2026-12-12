"""Phase D: fetch NSE F&O UDiFF bhavcopies back to 2026-08-03 (polite, cached, sha256 manifest).

Format check on the first new file before the batch. A weekday with no file is retried once
after a pause; both attempts are logged so a gap is a recorded no-file response, never assumed.
"""

from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from pathlib import Path

from volsurface.config import REQUEST_INTERVAL_S
from volsurface.fetch import fetch_one, file_name, load_manifest, save_manifest
from volsurface.ingest import parse_zip

RAW = Path("data/raw")
START, END = date(2026, 8, 3), date(2026, 10, 26)


def get(d: date, manifest: dict[str, dict[str, str | int]], log: list[str]) -> str:
    status = "error"
    for attempt in (1, 2):  # retry once, politely
        try:
            status = fetch_one(d, RAW, manifest)
        except OSError as e:
            status = f"error {e}"
        log.append(f"{d} {d:%a} attempt {attempt}: {status}")
        print(log[-1], flush=True)
        save_manifest(RAW, manifest)
        if status != "cached":
            time.sleep(max(REQUEST_INTERVAL_S, 3.0) + 0.5)
        if status in ("cached", "downloaded"):
            break
    return status


def main() -> None:
    manifest = load_manifest(RAW)
    log: list[str] = []
    if get(END, manifest, log) not in ("cached", "downloaded"):
        sys.exit(f"format check impossible: {END} not available")
    df = parse_zip(RAW / file_name(END))
    need = {
        "trade_date",
        "expiry",
        "strike",
        "option_type",
        "close",
        "settle",
        "oi",
        "volume",
        "spot",
    }
    miss = need - set(df.columns)
    print(f"format check {file_name(END)}: {len(df)} NIFTY rows, missing cols {miss or 'none'}")
    if miss or df.empty:
        sys.exit("format changed: stop before batch download")
    d = END - timedelta(days=1)
    while d >= START:
        if d.weekday() < 5:
            get(d, manifest, log)
        d -= timedelta(days=1)
    Path("data/fetch_D_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
