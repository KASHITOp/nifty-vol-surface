"""Phase C2: run the pre-registered mispricing backtest (reports/C_prereg.md) on the 88 built
dates and write reports/backtest_C.md, reports/backtest_C.html, reports/backtest_C_obs.csv."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from volsurface import events
from volsurface.config import load_settings
from volsurface.ingest import available_at_for

sys.path.insert(0, str(Path(__file__).parent))
from flag_diff import table

STORE = Path("data/store")
WEEK = (pd.Timestamp("2026-11-30"), pd.Timestamp("2026-12-07"))
GROUPS = ("event", "matched", "near_miss")


def ci(x: float, lo: float, hi: float, p: int = 3) -> str:
    return "n/a" if np.isnan(x) else f"{x:.{p}f} [{lo:.{p}f}, {hi:.{p}f}]"


def headline(obs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, diffs = [], []
    for h in events.HORIZONS:
        for g in GROUPS:
            s = events.summarize(obs, g, h)
            rows.append(
                {
                    "h": h,
                    "group": g,
                    "n_obs": s["n_obs"],
                    "n": s["n"],
                    "attrition beyond/absent": f"{s['beyond']}/{s['absent']}",
                    "hit rate [Wilson 95%]": ci(
                        float(s["hit"]), float(s["hit_lo"]), float(s["hit_hi"]), 2
                    ),
                    "mean R_h vp [boot 95%]": ci(
                        float(s["mean_R"]), float(s["mean_R_lo"]), float(s["mean_R_hi"])
                    ),
                    "median R_h vp [boot 95%]": ci(
                        float(s["median_R"]), float(s["median_R_lo"]), float(s["median_R_hi"])
                    ),
                    "mean frac reverted [boot 95%]": ci(
                        float(s["mean_frac"]), float(s["mean_frac_lo"]), float(s["mean_frac_hi"])
                    ),
                }
            )
        for c in ("matched", "near_miss"):
            d = events.difference(obs, c, h)
            diffs.append(
                {
                    "h": h,
                    "event minus": c,
                    "diff mean R_h vp [boot 95%]": ci(
                        float(d["diff"]), float(d["lo"]), float(d["hi"])
                    ),
                    "dropped draws": d["dropped"],
                }
            )
    return pd.DataFrame(rows), pd.DataFrame(diffs)


def explore(ev: pd.DataFrame) -> list[str]:
    ev = ev.assign(
        money=pd.cut(
            ev["k"].abs(),
            [0, 0.02, 0.05, np.inf],
            right=False,
            labels=["|k|<0.02", "0.02-0.05", ">0.05"],
        ),
        dte=pd.cut(
            (ev["expiry"] - ev["trade_date"]).dt.days,
            [-1, 7, 30, np.inf],
            labels=["<=7d", "8-30d", ">30d"],
        ),
        month=ev["trade_date"].dt.strftime("%Y-%m"),
    )
    out = []
    for col in ("option_type", "money", "dte", "month"):
        t = (
            ev.groupby(col, observed=True)
            .agg(n=("r_t", "size"), mean_R_h1=("R_h1", "mean"), mean_R_h3=("R_h3", "mean"))
            .round(3)
            .reset_index()
        )
        out += [f"**By {col}**\n", table(t), ""]
    return out


def main() -> None:
    st = load_settings()
    cal = events.surface_dates(STORE)
    obs, n_raw = events.decisions_asof(STORE, available_at_for(cal[-1]), st.vol_pts, st.n_sigma)
    n_pipe = sum(len(pd.read_csv(p)) for p in sorted((STORE / "surface").glob("*/mispricing.csv")))
    assert n_raw == n_pipe, (n_raw, n_pipe)  # same flags as the pipeline's mispricing.csv
    obs = events.outcomes(STORE, obs, cal)
    obs.to_csv("reports/backtest_C_obs.csv", index=False)
    head, diffs = headline(obs)
    ok, why = events.works(obs)
    ev = obs[obs["group"] == "event"]
    in_week = ev["trade_date"].between(*WEEK)
    ex = obs[~obs["trade_date"].between(*WEEK)]
    head_x, diffs_x = headline(ex)
    q = events.load_surface_asof(STORE, available_at_for(cal[-1]))
    src = q.groupby("trade_date")[["source_file", "source_sha256"]].first().reset_index()
    prereg = subprocess.run(
        ["git", "log", "--format=%h %cI", "-1", "--", "reports/C_prereg.md"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    n_ev = len(ev)
    verdict = (
        f"**Verdict: {'works' if ok else 'not shown'}.** Over {len(cal)} trade dates "
        f"({cal[0]} .. {cal[-1]}) the shipped surface raised {n_raw} mispricing flags, "
        f"{n_ev} distinct events after the 5-day dedupe. "
        + (
            "That is far too few to test anything: the pre-registered rule needs at least 10 "
            "events with an outcome at h=1 and h=3, so the result is 'not shown' whatever the "
            "point estimates say. The numbers below describe these few contracts and nothing "
            "more; they are not evidence for or against reversion of mispricing flags. "
            if n_ev < 10
            else ""
        )
        + f"{int(in_week.sum())} of the {n_ev} events fall in the week 2026-11-30 .. 2026-12-07, "
        f"and {int((ev['st_h3'] != 'ok').sum())} of {n_ev} have no h=3 outcome (the contract left "
        "the fitted universe or t+3 is past the last date). "
        + "The near-miss comparison, which asks whether the flag threshold adds anything "
        "beyond plain regression to the mean, cannot be settled at this sample size. "
        "A real test needs far more history or a lower flag threshold, and a lower threshold "
        "would be a new, separately pre-registered analysis."
    )
    md = [
        "# Phase C: lookahead-free backtest of mispricing flags\n",
        f"Pre-registered in `reports/C_prereg.md` (commit {prereg}"
        "; rewritten 2026-12-15 to remove redistributed NSE files, "
        "old ids in docs/history-rewrite-commit-map.csv), committed before any "
        "outcome was computed. Rules applied exactly as written; nothing was changed after "
        "seeing results.\n",
        verdict + "\n",
        "## Headline (all horizons, both controls)\n",
        f"Raw flags {n_raw} (= rows of the pipeline's mispricing.csv files), deduped events "
        f"{n_ev}, matched controls {int((obs['group'] == 'matched').sum())}, near-miss "
        f"controls {int((obs['group'] == 'near_miss').sum())}. R_h in vol pts; attrition "
        "'beyond' = t+h after the last built date, 'absent' = contract not in t+h's fitted "
        f"universe. Cluster bootstrap by date, {events.N_BOOT} draws, seed {events.SEED}.\n",
        table(head),
        "",
        table(diffs),
        "\n### Pre-registered criterion\n",
        "\n".join(f"- {w}" for w in why),
        f"- overall: **{'works' if ok else 'not shown'}**\n",
        "## Events\n",
        table(
            ev[
                [
                    "trade_date",
                    *events.KEY,
                    "k",
                    "volume",
                    "oi",
                    "r_t",
                    "thr",
                    "r_h1",
                    "r_h2",
                    "r_h3",
                    "r_h5",
                    "R_h1",
                    "R_h3",
                    "row_id",
                ]
            ].round({c: 3 for c in ev.columns if ev[c].dtype.kind == "f"})
        ),
        "\n## Concentration check (week 2026-11-30 .. 2026-12-07)\n",
        f"Events in that week: {int(in_week.sum())} of {n_ev}. Headline rerun excluding "
        "those dates (all groups):\n",
        table(head_x[head_x["h"].isin([1, 3])]),
        "",
        table(diffs_x[diffs_x["h"].isin([1, 3])]),
        "\n## Exploratory breakdowns (descriptive only, not part of the verdict)\n",
        *explore(ev),
        "## Sources\n",
        "Per-date surfaces `data/store/surface/<date>/quotes.parquet`, each built from the one "
        "bhavcopy below (sha256 in `data/raw/manifest.json`). Rate: `data/rates/rates.csv` "
        "(sha256 in `data/rates/manifest.json`). Observations with row ids: "
        "`reports/backtest_C_obs.csv`.\n",
        table(src.assign(trade_date=src["trade_date"].dt.date)),
    ]
    text = "\n".join(md)
    Path("reports/backtest_C.md").write_text(text, encoding="utf-8")
    html = [
        "<!doctype html><meta charset='utf-8'><title>Phase C backtest</title>",
        "<style>body{font:14px system-ui;max-width:1100px;margin:2em auto;padding:0 1em}"
        "table{border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccc;"
        "padding:2px 6px}</style>",
        "<h1>Phase C: lookahead-free backtest of mispricing flags</h1>",
        f"<p>{verdict.replace('**', '')}</p>",
        "<h2>Headline</h2>",
        head.to_html(index=False),
        diffs.to_html(index=False),
        "<h2>Pre-registered criterion</h2><ul>" + "".join(f"<li>{w}</li>" for w in why) + "</ul>",
        f"<h2>Concentration check</h2><p>Events in 2026-11-30 .. 2026-12-07: "
        f"{int(in_week.sum())} of {n_ev}.</p>",
        head_x[head_x["h"].isin([1, 3])].to_html(index=False),
        "<h2>Sources</h2>",
        src.to_html(index=False),
        f"<p>Pre-registration commit {prereg}. Full report: backtest_C.md.</p>",
    ]
    Path("reports/backtest_C.html").write_text("\n".join(html), encoding="utf-8")
    print(text[: text.index("## Events")])


if __name__ == "__main__":
    main()
