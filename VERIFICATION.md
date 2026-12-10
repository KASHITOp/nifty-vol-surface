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
