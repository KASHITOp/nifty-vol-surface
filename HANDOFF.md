# Handoff — Nifty Volatility Surface Engine

## Run 7 status (2026-12-15): H0 scrub, G2 go public, G3 nightly publish

**H0 (committed): B-05 closed (D-68).** Two real NSE blobs stripped from all history with `git filter-repo --strip-blobs-with-ids`; 35 commits, order and dates unchanged; commit map in `docs/history-rewrite-commit-map.csv`; backup bundle `D:\vol-surface-backup-pre-scrub.bundle`. Old hashes below this line (G1 text) are as of the rewrite; the map translates them.

**G3 (committed): nightly publish.** `volsurface nightly --publish`: after build, checks and swap (or on an already-up-to-date day) it rebuilds under `/nifty-vol-surface/`, checks the pages build, and pushes only the site to `gh-pages` by fast-forward (no force, never master); any failure leaves Pages untouched and exits non-zero. `scripts/nightly.ps1` and `scripts/daily_smile_task.xml` now call it; the task is NOT registered. Tests use a temp bare remote (success pushes, failing check pushes nothing, rerun pushes nothing). Live screenshots: `uv run python scripts/shots_G3.py` -> `site/_shots/live-*.png` (reviewed; no overflow, JS errors or 4xx). Register with: `schtasks /create /xml D:\vol-surface\scripts\daily_smile_task.xml /tn DailySmileNightly`. Note: a path slip left a stray `D:/c/Users` folder (a temp site build); `D:/c` itself holds your own files, so delete only `D:/c/Users`.

**G2 (committed): public repo + Pages.** Repo https://github.com/KASHITOp/nifty-vol-surface (master); site https://kashitop.github.io/nifty-vol-surface/ served from orphan `gh-pages` (site files only). Built with `--base-url /nifty-vol-surface/`. In Git Bash set `MSYS_NO_PATHCONV=1` (or use PowerShell) or the prefix is rewritten to a Windows path; `build_site` now rejects a base-url not starting with `/`. Curl-verified: front page shows 2026-12-09, edition, blotter, archive, corrections, data json and an RBI link all 200.

## Run 6 status (2026-12-15): G0..G3 (rates, fixtures, go public, nightly publish)

**G0 (committed): point-in-time RBI rates, B-01 closed** (D-64, D-65). `data/rates/rates.csv` = nine hand-entered RBI 182-day T-bill
rows with press-release receipts; r = rate_pct/100 continuous as before; published_at = 18:00 IST on the auction day. All 88 dates
rebuilt (`baselines/post_G0/`, `uv run python scripts/baseline_G0.py`, diff `uv run python scripts/rates_G0.py` -> `reports/rates_G0.md`).
Impact: arbitrage flags 22 -> 23, mispricing 6 -> 6, WING_WARNING 43 -> 43, CP_GAP median 0.1588 -> 0.1515 vol pts, max |dForward| 10.06 bp,
max |dATM IV| 0.112 vol pts. C and C2 reruns kept in `baselines/post_G0/robustness/`; dated "Rates addendum" appended to both reports (verdicts unchanged).
Corrections & Receipts page now carries the dated rate table with RBI links.

**G1 (committed): synthetic fixtures, LICENSE (MIT), README stub; pre-flight found NSE files in history -> STOPPED (B-05).** Fixtures are
synthetic (D-66, `uv run python tests/fixtures/make_synthetic_bhavcopy.py`). History scan (D-67): gitleaks 0 secrets over 34 commits, but
commit `84b0d54 (rewritten 2026-12-15 to remove redistributed NSE files; old id 5cb9ae9)` contains the two trimmed real NSE zips. **G2 (public repo, Pages) and G3 (`nightly --publish`) were NOT run; nothing pushed,
history not rewritten.** To continue: choose in BLOCKERS B-05 (rewrite history / publish a squashed fresh repo / accept after checking NSE terms),
then run G2/G3. `gh` is logged in as KASHITOp. gitleaks is installed via winget.

