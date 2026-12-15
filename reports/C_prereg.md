# Phase C pre-registration: do mispricing flags revert?

Written and committed **before any outcome (r_{t+h}) is computed**. Nothing below changes after
results are seen; any later change is a new, separately labelled analysis.

**Known before writing this:** only flag counts. `reports/phase_D.md` shows 5 mispricing flags
in total over the 88 dates, so the event count will be at most 5. No residual at any t+h has
been looked at for any contract.

## Data
- Pipeline at commit `992976d (rewritten 2026-12-15 to remove redistributed NSE files; old id 80adc10)` (shipped `volsurface.toml`: B2 vertex bound, A1-A4 on).
- Per-date surface outputs `data/store/surface/<date>/quotes.parquet` written by
  `volsurface run-all`, for the 88 built trade dates 2026-08-03 .. 2026-12-09 (gaps
  2026-09-14, 2026-10-02, 2026-10-20, see D-37).
- Every read goes through `events.load_surface_asof(store, as_of, trade_date)`, which drops
  rows with `available_at > as_of` (bhavcopy public time = 18:00 IST on trade date).
- Trading-day calendar = the sorted list of built trade dates. t+h is the h-th later date
  in that calendar.

## Universe, residual, flag
- Universe at date t: rows with `use_in_fit` and a fitted SVI IV (fitted expiries only).
  A contract is (expiry, strike, option_type).
- Residual r_t = (IV_market − IV_fit) × 100, in vol pts, from date t's own surface.
- Threshold_t = max(2 vol pts, 2 × robust σ of that expiry's residuals on date t). This is
  exactly `analytics.mispricing`: one shared function computes it for the pipeline and here.
- Flag at t: |r_t| > threshold_t.

## Events
- Event = first flag on a contract. A later flag on the same contract within 5 trading days
  of the event's start date (calendar index difference ≤ 5) belongs to the same event and is
  not a new one. Not chained: windows are counted from the event start.
- Report the raw flag count and the deduped event count.

## Outcomes
- r_{t+h} for the same contract from date t+h's own surface, h ∈ {1, 2, 3, 5}.
- Reversion R_h = −sign(r_t) · (r_{t+h} − r_t), in vol pts. Hit_h = R_h > 0.
  Fraction reverted = R_h / |r_t|.
- Missing outcome = missing, never filled. Attrition reported per horizon and per group, split
  into (i) t+h beyond the last built date and (ii) contract not in date t+h's universe
  (not traded, filtered, or expiry not fitted).
- The outcome step reads date t+h's surface only. From date t it uses only r_t.

## Controls (both, same date t, unflagged at t)
- **(a) Matched**: same expiry and option type. Moneyness bucket = floor(k / 0.025).
  Liquidity buckets = terciles of volume and of OI within date t's universe. Candidates are
  ranked lexicographically by
  |Δ moneyness bucket|, then |Δ volume tercile| + |Δ OI tercile|, then |Δk|, then strike.
  Take up to 3 per event.
- **(b) Near-miss**: every unflagged row on date t with 0.7 · threshold_t ≤ |r_t| < threshold_t.
  Each (contract, date) row is one observation.

## Statistics (per horizon, per group: events, matched, near-miss)
- n with an outcome; attrition split as above.
- Hit rate with Wilson 95% CI (z = 1.96).
- Mean and median R_h, and mean fraction reverted, each with a 95% percentile CI from a
  **cluster bootstrap over dates**: 2000 draws, seed 20261212, dates resampled with
  replacement, all rows of a drawn date kept.
- Differences event − matched and event − near-miss in mean R_h. CI from the same date
  bootstrap: each draw resamples the union of dates and recomputes both means. A draw with no
  rows in either group is dropped, and the number of dropped draws is reported.
- No extra horizons, thresholds or subsets in the headline.

## What counts as "works" (fixed)
Both conditions below must hold, otherwise the result is reported as **"not shown"**:
- **h = 1 and h = 3**: event − near-miss mean R_h > 0, and the 95% CI's lower bound is > 0.
- At each of those horizons, at least 10 deduped events have an outcome.

The minimum-n rule is added because the event count is known to be tiny. It can only make
the verdict more conservative.

## Exploratory (descriptive only, labelled exploratory, never in the verdict)
- Breakdowns by option type; by moneyness (|k| < 0.02, 0.02–0.05, > 0.05); by days to expiry
  (≤ 7, 8–30, > 30); and by calendar month of t.
- Concentration check: the number of events with t in 2026-11-30 .. 2026-12-07, and the
  headline rerun excluding those dates.
