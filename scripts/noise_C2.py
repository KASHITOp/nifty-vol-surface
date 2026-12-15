"""C2-2: run the pre-registered residual noise study (reports/C2_prereg.md) on the 88 built dates;
write reports/residual_noise_C2.md and .html."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

from volsurface import events, noise
from volsurface.ingest import available_at_for

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import table

STORE = Path("data/store")


def ci(x: float, lo: float, hi: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:.3f} [{lo:.3f}, {hi:.3f}]"


def main() -> None:
    cal = events.surface_dates(STORE)
    obs, dropped = noise.observations(STORE, available_at_for(cal[-1]))
    obs = noise.with_outcomes(STORE, obs)
    head = noise.headline(obs)
    t1, t2 = noise.h1(head), noise.h2(obs)
    show = head.assign(
        **{
            "mean R_h vp [95%]": [
                ci(*r) for r in head[["mean_R", "mean_R_lo", "mean_R_hi"]].to_numpy()
            ],
            "mean frac_h [95%]": [
                ci(*r) for r in head[["mean_frac", "mean_frac_lo", "mean_frac_hi"]].to_numpy()
            ],
            "attrition beyond/absent": head["beyond"].astype(str)
            + "/"
            + head["absent"].astype(str),
        }
    )[
        [
            "h",
            "r_bin",
            "liq",
            "n_obs",
            "n",
            "n_contracts",
            "n_dates",
            "attrition beyond/absent",
            "mean R_h vp [95%]",
            "mean frac_h [95%]",
        ]
    ]
    c = head.set_index(["h", "r_bin", "liq"])
    prereg = subprocess.run(
        ["git", "log", "--format=%h", "-1", "--", "reports/C2_prereg.md"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    q = events.load_surface_asof(STORE, available_at_for(cal[-1]))
    src = q.groupby("trade_date")[["source_file", "source_sha256"]].first().reset_index()
    src["trade_date"] = src["trade_date"].dt.date
    ok1 = obs[obs["st_h1"] == "ok"]

    def f(h: int, b: str, liq: str) -> str:
        r = c.loc[(h, b, liq)]
        if pd.isna(r["mean_frac"]):
            return f"n/a (n={int(r['n'])})"
        return (
            f"{r['mean_frac']:.0%} [{r['mean_frac_lo']:.0%}, {r['mean_frac_hi']:.0%}] "
            f"(n={int(r['n'])})"
        )

    meaning = (
        "**What it means for EOD option closes.** Pooled over liquidity, the share of a "
        f"residual gone by the next close is {f(1, '[0.25,0.5)', 'all')} for 0.25–0.5 vol pt "
        f"residuals, {f(1, '[0.5,1)', 'all')} for 0.5–1 vol pt and {f(1, '[1,2)', 'all')} "
        "for 1–2 vol pt. So about a quarter to a third of a typical residual on an "
        "end-of-day close is noise that is gone by the next day. For a 1–2 vol pt residual "
        f"split by liquidity: 1–10 contracts {f(1, '[1,2)', '1-10')}, > 1000 contracts "
        f"{f(1, '[1,2)', '>1000')}. The 1–10 figure is a single observation, so its bootstrap "
        "CI is degenerate and carries no information. H2's 'supported' in that bin rests on "
        "that one point too: it passes the pre-registered rule, but it is not evidence. "
        "The usable liquidity contrast is in the 0.5–1 vol pt bin: 1–10 contracts "
        f"{f(1, '[0.5,1)', '1-10')} vs > 1000 contracts {f(1, '[0.5,1)', '>1000')}. "
        "Thin strikes look noisier, but thin-strike observations are rare in this filtered "
        "universe. Without bid/ask, none of this says a deviation was tradable."
    )
    h1_all = (
        "supported in every bin"
        if (t1["H1"] == "supported").all()
        else "not supported in every bin"
    )
    md = [
        "# C2: residual noise study (data quality, not a trading claim)\n",
        "This measures how much SVI residuals on NSE bhavcopy **closing prices** revert from "
        "one day to the next. It is a data-quality measurement, not a trading claim: "
        "bhavcopy has no bid/ask, and option closes are not synchronous with each other or "
        "with the underlying. A reverting residual is not a profit after costs.\n",
        f"Pre-registered in `reports/C2_prereg.md` (commit {prereg}"
        "; rewritten 2026-12-15 to remove redistributed NSE files, "
        "old ids in docs/history-rewrite-commit-map.csv) before any outcome was "
        f"computed; rules applied as written. Surfaces: B3 code (commit 5f75594), {len(cal)} "
        f"dates {cal[0]} .. {cal[-1]}. Universe: {len(obs)} quote-days "
        f"({obs[events.KEY].drop_duplicates().shape[0]} contracts); with an h=1 outcome "
        f"{len(ok1)} on {ok1['trade_date'].nunique()} dates. Excluded: {dropped}. "
        f"Cluster bootstrap by date, {events.N_BOOT} draws, seed {events.SEED}.\n",
        meaning + "\n",
        "## H1: mean frac_1 > 0 in every |r| bin (all volume buckets pooled)\n",
        table(t1.round(3)),
        f"\n**H1 overall: {h1_all}.**\n",
        "## H2: frac_1 higher for 1–10 contracts than for > 1000, within each |r| bin\n",
        table(t2.round(3)),
        f"\n**H2: supported in {int((t2['H2'] == 'supported').sum())} of {len(t2)} bins.**\n",
        "## Headline: |r| bin × liquidity × h ('all' = pooled)\n",
        "R_h = −sign(r_t)·(r_{t+h} − r_t) in vol pts; frac_h = R_h/|r_t|. Attrition: "
        "'beyond' = t+h past the last date, 'absent' = contract not in t+h's universe.\n",
        table(show),
        "\n## Known limitation\n",
        "The same contract appears on consecutive dates. The date bootstrap covers "
        "cross-sectional dependence, not serial dependence, so the CIs are somewhat too narrow. "
        "In the smallest |r| bin frac_h divides by a tiny |r_t|, so its mean is noisy by "
        "construction.\n",
        "## Sources\n",
        "Per-date surfaces `data/store/surface/<date>/quotes.parquet`, each built from one "
        "bhavcopy (sha256 below and in `data/raw/manifest.json`).\n",
        table(src),
    ]
    text = "\n".join(md)
    Path("reports/residual_noise_C2.md").write_text(text, encoding="utf-8")
    html = [
        "<!doctype html><meta charset='utf-8'><title>C2 residual noise</title>"
        "<style>body{font:14px "
        "system-ui;max-width:1200px;margin:2em auto;padding:0 1em}table{border-collapse:collapse;"
        "font-size:12px}td,th{border:1px solid #ccc;padding:2px 6px}</style>",
        "<h1>C2: residual noise study (data quality, not a trading claim)</h1>",
        f"<p>{md[1]}</p><p>{meaning.replace('**', '')}</p>",
        "<h2>H1</h2>",
        t1.round(3).to_html(index=False),
        "<h2>H2</h2>",
        t2.round(3).to_html(index=False),
        "<h2>Headline</h2>",
        show.to_html(index=False),
        "<h2>Sources</h2>",
        src.to_html(index=False),
        f"<p>Pre-registration commit {prereg}. Full report: residual_noise_C2.md.</p>",
    ]
    Path("reports/residual_noise_C2.html").write_text("\n".join(html), encoding="utf-8")
    print(text[: text.index("## Headline")])


if __name__ == "__main__":
    main()
