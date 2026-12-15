# C2 pre-registration: residual noise study

**What this is:** a DATA-QUALITY measurement of how much SVI residuals on NSE bhavcopy
closing prices revert from one day to the next. It is not a trading claim. Bhavcopy has no
bid/ask, option closes are not synchronous with each other or with the underlying, and a
reverting residual says nothing about a profit after costs.

Written and committed **before any outcome (r_{t+h}) is computed**. Nothing below changes
after results are seen; anything else is a new analysis, labelled exploratory.

## Data
- Code at commit `346456e (rewritten 2026-12-15 to remove redistributed NSE files; old id 5f75594)` (B3: SVI vertex within ±1 span, D-40), shipped `volsurface.toml`.
- Per-date surfaces `data/store/surface/<date>/quotes.parquet` for the 88 cached trade dates
  2026-08-03 .. 2026-12-09, read only through `events.load_surface_asof` (as-of guard:
  available_at ≤ as_of; bhavcopy public at 18:00 IST on trade date). Calendar = the sorted
  built dates; t+h = the h-th later built date.

## Universe and residual
- Every fitted, filter-passing OTM quote on every date. These are the rows with `use_in_fit`
  (OTM, all liquidity and price filters passed) on fitted expiries, i.e. `events.residual_panel`.
  Contract = (expiry, strike, option_type).
- r_t = (IV_market − IV_fit) × 100, in vol pts, from date t's own surface.
- Rows with r_t = 0 exactly have no sign or fraction and are excluded (count reported).

## Outcome
- h ∈ {1, 3}: r_{t+h} for the same contract from date t+h's own surface.
- R_h = −sign(r_t) · (r_{t+h} − r_t); frac_h = R_h / |r_t|.
- Missing outcome = missing, never filled. Attrition per bin, bucket and horizon, split into
  t+h past the last built date vs contract not in t+h's universe.

## Fixed bins (decided now, from r_t and volume at t only; no sample quantiles)
- |r_t| bins (vol pts): [0, 0.25), [0.25, 0.5), [0.5, 1), [1, 2), [2, ∞).
- Liquidity buckets by contract volume on date t: 1–10, 11–100, 101–1000, > 1000.
  Volume 0 cannot occur in the universe (the zero-volume filter removes it); any such row
  would be excluded and counted.

## Hypotheses
- **H1** (residuals revert): in every |r| bin, mean frac_1 > 0. All volume buckets are pooled.
- **H2** (the noise hypothesis): within each |r| bin, mean frac_1 for the 1–10 bucket is
  higher than for the > 1000 bucket.

## Statistics
- Cluster bootstrap by date: 2000 draws, seed 20261212, dates resampled with replacement and
  all rows of a drawn date kept. 95% percentile CIs.
- Headline table: |r| bin × liquidity bucket × h, with n, mean R_h [CI] and mean frac_h [CI].
  Also n contracts and n dates.
- H1, per bin: "supported" only if the 95% CI of mean frac_1 lies entirely above 0.
- H2, per bin: the difference in mean frac_1, (1–10) minus (> 1000), with a CI from the same
  date bootstrap. Each draw recomputes both means on the resampled dates; draws missing either
  bucket are dropped and counted. "Supported" only if the CI lies entirely above 0.
- No extra bins, horizons or subsets in the headline. Anything else is labelled exploratory.

## Known limitation (stated now)
The same contract shows up on many consecutive dates, so observations overlap in time. The
date-cluster bootstrap handles cross-sectional dependence within a date, but not serial
dependence across dates.
