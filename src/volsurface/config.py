"""Project-wide constants. Every value here is a recorded decision (see DECISIONS.md)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from datetime import time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
PAGES_BASE_URL = "/nifty-vol-surface/"  # G2: where the site is served on GitHub Pages

# D-03: official NSE UDiFF F&O bhavcopy archive (confirmed against a real file, 2026-12-09).
BHAVCOPY_URL = (
    "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip"
)
BHAVCOPY_NAME = "BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip"

# D-04: a trade date's bhavcopy is treated as public at 18:00 IST on that date.
AVAILABLE_AT_TIME = time(18, 0)

# D-08: expiry at 15:30 IST, ACT/365 calendar time.
EXPIRY_TIME = time(15, 30)
DAYS_PER_YEAR = 365.0

# D-09: continuously compounded discount rate (RBI T-bill cut-off yield, see DECISIONS.md).
RISK_FREE_RATE = 0.0545

# D-06: liquidity filters.
TICK = 0.05

# D-17: option prices for IV are ClsPric; SttlmPric of thinly traded strikes is NSE's
# theoretical price, so rows whose settle differs from close are flagged.
OPTION_PRICE = "close"

# D-12: mispricing thresholds.
MISPRICE_VOL_PTS = 0.02
MISPRICE_SIGMAS = 2.0

REQUEST_INTERVAL_S = 3.0
CATCHUP_MAX_DATES = 15  # G4: most dates one nightly run will fetch and build
CATCHUP_LOOKBACK_DAYS = 14  # G4: how far back a missing day is retried (late publication)
DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
STORE_DIR = DATA_DIR / "store"
REPORT_DIR = Path("reports")


@dataclass(frozen=True)
class Settings:
    """Thresholds from volsurface.toml. Defaults equal the shipped file."""

    min_oi: int = 2210
    min_price_ticks: int = 10
    wing_sigma_ref: float = 0.20
    wing_z_max: float = 3.0
    parity_strikes: int = 5
    min_pairs: int = 3
    min_per_side: int = 5
    sigma_min_frac: float = 0.5
    rho_max: float = 0.999
    m_margin_spans: float = 1.0
    vol_pts: float = 0.02
    n_sigma: float = 2.0
    rates_path: str = "data/rates/rates.csv"
    a1_liquidity: bool = True
    a2_pit_rate: bool = True
    a3_parity_all: bool = True
    a4_degenerate_guard: bool = True
    e1_repair: bool = True  # E1: SSVI repaired layer, side by side; raw outputs untouched
    # E2 headline engine thresholds, vol points / counts (DESIGN.md section 7, D-48)
    hl_big_move: float = 1.0
    hl_move: float = 0.4
    hl_skew_move: float = 0.3
    hl_slope_move: float = 0.3
    hl_steady: float = 0.1
    hl_busy_blotter: int = 3
    hl_wing_crowd: int = 3


PRE_A = Settings(
    a1_liquidity=False, a2_pit_rate=False, a3_parity_all=False, a4_degenerate_guard=False
)


def load_settings(path: Path = Path("volsurface.toml")) -> Settings:
    if not path.exists():
        return Settings()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    flat: dict[str, Any] = {}
    for section, vals in raw.items():
        for k, v in vals.items():
            flat["rates_path" if (section, k) == ("rates", "path") else k] = v
    known = {f.name for f in fields(Settings)}
    unknown = set(flat) - known
    if unknown:
        raise ValueError(f"unknown keys in {path}: {sorted(unknown)}")
    return Settings(**flat)
