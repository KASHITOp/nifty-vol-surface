"""B4: equivalence of the Phase B fitter (baselines/post_B) against post_A, plus reports/perf_B.md.

Criteria (not loosened): per expiry max |dIV| <= 0.05 vol pts on the quoted strikes, RMSE not
worse by more than 0.02 vol pts, identical flag sets.
"""

from __future__ import annotations

import json
import statistics as stt
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from flag_diff import flagset, load, table

MAX_DIV_VP, MAX_DRMSE_VP = 0.05, 0.02


def main() -> None:
    A, B = load(Path("baselines/post_A")), load(Path("baselines/post_B"))
    rows: list[dict[str, Any]] = []
    for sa, sb in zip(A, B, strict=True):
        eb = {e["expiry"]: e for e in sb["expiries"]}
        for ea in sa["expiries"]:
            e2 = eb[ea["expiry"]]
            r: dict[str, Any] = {
                "date": sa["trade_date"],
                "expiry": ea["expiry"],
                "status_A": ea["status"],
                "status_B": e2["status"],
            }
            if "fit_iv" in ea and "fit_iv" in e2:
                assert ea["strike"] == e2["strike"], (sa["trade_date"], ea["expiry"])
                div = max(abs(x - y) for x, y in zip(ea["fit_iv"], e2["fit_iv"], strict=True))
                r |= {
                    "max_div_vp": div * 100,
                    "rmse_A_vp": ea["rmse_vol"] * 100,
                    "rmse_B_vp": e2["rmse_vol"] * 100,
                    "obj_A": ea["objective"],
                    "obj_B": e2["objective"],
                }
                r["drmse_vp"] = r["rmse_B_vp"] - r["rmse_A_vp"]
                r["pass"] = r["max_div_vp"] <= MAX_DIV_VP and r["drmse_vp"] <= MAX_DRMSE_VP
            else:
                r["pass"] = ea["status"] == e2["status"]
            rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv("reports/perf_B_equivalence.csv", index=False)
    fa, fb = flagset(A), flagset(B)
    fit = df.dropna(subset=["max_div_vp"])
    fails = df[~df["pass"].astype(bool)]
    better = fit[fit["obj_B"] < fit["obj_A"] * (1 - 1e-6)]
    worse = fit[fit["obj_B"] > fit["obj_A"] * (1 + 1e-6)]

    ra = json.loads(Path("data/perf_A_solo.json").read_text())
    rb = json.loads(Path("data/perf_B_solo.json").read_text())
    rt = pd.DataFrame([{"date": d, "post_A_s": ra.get(d), "post_B_s": rb[d]} for d in sorted(rb)])
    md = [
        "# Phase B: speed and equivalence (B0-B4)\n",
        "## Runtime per date\n",
        "Single process, one date at a time, nothing else running, same machine (8 cores), "
        "warm file cache (`scripts/time_dates.py`; old code timed from a worktree of the Phase A "
        "commit). Cold-cache reads on this external drive add up to ~9 s to a date's first "
        "parquet read (seen in the single-worker post_B baseline run, runtime_s in "
        "baselines/post_B).",
        f"post_B: median {stt.median(rb.values()):.2f} s, max {max(rb.values()):.2f} s over "
        f"{len(rb)} dates (target < 10 s). post_A (old fitter, measured the same way on the "
        f"dates in `data/perf_A_solo.json`): median {stt.median(ra.values()):.1f} s.\n",
        table(rt),
        "\nUnder 6 parallel workers (baselines runs) post_A took a median 49.2 s per date. "
        "Timings vary run to run on this machine: 2026-10-29 took 6.8 s timed alone and "
        f"{rb.get('2026-10-29', float('nan')):.1f} s in the pass above (BLOCKERS B-03).",
        Path("data/perf_B_runall.txt").read_text(encoding="utf-8")
        if Path("data/perf_B_runall.txt").exists()
        else "",
        "\n## Where the time went (B0, `data/profile_B0.txt`)\n",
        "Before: on 2026-10-30, the SVI trust-region fits took 80% of the build "
        "(136 least_squares runs, 54,646 residual evaluations); reading all 30 parquet "
        "files for one date took 9%; scalar Brent IV ~3%. "
        "Changes: B1 quasi-explicit SVI (exact inner solve, grid + batched zoom refine); "
        "load only the date's parquet file (as-of filter unchanged); B2 vectorised IV "
        "(bisection, same statuses); B3 run-all parallel across dates.\n",
        "## B4 equivalence vs post_A\n",
        f"- expiries compared: {len(df)}, fitted in both: {len(fit)}",
        f"- max |dIV| on quoted strikes: max {fit['max_div_vp'].max():.4f} vol pts "
        f"(limit {MAX_DIV_VP}), median {fit['max_div_vp'].median():.5f}",
        f"- RMSE change: max {fit['drmse_vp'].max():+.4f} vol pts (limit +{MAX_DRMSE_VP}), "
        f"median {fit['drmse_vp'].median():+.5f}",
        f"- objective lower with the new fitter: {len(better)} expiries; higher: {len(worse)}",
        f"- flag sets identical: {set(fa) == set(fb)} ({len(fa)} vs {len(fb)} flags)",
        f"- expiries failing a criterion: {len(fails)}\n",
    ]
    if set(fa) != set(fb):
        md.append("### Flag differences\n")
        md.append(
            table(
                pd.DataFrame(
                    [{"in": "post_A only", "flag": " ".join(k)} for k in sorted(set(fa) - set(fb))]
                    + [
                        {"in": "post_B only", "flag": " ".join(k)}
                        for k in sorted(set(fb) - set(fa))
                    ]
                )
            )
        )
    if set(fa) != set(fb):
        det = []
        for k in sorted(set(fa) ^ set(fb)):
            ea, e2 = (
                {
                    x["expiry"]: x
                    for x in run[[s["trade_date"] for s in run].index(k[0])]["expiries"]
                }[k[2]]
                for run in (A, B)
            )
            pa, pb = ea["svi"], e2["svi"]
            det.append(
                {
                    "flag": " ".join(k),
                    "obj_A": f"{ea['objective']:.7e}",
                    "obj_B": f"{e2['objective']:.7e}",
                    "R_slope_A": pa["b"] * (1 + pa["rho"]),
                    "R_slope_B": pb["b"] * (1 + pb["rho"]),
                    "L_slope_A": pa["b"] * (1 - pa["rho"]),
                    "L_slope_B": pb["b"] * (1 - pb["rho"]),
                    "m_B": pb["m"],
                    "k_max": max(e2["k"]),
                    "k_min": min(e2["k"]),
                    "max_div_vp": fit.set_index(["date", "expiry"]).loc[(k[0], k[2]), "max_div_vp"],
                }
            )
        md.append("\n### Why the flag sets differ\n")
        md.append(table(pd.DataFrame(det)))
        md.append(
            "\nIn every case the new fitter reaches a LOWER objective, with the SVI vertex m "
            "outside the quoted k-range, so the wing beyond the last quote is not pinned by any "
            "data: both fits agree on every quoted strike (max |dIV| above) but the asymptotic "
            "slope b(1 +- rho), which is what the Lee check tests, differs by an order of "
            "magnitude. post_A's missing flag came from the old trust-region fit stopping at a "
            "slightly worse point. The B4 criterion 'identical flag sets' therefore FAILS; it was "
            "not loosened (BLOCKERS B-02). These are the same wing-identifiability artefacts "
            "described in flag_diff_A.md section e.\n"
        )
    if len(fails):
        md.append("### Expiries failing a criterion (objective = weighted SSE, lower is better)\n")
        md.append(table(fails))
    if len(better):
        md.append("\n### Expiries where the new fitter found a lower objective\n")
        md.append(table(better[["date", "expiry", "obj_A", "obj_B", "max_div_vp", "drmse_vp"]]))
    Path("reports/perf_B.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[-12:]))


if __name__ == "__main__":
    main()
