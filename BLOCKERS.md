# Blockers

None. The official archive served all 30 requested trade dates (2026-10-27 .. 2026-12-09) on
the first attempt, at ≤ 1 request per 3 s. 2026-11-10 and 2026-11-24 returned no file
(market holidays). 2026-12-10's file was not yet published when fetched (~06:30 IST).

If the archive starts blocking later: download
`https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip`
in a browser, drop it into `data/raw/`, then run `uv run volsurface ingest`. Manually placed
files are registered in the manifest with their sha256 and are never re-downloaded.

## B-01 (open): rates.csv needs more RBI rows — user to approve source + supply rows

`data/rates/rates.csv` holds one row only: the 5.45% 182-day T-bill (auction 2026-06-24),
published_at set conservatively to 2026-06-25 09:00 IST because the exact RBI release time
was not verified. Every build uses this row. The run was offline and told not to fetch RBI
data or add rates from memory. Needed from you: approve a source (e.g. RBI weekly auction
results) and supply rows with their real publication datetimes; run `volsurface ingest` to
refresh the manifest sha256.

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