## Run 4 status (2026-12-13)

**B3 (committed)**: D-34 vertex bound reverted to ±1 span (D-40). Lee flags on unquoted wings
are WING_WARNINGs, not arbitrage (D-41); smiles are clipped to the quoted range for display (D-42).
B4 vs post_A passes (`reports/equivalence_B3.md`) and B-02 is closed. `baselines/post_B3/` = all
88 dates: arbitrage flags 28 (butterfly 19, calendar 3, mispricing 6), WING_WARNING 43.
Runtimes in post_B3/runtime.csv were measured while the machine was loaded (median 15 s); a
solo warm build takes 3.4 s. A dated addendum in backtest_C.md records the C events under B3.

**C2 (committed)**: residual noise study, a data-quality measurement and not a trading claim.
The pre-registration (`reports/C2_prereg.md`, 8713f6c (rewritten 2026-12-15 to remove redistributed NSE files; old id 2d29b06)) was committed before any outcome.
`src/volsurface/noise.py` reuses the C loader and guard; its leak test fails without the guard
(`data/leak_guard_demo.log`). Results: H1 is supported in 3 of 5 |r| bins (about a quarter to
a third of a residual is gone by the next close). H2 is supported in 2 of 5 bins by the rule,
but the 1–2 vol pt bin rests on one thin-strike observation. `reports/residual_noise_C2.md` /
`.html`. Reproduce: `uv run python scripts/noise_C2.py` (on the B3 surfaces).

## Run 5 status: E2, The Daily Smile frontend

**F0 (committed): nightly runner + publish-safety.** `uv run volsurface nightly` (D-60), Task
Scheduler files `scripts\nightly.ps1` + `scripts\daily_smile_task.xml`, to import by hand (D-61,
README "Nightly"); `.gitignore` audit (D-62, open B-04); `site --base-url` (D-63). Tests:
`tests/test_nightly.py` (before 18:00, no file, success, failing check, partial download, rerun,
leak check, base-url, git audit). Next: you import the task; decide B-04 and B-01.

**E4 (committed)**: 3D surface across in ln(K/F)/sqrt(T) (D-58, geometry test passes in z) and a
"Tonight's Smile" box on the front page (D-59). Screenshots: `uv run python scripts/shots_E3.py`
(front, smile, blotter at 1440 and 390, 2026-12-09 and 2026-08-03).

**E3 (committed)**: frontend fix pass (D-53..D-57). 3D surface as ribbons plus common-interval
strips, static wireframe at 600 px and under; mobile nav wraps, tables become cards; stat boxes
read level, meaning, change; precision table in DESIGN.md; 3-5 headline variants per rule with no
consecutive repeat; ears; flagged-strike rings and butterfly bands on the smile charts. New tests in
`tests/test_site.py` (3D ranges over all 88 dates, meanings, headline variety, Playwright layout at
390 and 1440 using the installed Chrome; skipped if Chrome is missing). Screenshots:
`uv run python scripts/shots_E3.py` -> `site/_shots/` (both 2026-12-09 and 2026-08-03).

**E2 (committed)**: `uv run volsurface site` writes 180 pages to `site/` (gitignored), offline, for
all 88 dates: per edition a front page and a Smile Section, plus the Blotter, Back Issues and
Corrections & Receipts, and `site/data/<date>.json` with a receipt per value (D-49..D-52).
Front page for 2026-12-09: "Quiet Day at the Blotter". Front-page first load 205 KB. Checks in
`tests/test_site.py` (receipts, lookahead, raw-vs-repaired), each demoed failing in
`data/e2_checks_demo.log`. Screenshots: `uv run python scripts/shots_E2.py` -> `site/_shots/`
(needs Chrome installed). Preview: `.claude/launch.json` "site" serves `site/` on port 8766.

