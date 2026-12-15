# Blockers

None. The official archive served all 30 requested trade dates (2026-10-27 .. 2026-12-09) on
the first attempt, at ≤ 1 request per 3 s. 2026-11-10 and 2026-11-24 returned no file
(market holidays). 2026-12-10's file was not yet published when fetched (~06:30 IST).

If the archive starts blocking later: download
`https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip`
in a browser, drop it into `data/raw/`, then run `uv run volsurface ingest`. Manually placed
files are registered in the manifest with their sha256 and are never re-downloaded.

## B-01 (CLOSED 2026-12-15 by G0)

Resolved by user decision (D-64): rates are a hand-entered RBI table, a documented exception to the NSE-only rule. `data/rates/rates.csv` now has nine RBI 182-day T-bill rows with press-release receipts (D-65); all 88 dates rebuilt; effect in `reports/rates_G0.md`.

## B-02 (CLOSED 2026-12-13 by B3)

Resolution: the D-34 vertex bound was reverted (D-40), and Lee flags on unquoted wings are WING_WARNINGs, not arbitrage (D-41). B4 vs post_A passes: max |dIV| 0.0256 vol pts, RMSE +0.0004 at most, arbitrage flag sets identical (9 = 9). The 3 extra Lee flags from the Phase B fitter are WING_WARNINGs (27 vs 24). `reports/equivalence_B3.md`.

History:

**Update after B2 (D-34 vertex bound):** the bound binds on 195 of 243 fitted expiries. All 24 post_A Lee flags were EXTRAPOLATED and all disappear; flags 33 -> 9; 138 expiries fail the IV/RMSE equivalence (max |dIV| 1.49 vol pts, RMSE +0.06 max). Flag sets cannot match post_A. Decision needed: keep the bound (Lee flags only from pinned wings), or relax it. Details: reports/flag_diff_B2.md.

Original note:

The Phase B fitter matches post_A on every quoted strike (max |dIV| 0.026 vol pts, limit 0.05;
RMSE never worse by more than 0.0004 vol pts, limit 0.02) but adds 3 Lee-wing flags:
2026-10-27 (2026-11-17 right), 2026-12-07 (2027-02-23 right), 2026-12-08 (2027-01-05 right).
In each the new fitter reaches a lower objective with the SVI vertex beyond the last quoted
strike, where the wing slope is not pinned by data (slope ~1 vs 33-48). The old fit stopped at
a slightly worse point. Tolerances were not loosened. Decision needed from you: accept the new
fitter (flags follow the better optimum), or add an identifiability rule for wings beyond the
data (e.g. keep m inside the quoted range), which must be decided before seeing its flag
effect. Details: reports/perf_B.md.

## B-03 (open, minor): one date measured above 10 s in one timing pass

Warm single-process build times: median 6.7 s over 30 dates; 2026-10-29 measured 10.98 s in the
final pass but 6.78 s when timed alone minutes earlier (run-to-run variance on this machine,
external drive). Where the time goes (reports/perf_B.md, B0 profile): the SVI grid + refine
(~4-5 s for 8-9 fitted expiries), vectorised IV and pandas filtering (~1-2 s). A faster refine
(fewer candidates) would change fits after B4 was measured, so it was not done.

## B-04 (CLOSED 2026-12-15 by G1)

The tree no longer holds any NSE file: `tests/fixtures/bhavcopy/` now has synthetic files in the exact UDiFF layout, made by `tests/fixtures/make_synthetic_bhavcopy.py` (D-66). `scripts/make_fixture.py`, which trimmed real files, was deleted. The real files are still in git history: B-05.

## B-05 (CLOSED 2026-12-15 by H0, D-68): real NSE bhavcopy files are in git history

The full-history pre-flight (`git log --all`, 34 commits, one branch `master`, no remote) found:
- **NSE bhavcopy committed:** commit `84b0d54 (rewritten 2026-12-15 to remove redistributed NSE files; old id 5cb9ae9)` (2026-12-10, "Phase 1: official NSE UDiFF bhavcopy ingest ...") added two trimmed copies of real NSE files, which are still reachable in history:
  - `tests/fixtures/bhavcopy/BhavCopy_NSE_FO_0_0_0_20261208_F_0000.csv.zip`
  - `tests/fixtures/bhavcopy/BhavCopy_NSE_FO_0_0_0_20261209_F_0000.csv.zip`
  The synthetic replacements are in the working tree (same paths), but pushing `master` would publish those old blobs.
- **Secrets: none.** gitleaks 8.30.1 over all 34 commits (`git log --all`): 0 findings. No `.env`, key, token, `.parquet` or `data/raw|store` path was ever committed.

Nothing was pushed and history was not rewritten. G2 (public repo, Pages) and G3 (nightly `--publish`) were not run, as instructed.

Options (your call): (a) rewrite history to drop the two paths from commit `84b0d54 (rewritten 2026-12-15 to remove redistributed NSE files; old id 5cb9ae9)` (e.g. `git filter-repo --path tests/fixtures/bhavcopy --invert-paths`, then re-add the synthetic files) and then publish; (b) publish a fresh repository seeded from a single squashed commit of the current tree, keeping this repository private as the full record; (c) accept the trimmed files after checking NSE's redistribution terms. Say which and rerun G2/G3.

