"""G0: effect of the point-in-time RBI rate table (baselines/post_G0) vs the stale seed rate
(baselines/post_B3). Writes reports/rates_G0.md and reports/rates_G0.csv."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import key, load
from flag_diff_B2 import support

from volsurface.svi import SVIParams


def classify(snaps: list[dict[str, Any]]) -> tuple[Counter[str], set[tuple[str, ...]]]:
    c: Counter[str] = Counter()
    keys: set[tuple[str, ...]] = set()
    for s in snaps:
        for f in s["flags"]:
            if f["type"] == "lee_wing" and support(s, f) == "EXTRAPOLATED":
                c["wing_warning"] += 1
            elif f["type"] == "mispricing":
                c["off_curve (mispricing)"] += 1
            else:
                c["arbitrage:" + f["type"]] += 1
            keys.add(key(s["trade_date"], f))
    return c, keys


def atm_iv(e: dict[str, Any]) -> float:
    return float(SVIParams(**e["svi"]).iv(0.0, e["T"]))


def main() -> None:
    old, new = load(Path("baselines/post_B3")), load(Path("baselines/post_G0"))
    rows = []
    for so, sn in zip(old, new, strict=True):
        assert so["trade_date"] == sn["trade_date"]
        en = {e["expiry"]: e for e in sn["expiries"]}
        for eo in so["expiries"]:
            e2 = en[eo["expiry"]]
            r: dict[str, Any] = {
                "date": so["trade_date"],
                "expiry": eo["expiry"],
                "r_old": so["r"],
                "r_new": sn["r"],
                "cp_gap_old": eo.get("cp_gap_vp"),
                "cp_gap_new": e2.get("cp_gap_vp"),
            }
            if eo.get("forward") and e2.get("forward"):
                r["d_fwd_bp"] = (e2["forward"] / eo["forward"] - 1) * 1e4
            if "svi" in eo and "svi" in e2:
                r["d_atm_vp"] = 100 * (atm_iv(e2) - atm_iv(eo))
            rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv("reports/rates_G0.csv", index=False)
    co, ko = classify(old)
    cn, kn = classify(new)

    def gap(col: str) -> float:
        return float(np.nanmedian(df[col].astype(float)))

    dr = pd.DataFrame(
        {
            "d": [s["trade_date"] for s in new],
            "o": [s["r"] for s in old],
            "n": [s["r"] for s in new],
        }
    )
    md = [
        "# G0: point-in-time RBI rates vs the stale seed rate (labelled robustness)\n",
        f"- dates: {len(new)}; expiry-days: {len(df)}",
        f"- rate used: old 5.45% flat; new {dr['n'].min() * 100:.4f}% .. "
        f"{dr['n'].max() * 100:.4f}% "
        f"(largest gap {(dr['n'] - dr['o']).max() * 1e4:.1f} bp)",
        f"- flags old: {dict(sorted(co.items()))} (total {sum(co.values())})",
        f"- flags new: {dict(sorted(cn.items()))} (total {sum(cn.values())})",
        f"- flag keys only old: {sorted(' '.join(k) for k in ko - kn)}",
        f"- flag keys only new: {sorted(' '.join(k) for k in kn - ko)}",
        f"- CP_GAP median (vol pts): before {gap('cp_gap_old'):.4f}, after {gap('cp_gap_new'):.4f}",
        f"- max |dForward|: {df['d_fwd_bp'].abs().max():.2f} bp (median "
        f"{df['d_fwd_bp'].abs().median():.2f})",
        f"- max |dATM IV|: {df['d_atm_vp'].abs().max():.4f} vol pts (median "
        f"{df['d_atm_vp'].abs().median():.4f})",
    ]
    Path("reports/rates_G0.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