**E2-0 (committed)**: `DESIGN.md` (palette with checked contrast, type, grid, charts, numbers,
receipts, headline rules) and the headline engine `src/volsurface/web/headline.py` with
`tests/test_headline.py` (D-47, D-48). Fonts in `src/volsurface/web/static/fonts/` (OFL).

**E1 (committed)**: SSVI repaired surface written side by side (D-44, D-45). The raw fit,
flags and outputs are byte-identical with E1 on and off (tested). All 88 dates pass the dense-grid
butterfly and calendar checks with 0 failures. Repair cost: median RMSE 0.79 vol pts, worst 2.59;
worst max |Δ| 6.03 (deep left wing of a long-dated expiry). Much of that is SSVI's rigidity.
`reports/repair_E1.md`, `reports/repair_E1_cost.csv`, `reports/<date>_repaired.html`.
Reproduce: `uv run volsurface run-all --workers 6` then `uv run python scripts/repair_E1.py`.

**Open blockers**: B-01 (rates rows; needs you), B-03 (timing, minor).

## Run 3 status (2026-12-13): B2, D and C done

**Phase C (committed)**: pre-registration `reports/C_prereg.md` committed (401cad0 (rewritten 2026-12-15 to remove redistributed NSE files; old id fc30549)) before any
outcome was computed. Event study in `src/volsurface/events.py`, separate from the pipeline,
reading the per-date surfaces only through an as-of loader. 3 leakage tests in
`tests/test_events.py`; each fails with its guard removed (`data/leak_guard_demo.log`).
Result on 88 dates: 5 flags = 5 events; verdict **not shown** (too few events; CI includes 0).
`reports/backtest_C.md` / `.html`, observations `reports/backtest_C_obs.csv`.
Reproduce: `uv run volsurface run-all --workers 6` then `uv run python scripts/backtest_C.py`.


**Phase D (committed)**: 88 trade dates 2026-08-03 .. 2026-12-09 cached (sha256 manifest) and
built into `baselines/post_D/`; gaps 2026-09-14, 10-02, 10-20 (no file twice, D-37). Every date
< 10 s (median 5.8 s, max 8.9 s with 6 workers). Totals: butterfly 21, calendar 3, Lee 0,
mispricing 5, INSUFFICIENT_DATA 875 expiry-days, CP_GAP median 0.159 vol pts.
`reports/phase_D.md`. Fetch: `uv run python scripts/fetch_D.py`.


**B2 (committed)**: SVI vertex bound m in the quoted k-range (D-34), Lee flags labelled
PINNED/EXTRAPOLATED (D-35). All 24 post_A Lee flags were EXTRAPOLATED and vanish under the
bound; the bound binds on 195/243 expiries and moves fits (max |dIV| 1.49 vol pts), so B4
equivalence vs post_A fails and B-02 stays open for your decision. `reports/flag_diff_B2.md`,
`baselines/post_B2/`.

## Run 2 status (2026-12-12): Phase A and Phase B done

**Phase A (committed "Phase A")**: settings in `volsurface.toml`; A1 OI filter (min_oi 2210,
D-21) + exclusion ledger; A2 point-in-time rate from `data/rates/rates.csv` (one seed row,
see BLOCKERS); A3 parity forward for all expiries; A4 INSUFFICIENT_DATA guard + sigma floor.
- Flags 39 -> 33 (butterfly 4->2, calendar 1->1, Lee 28->24, mispricing 6->6).
- CP_GAP median 0.238 -> 0.180 vol pts. RMSE median 0.188 -> 0.181 vol pts.
- Full diff, attribution, sensitivity and call-outs: `reports/flag_diff_A.md`.
- Baselines: `baselines/pre_A/`, `baselines/stages_A/`, `baselines/post_A/`.
- Leak guards: `data/leak_guard_demo.log` shows both leak tests failing with the guard
  removed and passing once restored.
- Reproduce: `uv run python scripts/run_stages.py . baselines` then
  `uv run python scripts/flag_diff.py`.

