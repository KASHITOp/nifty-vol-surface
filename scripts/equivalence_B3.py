"""B3: B4 equivalence of baselines/post_B3 (vertex bound reverted, D-40) against baselines/post_A,
with Lee flags split into arbitrage (PINNED) and WING_WARNING (EXTRAPOLATED, D-41).
Writes reports/equivalence_B3.md and reports/equivalence_B3.csv."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import key, load, table
from flag_diff_B2 import support

MAX_DIV_VP, MAX_DRMSE_VP = 0.05, 0.02


def split(snaps: list[dict[str, Any]]) -> tuple[set[tuple[str, ...]], set[tuple[str, ...]]]:
    arb, wing = set(), set()
    for s in snaps:
        for f in s["flags"]:
            k = key(s["trade_date"], f)
            is_wing = f["type"] == "lee_wing" and support(s, f) == "EXTRAPOLATED"
            (wing if is_wing else arb).add(k)
    return arb, wing


def main() -> None:
    A = load(Path("baselines/post_A"))
    dates = {s["trade_date"] for s in A}
    B = [s for s in load(Path("baselines/post_B3")) if s["trade_date"] in dates]
    rows = []
    for sa, sb in zip(A, B, strict=True):
        eb = {e["expiry"]: e for e in sb["expiries"]}
        for ea in sa["expiries"]:
            e2 = eb[ea["expiry"]]
            if "fit_iv" in ea and "fit_iv" in e2:
                rows.append(
                    {
                        "date": sa["trade_date"],
                        "expiry": ea["expiry"],
                        "max_div_vp": 100
                        * max(abs(x - y) for x, y in zip(ea["fit_iv"], e2["fit_iv"], strict=True)),
                        "drmse_vp": 100 * (e2["rmse_vol"] - ea["rmse_vol"]),
                        "obj_A": ea["objective"],
                        "obj_B3": e2["objective"],
                    }
                )
            elif ea["status"] != e2["status"]:
                rows.append({"date": sa["trade_date"], "expiry": ea["expiry"], "status_diff": True})
    df = pd.DataFrame(rows)
    fails = df[(df["max_div_vp"] > MAX_DIV_VP) | (df["drmse_vp"] > MAX_DRMSE_VP)]
    (aa, wa), (ab, wb) = split(A), split(B)
    ok = fails.empty and aa == ab and "status_diff" not in df
    md = [
        "# B3: vertex bound reverted (D-40), Lee wing warnings (D-41): B4 equivalence vs post_A\n",
        f"- dates: {len(A)}; expiries fitted in both: {int(df['max_div_vp'].notna().sum())}",
        f"- max |dIV| on quoted strikes: {df['max_div_vp'].max():.4f} vol pts (limit {MAX_DIV_VP})",
        f"- max RMSE change: {df['drmse_vp'].max():+.4f} vol pts (limit +{MAX_DRMSE_VP})",
        f"- expiries failing IV/RMSE: {len(fails)}",
        f"- arbitrage flag sets identical: {aa == ab} ({len(aa)} post_A, {len(ab)} post_B3)",
        f"- WING_WARNING sets: {len(wa)} post_A, {len(wb)} post_B3; "
        f"only in post_B3: {sorted(' '.join(k) for k in wb - wa)}; "
        f"only in post_A: {sorted(' '.join(k) for k in wa - wb)}",
        f"- **B4 {'PASSES' if ok else 'FAILS'}** (IV/RMSE limits unchanged; flag identity on "
        "arbitrage flags; WING_WARNINGs are model-extrapolation warnings, not arbitrage).\n",
    ]
    if not fails.empty:
        md.append(table(fails))
    Path("reports/equivalence_B3.md").write_text("\n".join(md), encoding="utf-8")
    df.to_csv("reports/equivalence_B3.csv", index=False)
    print("\n".join(md))


if __name__ == "__main__":
    main()
