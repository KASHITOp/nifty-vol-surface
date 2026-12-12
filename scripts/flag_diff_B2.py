"""B2: reports/flag_diff_B2.md: vertex bound (D-34) and Lee wing_support (D-35).

Rerun of the B4 equivalence of baselines/post_B2 against baselines/post_A, and Lee flag counts
PINNED vs EXTRAPOLATED before (post_B, labelled offline with the same rule) and after (post_B2).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import flagset, load, table

MAX_DIV_VP, MAX_DRMSE_VP = 0.05, 0.02


def support(snap: dict[str, Any], f: dict[str, Any]) -> str:
    """D-35 rule applied to a stored snapshot (fitted quotes k, SVI vertex m)."""
    if f.get("wing_support"):
        return str(f["wing_support"])
    e = next(x for x in snap["expiries"] if x["expiry"] == f["expiry"])
    m, k = e["svi"]["m"], e["k"]
    n = sum(x > m for x in k) if " right " in f["detail"] else sum(x < m for x in k)
    return "PINNED" if n >= 3 else "EXTRAPOLATED"


def lee(snaps: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(
        columns=["date", "expiry", "detail", "slope_excess", "wing_support"],
        data=[
            {
                "date": s["trade_date"],
                "expiry": f["expiry"],
                "detail": f["detail"],
                "slope_excess": -f["metric"],
                "wing_support": support(s, f),
            }
            for s in snaps
            for f in s["flags"]
            if f["type"] == "lee_wing"
        ],
    )


def main() -> None:
    A, B, B2 = (load(Path(f"baselines/{n}")) for n in ("post_A", "post_B", "post_B2"))
    rows = []
    for sa, sb in zip(A, B2, strict=True):
        eb = {e["expiry"]: e for e in sb["expiries"]}
        for ea in sa["expiries"]:
            e2 = eb[ea["expiry"]]
            r: dict[str, Any] = {
                "date": sa["trade_date"],
                "expiry": ea["expiry"],
                "status_A": ea["status"],
                "status_B2": e2["status"],
            }
            if "fit_iv" in ea and "fit_iv" in e2:
                div = max(abs(x - y) for x, y in zip(ea["fit_iv"], e2["fit_iv"], strict=True))
                r |= {
                    "max_div_vp": div * 100,
                    "drmse_vp": (e2["rmse_vol"] - ea["rmse_vol"]) * 100,
                    "obj_A": ea["objective"],
                    "obj_B2": e2["objective"],
                    "m_A": ea["svi"]["m"],
                    "m_B2": e2["svi"]["m"],
                    "k_min": min(ea["k"]),
                    "k_max": max(ea["k"]),
                }
            rows.append(r)
    df = pd.DataFrame(rows)
    fit = df.dropna(subset=["max_div_vp"])
    fails = fit[(fit["max_div_vp"] > MAX_DIV_VP) | (fit["drmse_vp"] > MAX_DRMSE_VP)]
    fa, fb = flagset(A), flagset(B2)
    la, lb, lb2 = lee(A), lee(B), lee(B2)

    def counts(d: pd.DataFrame) -> dict[str, int]:
        return {w: int((d["wing_support"] == w).sum()) for w in ("PINNED", "EXTRAPOLATED")}

    md = [
        "# B2: SVI vertex bound + Lee wing_support\n",
        "D-34: SVI vertex m bounded to the quoted k-range of the expiry (identifiability, logged "
        "before this re-run). D-35: every Lee flag labelled PINNED (>= 3 fitted quotes beyond "
        "the vertex on the violating side) or EXTRAPOLATED. Nothing is dropped.\n",
        "## Lee flags: PINNED vs EXTRAPOLATED\n",
        table(
            pd.DataFrame(
                [
                    {
                        "run": "post_A (old TRF fitter, m within +- 1 span)",
                        "lee_wing": len(la),
                        **counts(la),
                    },
                    {
                        "run": "post_B (new fitter, m within +- 1 span)",
                        "lee_wing": len(lb),
                        **counts(lb),
                    },
                    {
                        "run": "post_B2 (new fitter, m in quoted range)",
                        "lee_wing": len(lb2),
                        **counts(lb2),
                    },
                ]
            )
        ),
        "post_A and post_B labels are computed offline from the stored fits with the same rule.\n",
        "## B4 equivalence re-run: post_B2 vs post_A\n",
        f"- expiries fitted in both: {len(fit)}; failing the IV/RMSE criteria: {len(fails)}",
        f"- max |dIV| on quoted strikes: {fit['max_div_vp'].max():.4f} vol pts"
        f" (limit {MAX_DIV_VP})",
        f"- max RMSE change: {fit['drmse_vp'].max():+.4f} vol pts (limit +{MAX_DRMSE_VP})",
        f"- expiries whose post_A vertex was outside the quoted range: "
        f"{int(((fit['m_A'] < fit['k_min']) | (fit['m_A'] > fit['k_max'])).sum())}",
        f"- flag sets identical: {set(fa) == set(fb)} ({len(fa)} post_A vs {len(fb)} post_B2)\n",
    ]
    if set(fa) != set(fb):
        md.append("### Remaining flag differences\n")
        det = []
        for k in sorted(set(fa) ^ set(fb)):
            r = df[(df["date"] == k[0]) & (df["expiry"] == k[2])].iloc[0]
            det.append(
                {
                    "in": "post_A only" if k in fa else "post_B2 only",
                    "flag": " ".join(k),
                    "obj_A": f"{r.get('obj_A', float('nan')):.7e}",
                    "obj_B2": f"{r.get('obj_B2', float('nan')):.7e}",
                    "m_A": r.get("m_A"),
                    "m_B2": r.get("m_B2"),
                    "k_min": r.get("k_min"),
                    "k_max": r.get("k_max"),
                    "max_div_vp": r.get("max_div_vp"),
                }
            )
        md.append(table(pd.DataFrame(det)))
    if len(fails):
        md.append("### Expiries failing the IV/RMSE criteria\n")
        md.append(table(fails))
    ratio = fit["obj_B2"] / fit["obj_A"]
    n_out = int(((fit["m_A"] < fit["k_min"]) | (fit["m_A"] > fit["k_max"])).sum())
    md.append(
        "\n## What the bound did (plain reading)\n\n"
        f"- The bound BINDS: {n_out}"
        f" of {len(fit)} post_A fits had their vertex outside the quoted range; under D-34 the "
        "vertex sits on the edge of the range for those expiries.\n"
        f"- Fit cost: objective x{ratio.median():.3f} median (p90 x{ratio.quantile(0.9):.2f}); "
        f"RMSE +{fit['drmse_vp'].median():.4f} vol pts median, +{fit['drmse_vp'].max():.4f} max; "
        f"fitted IV on quoted strikes moves {fit['max_div_vp'].median():.3f} vol pts median, "
        f"{fit['max_div_vp'].max():.2f} max.\n"
        "- Every one of the 24 post_A Lee flags (and 27 post_B) was EXTRAPOLATED, i.e. none "
        "had 3 quotes beyond the vertex; all 24 disappear under the bound. That is the intended "
        "consequence of an identifiability bound on an unidentified wing, but it means the "
        "bound removes every Lee flag in this sample, so the B4 'identical flag sets' "
        "criterion cannot be met against post_A and B-02 is NOT closed as specified.\n"
        "- Because fits move, mispricing flags shift (listed above) and one butterfly appears "
        "(2026-12-07, 2027-01-25).\n"
    )
    md.append("\n## Lee flags after B2 (post_B2)\n")
    md.append(table(lb2))
    Path("reports/flag_diff_B2.md").write_text("\n".join(md), encoding="utf-8")
    df.to_csv("reports/flag_diff_B2_equivalence.csv", index=False)
    print("\n".join(md[:12]))
    print(f"identical={set(fa) == set(fb)} fails={len(fails)}")


if __name__ == "__main__":
    main()
