"""E1: aggregate the per-date SSVI repaired layers (written by `volsurface run-all` with
e1_repair on) into reports/repair_E1.md and reports/repair_E1_cost.csv."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import table

STORE = Path("data/store/surface")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    costs, fails, src = [], [], []
    for d in sorted(p for p in STORE.iterdir() if (p / "repaired" / "ssvi.json").exists()):
        meta = json.loads((d / "repaired" / "ssvi.json").read_text(encoding="utf-8"))
        c = pd.read_csv(d / "repaired" / "repair_cost.csv")
        costs.append(
            c.assign(
                trade_date=d.name,
                rho=meta["ssvi"]["rho"],
                eta=meta["ssvi"]["eta"],
                gamma=meta["ssvi"]["gamma"],
            )
        )
        fails += [f"{d.name}: {f}" for f in meta["failures"]]
        src += [(d.name, f["source_file"], f["source_sha256"]) for f in meta["source_files"]]
    cost = pd.concat(costs, ignore_index=True)
    cost.to_csv("reports/repair_E1_cost.csv", index=False)
    worst = cost.sort_values("max_abs_vp", ascending=False).head(15)
    per_date = (
        cost.groupby("trade_date")
        .agg(
            expiries=("expiry", "size"),
            median_rmse_vp=("rmse_vp", "median"),
            max_rmse_vp=("rmse_vp", "max"),
            max_abs_vp=("max_abs_vp", "max"),
            theta_pooled=("theta_raw", lambda s: int((s.diff().dropna() < 0).sum())),
        )
        .reset_index()
    )
    md = [
        "# E1: SSVI repaired surface, side by side (REPAIRED — not market data)\n",
        "Per date, one Gatheral–Jacquier SSVI surface (power-law φ, GJ sufficient "
        "no-butterfly and no-calendar conditions built into the parametrisation) is fitted to "
        "the raw SVI IV on the quoted strikes of the raw pipeline's fitted expiries. The raw "
        "fit, its flags and every raw report number are unchanged (tested byte-identical with "
        "E1 on and off). Repair cost = repaired − raw SVI IV on quoted strikes, vol pts.\n",
        "## Dense-grid verification\n",
        f"{len(costs)} dates, {len(cost)} expiry-slices. Per slice, Durrleman g(k) ≥ 0 and "
        "w > 0, and w(k, T) non-decreasing between consecutive expiries, checked on "
        "k ∈ [−1.5, 1.5] (3001 points) with the raw pipeline's own check functions: "
        f"**{len(fails)} failures**" + (f": {fails}" if fails else ".") + "\n",
        "## Repair cost\n",
        table(
            pd.DataFrame(
                [
                    {
                        "slices": len(cost),
                        "median RMSE vp": round(float(cost["rmse_vp"].median()), 4),
                        "p90 RMSE vp": round(float(cost["rmse_vp"].quantile(0.9)), 4),
                        "worst RMSE vp": round(float(cost["rmse_vp"].max()), 4),
                        "median max|Δ| vp": round(float(cost["max_abs_vp"].median()), 4),
                        "worst max|Δ| vp": round(float(cost["max_abs_vp"].max()), 4),
                        "θ inversions pooled (isotonic)": int(per_date["theta_pooled"].sum()),
                    }
                ]
            )
        ),
        "\n**Reading the cost.** It is an upper bound on the price of being arbitrage-free, "
        "not that price itself. A single SSVI has one ρ, η, γ for all expiries on a date, so "
        "part of the cost is the model's rigidity: a skew that changes with maturity cannot be "
        "matched. The largest moves sit in the deep left wing of long-dated expiries and on "
        "1-day expiries (T ≈ 0.003), where one shared skew fits worst. No raw θ was out of "
        "order on any date, so the isotonic step never changed anything here.\n",
        "\n### Where the repair moved most (top 15 slices by max |Δ|)\n",
        table(
            worst[
                [
                    "trade_date",
                    "expiry",
                    "T",
                    "n_quotes",
                    "rmse_vp",
                    "max_abs_vp",
                    "k_at_max",
                    "strike_at_max",
                    "delta_at_max_vp",
                ]
            ].round(4)
        ),
        "\n### Per date\n",
        table(per_date.round(4)),
        "\nFull per date × expiry table: `reports/repair_E1_cost.csv`. Per-date pages: "
        "`reports/<date>_repaired.html` (raw solid, repaired dashed, clipped to the quoted "
        "range). Parameters and provenance: `data/store/surface/<date>/repaired/ssvi.json`.\n",
        "## Sources\n",
        table(pd.DataFrame(src, columns=["trade_date", "source_file", "source_sha256"])),
    ]
    Path("reports/repair_E1.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[:8]))
    if fails:
        sys.exit(f"{len(fails)} dense-grid failures: bug, record in BLOCKERS")


if __name__ == "__main__":
    main()
