"""Print reports/summary.json as a markdown table (one row per trade date)."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(path: Path) -> None:
    data = json.loads(path.read_text())
    print(
        "| date | expiries fitted | rows used | mean RMSE (vol pts) | max RMSE | butterfly "
        "| calendar | Lee wing | mispricing |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for d, s in data.items():
        a = s["arbitrage"]
        mean = s["rmse_vol_mean"] * 100 if s["rmse_vol_mean"] is not None else float("nan")
        mx = s["rmse_vol_max"] * 100 if s["rmse_vol_max"] is not None else float("nan")
        print(
            f"| {d} | {s['n_expiries_fitted']} | {s['n_used_in_fit']} | {mean:.2f} | {mx:.2f} "
            f"| {a['butterfly']} | {a['calendar']} | {a['lee_wing']} | {s['n_mispricing']} |"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "reports/summary.json"))
