# Verification

Status at the end of the unattended run (2026-12-10). Commands to reproduce:

```
uv sync
uv run pytest            # offline, committed fixtures only
uv run ruff check . ; uv run ruff format --check .
uv run mypy              # --strict on src/
```

## What is proven (by tests against known answers)

| Claim | Evidence |
|---|---|
| Ingest keeps only NIFTY index options/futures and types every field | `test_schema`: dtypes equal the declared schema; 20 planted non-NIFTY rows are dropped; futures have no strike/option type. |
| Every row carries provenance, and `row_id` really points at the source line | `test_provenance_on_every_row`; `test_row_id_points_at_the_source_line` re-opens the zip and checks symbol, strike, type and price on 50 sampled rows. |
| **No lookahead** | `test_planted_future_file_never_leaks`: a 2026-12-10 file is planted in the store. As of 2026-12-09 23:59 IST it is invisible; as of 2026-12-09 17:59 even the 12-09 file is invisible (public at 18:00); as of 2026-12-10 18:00 it appears, which shows the test can fail. `test_build_refuses_data_not_yet_public` checks the same rule through the CLI. `load_asof` refuses naive timestamps. |
| Cached downloads are never re-fetched | `test_cached_file_never_redownloaded` (network patched to raise). |
| Liquidity filters flag and never delete | `test_liquidity_filters_flag_not_delete`, including the theoretical-settle flag. |
| Black-76 is correct | Haug's reference value (F = K = 19, T = 0.75, r = 10%, σ = 28% → 1.7011); agreement to 1e-7 relative with direct numerical integration of the lognormal payoff at three parameter sets; the put-call parity identity to 1e-8. |
| IV solver round-trips | price → IV → price within 1e-8 (absolute, F = 100) over 7 moneyness × 6 vols (3%–200%) × 6 maturities (2 days to 3 years) × call/put, and recovers the vol to 1e-6 where there is time value. |
| Prices outside the bounds are flagged, not forced | below intrinsic, above max, ≤ 0, and prices needing σ > 5 each return NaN with a reason. |
| Parity check works | Synthetic Black-76 chain gives residual < 1e-8; a planted +12 error is found at exactly that strike with size 12. |
| Parity forward is right | Recovers F to 1e-8 from a synthetic chain. |
| SVI fit recovers known parameters | Noiseless: all five parameters to 1e-6 relative (fit RMSE < 1e-12) for a short-dated and a long-dated slice. Noisy (0.2 vol pt): fitted curve within 0.2 vol pt of the truth; identical results across runs (deterministic). The constraints hold on noisy data. |
| Durrleman g is implemented correctly | Matches a finite-difference g to 1e-4 relative. |
| Butterfly arbitrage is detected | Vogt's slice from Gatheral & Jacquier (2014) is flagged once, worst at k ≈ 0.88, g ≈ −0.033. |
| Calendar arbitrage is detected | A planted later slice with lower right-wing total variance is flagged on the right interval with the exact shortfall. |
| Clean surface passes | Two well-behaved slices give no butterfly, calendar or Lee flags. |
| Greeks are correct | delta, gamma, vega and theta match central finite differences of the Black-76 price on 36 cases (moneyness 0.9 to 1.08, σ 12% and 35%, T from 7 days to 1.5 years, call/put). |
| Mispricing flags fire only when they should | Silent on clean data with 0.3 vol pt noise; both planted outliers (+5, −3 vol pts) flagged with direction and full provenance; a 1.5 vol pt outlier is not flagged (under the 2 vol pt floor). |
| 25Δ RR/BF | Flat smile gives RR = BF = 0; the solved strikes have forward delta 0.25 / 0.75 to 1e-10; skewed smile gives RR < 0 and BF > 0. |
| End to end | `test_cli.py`: ingest → report on the real-data fixtures; HTML is self-contained (no external script) with every section and the provenance footer; every SVI slice lists its source `row_id`s; mean fit RMSE under 1 vol point. |

## What is not proven

- Reasonableness on real data is checked by inspection (see results below), not against an
  external vendor surface. No independent NIFTY IV source was available offline.
- The SVI fit's global optimality: it uses 17 deterministic starts. That recovers known
  parameters, but a better local minimum could exist on odd real smiles.
- Calendar checks only compare consecutive fitted expiries over their common quoted k-range.
- No test covers the live download path. It ran once for real (30 files, no errors) and is
  not part of the offline suite.

## Known limitations

1. **EOD only.** One snapshot per day at the close; no intraday, no bid/ask.
2. **Settle-price caveat (D-17).** NSE's `SttlmPric` for thinly traded options is a theoretical
   price. IVs use `ClsPric` and drop rows where settle ≠ close. Close is the last-half-hour
   weighted price, which can still be stale for strikes that traded little.
3. **Forward choice (D-05, D-11a).** Monthly expiries use the listed future, as specified.
   Parity shows futures 3–20 bp richer than the option-implied forward on liquid strikes.
   That is mild at the money but systematic. Weeklies use a parity-implied forward.
4. **Rate assumption (D-09).** A constant 5.45% (RBI T-bill, June 2026). It affects only
   discounting, so a 50 bp error moves 1-month IVs by under 0.1 vol point.
5. **Illiquid wings.** Far wings, zero-volume, sub-₹0.50 and theoretical-settle strikes are
   excluded. Long-dated expiries (2027-09 onwards) mostly have too few points to fit.
