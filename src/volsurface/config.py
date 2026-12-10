"""Project-wide constants. Every value here is a recorded decision (see DECISIONS.md)."""

from __future__ import annotations

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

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
MIN_PRICE_TICKS = 10  # option close below 10 ticks (0.50) is flagged

# D-17: option prices for IV are ClsPric; SttlmPric of thinly traded strikes is NSE's
# theoretical price, so rows whose settle differs from close are flagged.
OPTION_PRICE = "close"
WING_SIGMA_REF = 0.20  # reference vol for the standardised-moneyness wing band
WING_Z_MAX = 3.0  # |ln(K/F)| / (sigma_ref * sqrt(T)) above this is a far wing

# D-12: mispricing thresholds.
MISPRICE_VOL_PTS = 0.02
MISPRICE_SIGMAS = 2.0

REQUEST_INTERVAL_S = 3.0
DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
STORE_DIR = DATA_DIR / "store"
REPORT_DIR = Path("reports")
