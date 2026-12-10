"""Polite downloader for NSE's official F&O bhavcopy archive, with a sha256 manifest cache."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from volsurface.config import BHAVCOPY_NAME, BHAVCOPY_URL, IST, REQUEST_INTERVAL_S

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}
ZIP_MAGIC = b"PK\x03\x04"


def file_name(d: date) -> str:
    return BHAVCOPY_NAME.format(ymd=d.strftime("%Y%m%d"))


def url_for(d: date) -> str:
    return BHAVCOPY_URL.format(ymd=d.strftime("%Y%m%d"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest(raw_dir: Path) -> dict[str, dict[str, str | int]]:
    p = raw_dir / "manifest.json"
    if not p.exists():
        return {}
    data: dict[str, dict[str, str | int]] = json.loads(p.read_text())
    return data


def save_manifest(raw_dir: Path, manifest: dict[str, dict[str, str | int]]) -> None:
    (raw_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))


@dataclass
class FetchResult:
    got: list[date]
    missing: list[date]  # 404 / not a zip (holidays or not yet published)
    errors: list[str]


def fetch_one(d: date, raw_dir: Path, manifest: dict[str, dict[str, str | int]]) -> str:
    """Return 'cached', 'downloaded', 'missing' or raise on a network error."""
    name = file_name(d)
    path = raw_dir / name
    if path.exists():
        if name not in manifest:  # e.g. a manually placed file: register it, never re-download
            manifest[name] = {
                "url": url_for(d),
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
                "downloaded_at": "manual",
            }
        return "cached"
    req = urllib.request.Request(url_for(d), headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body: bytes = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "missing"
        raise
    if not body.startswith(ZIP_MAGIC):
        return "missing"
    path.write_bytes(body)
    manifest[name] = {
        "url": url_for(d),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "downloaded_at": datetime.now(IST).isoformat(timespec="seconds"),
    }
    return "downloaded"


def fetch_recent(
    raw_dir: Path, n_days: int = 30, end: date | None = None, max_weekdays: int = 50
) -> FetchResult:
    """Walk back over weekdays from `end` until `n_days` bhavcopies are cached."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(raw_dir)
    d = end or datetime.now(IST).date()
    got: list[date] = []
    missing: list[date] = []
    errors: list[str] = []
    tried = 0
    while len(got) < n_days and tried < max_weekdays:
        if d.weekday() < 5:
            tried += 1
            status = "error"
            for attempt in range(2):  # 2 honest attempts, then move on
                try:
                    status = fetch_one(d, raw_dir, manifest)
                    break
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    errors.append(f"{d} attempt {attempt + 1}: {e}")
                    time.sleep(REQUEST_INTERVAL_S * 2)
            if status in ("cached", "downloaded"):
                got.append(d)
            elif status == "missing":
                missing.append(d)
            save_manifest(raw_dir, manifest)
            if status != "cached":
                time.sleep(REQUEST_INTERVAL_S)
            if len(errors) >= 6:  # the site is blocking us: don't fight it
                break
        d -= timedelta(days=1)
    return FetchResult(sorted(got), sorted(missing), errors)