6. **Greeks are sticky-strike.** No smile dynamics in delta.
7. **No repaired (arbitrage-free) fit.** Flags only; the optional repaired SVI was not built.
8. **Degenerate V-shaped fits.** On some sparse or kinked slices SVI collapses to σ at its
   1e-4 bound (a V shape with near-zero minimum variance). The butterfly check flags these
   honestly; e.g. 2026-12-02, Feb-27 slice, g = −519 at the kink. Fit status still says
   "fitted": read butterfly flags with large |g| as "bad fit" rather than "market arbitrage".

## Final run (2026-12-10)

- `uv run pytest`: **79 passed**, offline. Leak tests re-run separately: 2 passed.
- `uv run ruff check .`, `uv run ruff format --check .`: clean. `uv run mypy` (strict): clean.
- `uv run volsurface run-all` on all **30 real trade dates** (2026-10-27 .. 2026-12-09):
  30 HTML reports in `reports/`, `reports/summary.json`.
  - 9–11 expiries fitted per date, 504–629 quotes used per date.
  - Mean SVI fit RMSE 0.12–0.28 vol points per date; worst single slice 0.54 vol points.
  - Arbitrage flags over all 30 dates: 28 Lee-wing (mostly long-dated slices with few
    points), 4 butterfly (3 small, one degenerate fit, see limitation 8), 1 calendar
    (2026-10-27, 17-Nov → 23-Nov at k = 0.099, shortfall 4.4e-5 in total variance), 0 negative variance.
  - Mispricing flags: 6 in total (2026-11-30: 1, 12-01: 3, 12-04: 1, 12-07: 1); none on the
    other 26 dates.

Per-date table:

| date | expiries fitted | rows used | mean RMSE (vol pts) | max RMSE | butterfly | calendar | Lee wing | mispricing |
|---|---|---|---|---|---|---|---|---|
| 2026-10-27 | 9 | 504 | 0.25 | 0.54 | 0 | 1 | 3 | 0 |
| 2026-10-28 | 10 | 536 | 0.21 | 0.40 | 0 | 0 | 2 | 0 |
| 2026-10-29 | 10 | 545 | 0.19 | 0.33 | 0 | 0 | 2 | 0 |
| 2026-10-30 | 10 | 539 | 0.14 | 0.27 | 0 | 0 | 0 | 0 |
| 2026-11-02 | 10 | 518 | 0.15 | 0.33 | 0 | 0 | 0 | 0 |
| 2026-11-03 | 9 | 508 | 0.13 | 0.22 | 1 | 0 | 0 | 0 |
| 2026-11-04 | 11 | 543 | 0.12 | 0.21 | 1 | 0 | 0 | 0 |
| 2026-11-05 | 10 | 567 | 0.14 | 0.24 | 0 | 0 | 0 | 0 |
| 2026-11-06 | 10 | 610 | 0.18 | 0.26 | 0 | 0 | 0 | 0 |
| 2026-11-09 | 9 | 543 | 0.15 | 0.23 | 0 | 0 | 1 | 0 |
| 2026-11-11 | 10 | 589 | 0.18 | 0.27 | 0 | 0 | 1 | 0 |
| 2026-11-12 | 10 | 598 | 0.19 | 0.31 | 0 | 0 | 1 | 0 |
| 2026-11-13 | 10 | 593 | 0.18 | 0.24 | 0 | 0 | 0 | 0 |
| 2026-11-16 | 10 | 556 | 0.25 | 0.43 | 0 | 0 | 0 | 0 |
| 2026-11-17 | 9 | 554 | 0.23 | 0.41 | 0 | 0 | 1 | 0 |
| 2026-11-18 | 10 | 566 | 0.20 | 0.29 | 0 | 0 | 0 | 0 |
| 2026-11-19 | 10 | 595 | 0.21 | 0.31 | 0 | 0 | 1 | 0 |
| 2026-11-20 | 10 | 612 | 0.21 | 0.33 | 0 | 0 | 0 | 0 |
| 2026-11-23 | 9 | 578 | 0.22 | 0.33 | 0 | 0 | 2 | 0 |
| 2026-11-25 | 10 | 607 | 0.19 | 0.34 | 0 | 0 | 1 | 0 |
| 2026-11-26 | 10 | 627 | 0.23 | 0.48 | 0 | 0 | 0 | 0 |
| 2026-11-27 | 10 | 629 | 0.19 | 0.31 | 0 | 0 | 1 | 0 |
| 2026-11-30 | 10 | 597 | 0.25 | 0.41 | 1 | 0 | 0 | 1 |
| 2026-12-01 | 9 | 554 | 0.28 | 0.51 | 0 | 0 | 2 | 3 |
| 2026-12-02 | 10 | 592 | 0.22 | 0.38 | 1 | 0 | 2 | 0 |
| 2026-12-03 | 10 | 612 | 0.26 | 0.52 | 0 | 0 | 1 | 0 |
| 2026-12-04 | 10 | 587 | 0.26 | 0.48 | 0 | 0 | 3 | 1 |
| 2026-12-07 | 10 | 554 | 0.26 | 0.48 | 0 | 0 | 2 | 1 |
| 2026-12-08 | 9 | 524 | 0.23 | 0.42 | 0 | 0 | 1 | 0 |
| 2026-12-09 | 9 | 506 | 0.20 | 0.38 | 0 | 0 | 1 | 0 |
