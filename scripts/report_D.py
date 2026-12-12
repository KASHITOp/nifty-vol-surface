"""Phase D: reports/phase_D.md from baselines/post_D (88 trade dates, 2026-08-03 .. 2026-12-09)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import table

B = Path("baselines/post_D")
TYPES = ["butterfly", "calendar", "negative_variance", "lee_wing", "mispricing"]


def main() -> None:
    e = pd.read_csv(B / "expiries.csv")
    f = pd.read_csv(B / "flags.csv")
    rt = pd.read_csv(B / "runtime.csv")
    per = (
        f.pivot_table(index="trade_date", columns="type", aggfunc="size", fill_value=0)
        .reindex(columns=TYPES, fill_value=0)
        .reindex(rt["trade_date"], fill_value=0)
    )
    g = e.groupby("trade_date")
    per["insufficient"] = g["status"].apply(lambda s: int((s != "fitted").sum()))
    per["fitted"] = g["status"].apply(lambda s: int((s == "fitted").sum()))
    per["cp_gap_median_vp"] = g["cp_gap_vp"].median().round(3)
    per = per.join(rt.set_index("trade_date")).reset_index()
    snaps = [json.loads(p.read_text()) for p in sorted(B.glob("*-*.json"))]
    srcs = sorted(
        (s["trade_date"], n, h)
        for s in snaps
        for n, h in zip(s["source_files"], s["source_sha256"], strict=True)
    )
    log = Path("data/fetch_D_log.txt").read_text().splitlines()
    gaps = [x for x in log if "missing" in x]
    md = [
        "# Phase D: history extended to 2026-08-03\n",
        f"{len(rt)} trade dates built ({rt.trade_date.min()} .. {rt.trade_date.max()}), "
        "shipped settings (post-B2 code: vertex bound D-34, Lee wing_support D-35).\n",
        "## Totals\n",
        table(
            pd.DataFrame(
                [
                    {
                        **{t: int(per[t].sum()) for t in TYPES},
                        "lee PINNED": int((f["wing_support"] == "PINNED").sum()),
                        "lee EXTRAPOLATED": int((f["wing_support"] == "EXTRAPOLATED").sum()),
                        "expiry-days fitted": int(per["fitted"].sum()),
                        "INSUFFICIENT_DATA": int(per["insufficient"].sum()),
                        "CP_GAP median (vol pts)": round(float(e["cp_gap_vp"].median()), 3),
                        "runtime median s": round(float(rt.runtime_s.median()), 2),
                        "runtime max s": float(rt.runtime_s.max()),
                    }
                ]
            )
        ),
        "\n## Gaps (weekdays with no file; two no-file responses each, see D-37)\n",
        "\n".join(f"- {x}" for x in gaps) + "\n",
        "## Per date\n",
        table(per),
        "\n## Sources (file, sha256)\n",
        "\n".join(f"- {d} `{n}` {h}" for d, n, h in srcs),
    ]
    Path("reports/phase_D.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[:6]))


if __name__ == "__main__":
    main()