**Phase B (committed "Phase B")**: B0 profile `data/profile_B0.txt` (SVI least squares was
80% of build time). B1 quasi-explicit SVI (exact inner solve, grid + batched zoom refine, no
Lee constraints, no warm start, D-32); B2 vectorised IV (D-33); loader reads one date's file;
B3 `volsurface run-all --workers N` across dates, byte-identical to 1 worker (tested).
- Warm single-process build: median 24.1 s -> 6.7 s per date; run-all 30 dates with 6 workers
  in 182 s. One date measured 11.0 s in one pass (BLOCKERS B-03).
- B4 vs post_A: max |dIV| 0.026 vol pts (limit 0.05), RMSE never worse by > 0.0004 (limit
  0.02), but 3 extra Lee-wing flags where the new fitter found a lower objective with the
  vertex beyond the data (BLOCKERS B-02, needs your decision). `reports/perf_B.md`.
- `baselines/post_B/` = Phase B outputs, same schema.

**Open blockers**: B-01 rates rows (needs you), B-02 B4 flag-set difference (needs you),
B-03 timing variance (minor).

---

# Run 1 handoff (2026-12-10)

**Status: done.** Phases 0–6 are committed locally (no remote, nothing pushed). 79 tests pass
offline; ruff and mypy --strict are clean. Reports were built for all 30 real trade dates.

## Results

- Real data: 30 official NSE UDiFF F&O bhavcopies, 2026-10-27 .. 2026-12-09, downloaded
  politely (≤ 1 request / 3 s), cached in `data/raw/` with sha256 in `manifest.json`.
- `reports/<date>.html` (30 files, self-contained, about 5 MB each, open offline) and
  `reports/summary.json`. Start with `reports/2026-12-09.html`.
- Fit quality: mean SVI RMSE 0.12–0.28 vol points per date; worst slice 0.54.
- Flags over 30 dates: 28 Lee-wing, 4 butterfly, 1 calendar, 6 mispricing.
  Full table and the proof list: `VERIFICATION.md`.
- Build artifacts with provenance per date: `data/store/surface/<date>/`.

## Resume / reproduce

```
cd D:\vol-surface
uv sync
uv run pytest
uv run volsurface fetch --days 30    # only downloads what is not cached
uv run volsurface ingest
uv run volsurface run-all            # ~1–2 min per date
uv run python scripts/summarize.py
```
One date: `uv run volsurface report --date 2026-12-09` (add `--as-of 2026-12-09T17:00` to
see the as-of guard refuse data not yet public).

## Decisions for your review (all in DECISIONS.md)

| ID | Short version | Worth a look? |
|---|---|---|
| D-01 | Project is in `D:\vol-surface`, not `C:\` (C: folder did not exist; session was on D:) | yes |
| D-02 | Planning docs in `.planning/` (GSD); review docs at the repo root | |
| D-03 | Data source: official UDiFF bhavcopy URL; format confirmed on a real file | |
| D-04 | available_at = trade date 18:00 IST (real zip timestamp: 17:54) | |
| D-05 | Forward: the listed future for monthlies; parity-implied for weeklies; spot·e^{rT} last resort | yes |
| D-06 | Liquidity flags: zero volume, < ₹0.50, \|k\|/(0.20√T) > 3, no forward | yes |
| D-07 | Parquet per trade date, read only via `load_asof` | |
| D-08 | ACT/365, 15:30 → 15:30, T = days/365 | |
| D-09 | r = 5.45% (RBI 182-day T-bill cut-off, 2026-06-24); no Dec-2026 print found | yes |
| D-10 | Fixtures are trimmed real files for 12-08 and 12-09 | |
| D-11 | OTM-only smiles; Brent [1e-4, 5] after a bounds check; failures get a reason code | |
| D-11a | Monthlies keep the future as F although parity says futures are 3–20 bp rich | **yes** |
| D-12 | Mispricing: > 2 vol pts AND > 2 robust σ (MAD) | |
| D-13 | SVI weights = vega, normalised, floor 0.05 | |
| D-14 | SVI fitted with box-bounded reparametrisation, 17 deterministic starts | |
| D-15 | ≥ 5 points to fit; arbitrage checks over the quoted k-range (±25% for butterfly) | |
| D-16 | Sticky-strike Black-76 Greeks; 25Δ via forward delta | |
| D-17 | **IVs use close, not settle**: NSE settle is theoretical for thin strikes | **yes** |
| D-18 | No fit for expiries with only a spot-carry forward | |
| D-19 | Report layout; surface drawn only where quoted | |
| D-20 | `reports/`, `data/` gitignored | |

Open questions for you:
1. **D-11a**: switch monthly expiries to the parity forward too? It is one condition in
   `forwards.py`. It would remove the small put/call kink at F and match how the weeklies
   are done.
2. **D-17**: happy with close + excluding settle ≠ close rows? The alternative is VWAP-like
   prices, which the bhavcopy does not have.
3. **D-09**: plug in the current 91-day T-bill yield (`config.RISK_FREE_RATE`).
4. Degenerate V-shaped SVI fits (σ at the 1e-4 bound) are flagged, not prevented. A lower σ
   bound (e.g. 0.005) or an SSVI/Gatheral-Jacquier repaired fit would fix it.

## Blockers

None (BLOCKERS.md). The official archive served every request on the first try.

## Not built (optional per spec)

- Repaired arbitrage-free fit alongside the raw one.

## Next steps

1. **Live intraday chain via a broker API** (e.g. Kite Connect / Upstox / Dhan) feeding the same
   `build_surface` input: bid/ask instead of close, a real-time forward, and available_at = quote time.
2. **Frontend** (Hallmark): the report sections map 1:1 to `data/store/surface/<date>/`
   outputs (surface.json, term_structure.csv, mispricing.csv).
3. **Backtest of mispricing flags**: for each flag (as-of safe), track the next-day
   IV/price change of that strike against the fitted vol. The row_ids and available_at
   needed for a no-lookahead backtest are already stored.
4. Speed: a full date takes 25–100 s, almost all of it SVI multi-starts. Fewer starts after
   the first good fit, or warm-starting from the previous day's parameters, would cut it 5–10×.
5. Repaired SVI / SSVI fit, plus the forward choice from open question 1.

**G4 (2026-12-15).** Nightly is catch-up (D-69). First real run at ~16:05 IST built 2026-12-10, 11, 14 from NSE, skipped 15 (not public before 18:00 IST), swapped site/ and pushed gh-pages once; live front page shows 2026-12-14, Back Issues lists the new editions. 15 Dec comes with tonight's run. No task files changed; the task is still unregistered.
**G5 (2026-12-15).** Task `DailySmileNightly` registered (run as karta, interactive). First scheduled run: 2026-12-15 21:15 IST, expected to build and publish 2026-12-15 as No. 92. Check logs\nightly\run-2026-12-15.log.

**H1 (2026-12-15).** README rewritten and `docs/` filled: `WRITEUP.md`, `LINKEDIN.md` (two drafts), `PORTFOLIO_CARD.md`, screenshots in `docs/img/`. Every doc ends with a numbers table tying each figure to its file. Repo About updated. Commit fbab6ab, pushed. Images are the live `*-1440` screenshots; the brief's `site/_shots/front-2026-12-09-1440.png` did not exist. Not checked: the README is about 930 words including the tables, slightly over the 900 target.
**E5 (2026-12-16).** What Is This? (`about.html`) and The Masthead (`masthead.html`) are live; nav has 7 items (one row at 1440, three rows at 390), footer credit on every page. `site --publish` published them. Screenshots: `uv run python scripts/shots_E5.py [site_dir] [out_dir]`. The nightly kept working through this: 2026-12-15 and 2026-12-16 were built and published by the scheduled task.
