# Phase B: speed and equivalence (B0-B4)

## Runtime per date

Single process, one date at a time, nothing else running, same machine (8 cores), warm file cache (`scripts/time_dates.py`; old code timed from a worktree of the Phase A commit). Cold-cache reads on this external drive add up to ~9 s to a date's first parquet read (seen in the single-worker post_B baseline run, runtime_s in baselines/post_B).
post_B: median 6.66 s, max 10.98 s over 30 dates (target < 10 s). post_A (old fitter, measured the same way on the dates in `data/perf_A_solo.json`): median 24.1 s.

| date | post_A_s | post_B_s |
| --- | --- | --- |
| 2026-10-27 | 42.480 | 5.930 |
| 2026-10-28 | 24.190 | 8.490 |
| 2026-10-29 | 29.260 | 10.980 |
| 2026-10-30 | 23.770 | 7.430 |
| 2026-11-02 | 28.460 | 7.460 |
| 2026-11-03 | 15.410 | 6.650 |
| 2026-11-04 | 14.440 | 6.640 |
| 2026-11-05 | 10.150 | 6.970 |
| 2026-11-06 | 13.820 | 6.850 |
| 2026-11-09 | 20.620 | 6.250 |
| 2026-11-11 | 21.270 | 7.340 |
| 2026-11-12 | 21.490 | 7.270 |
| 2026-11-13 | 22.290 | 6.520 |
| 2026-11-16 | 22.540 | 6.280 |
| 2026-11-17 | 22.330 | 6.930 |
| 2026-11-18 | 17.790 | 6.730 |
| 2026-11-19 | 28.890 | 6.790 |
| 2026-11-20 | 22.930 | 6.680 |
| 2026-11-23 | 20.160 | 6.420 |
| 2026-11-25 | 28.300 | 7.040 |
| 2026-11-26 | 31.680 | 6.230 |
| 2026-11-27 | 34.110 | 6.630 |
| 2026-11-30 | 27.670 | 6.820 |
| 2026-12-01 | 29.290 | 6.260 |
| 2026-12-02 | 27.540 | 6.220 |
| 2026-12-03 | 31.540 | 6.120 |
| 2026-12-04 | 36.510 | 6.020 |
| 2026-12-07 | 34.110 | 6.370 |
| 2026-12-08 | 28.810 | 5.990 |
| 2026-12-09 | 24.030 | 6.670 |


Under 6 parallel workers (baselines runs) post_A took a median 49.2 s per date. Timings vary run to run on this machine: 2026-10-29 took 6.8 s timed alone and 11.0 s in the pass above (BLOCKERS B-03).
run-all, 30 dates, 6 workers (build + save + HTML report): wall 182.2 s, i.e. 6.07 s per date amortised.


## Where the time went (B0, `data/profile_B0.txt`)

Before: on 2026-10-30, the SVI trust-region fits took 80% of the build (136 least_squares runs, 54,646 residual evaluations); reading all 30 parquet files for one date took 9%; scalar Brent IV ~3%. Changes: B1 quasi-explicit SVI (exact inner solve, grid + batched zoom refine); load only the date's parquet file (as-of filter unchanged); B2 vectorised IV (bisection, same statuses); B3 run-all parallel across dates.

## B4 equivalence vs post_A

- expiries compared: 533, fitted in both: 243
- max |dIV| on quoted strikes: max 0.0256 vol pts (limit 0.05), median 0.00000
- RMSE change: max +0.0004 vol pts (limit +0.02), median -0.00000
- objective lower with the new fitter: 16 expiries; higher: 11
- flag sets identical: False (33 vs 36 flags)
- expiries failing a criterion: 0

### Flag differences

| in | flag |
| --- | --- |
| post_B only | 2026-10-27 lee_wing 2026-11-17 right |
| post_B only | 2026-12-07 lee_wing 2027-02-23 right |
| post_B only | 2026-12-08 lee_wing 2027-01-05 right |


### Why the flag sets differ

| flag | obj_A | obj_B | R_slope_A | R_slope_B | L_slope_A | L_slope_B | m_B | k_max | k_min | max_div_vp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-10-27 lee_wing 2026-11-17 right | 2.2078606e-04 | 2.2077506e-04 | 1.204 | 33.501 | 0.022 | 0.022 | 0.198 | 0.099 | -0.088 | 0.007 |
| 2026-12-07 lee_wing 2027-02-23 right | 1.8509810e-04 | 1.8503803e-04 | 1.063 | 47.760 | 0.024 | 0.024 | 0.261 | 0.087 | -0.109 | 0.001 |
| 2026-12-08 lee_wing 2027-01-05 right | 2.9924693e-04 | 2.9911845e-04 | 0.958 | 41.299 | 0.021 | 0.021 | 0.187 | 0.051 | -0.086 | 0.008 |


In every case the new fitter reaches a LOWER objective, with the SVI vertex m outside the quoted k-range, so the wing beyond the last quote is not pinned by any data: both fits agree on every quoted strike (max |dIV| above) but the asymptotic slope b(1 +- rho), which is what the Lee check tests, differs by an order of magnitude. post_A's missing flag came from the old trust-region fit stopping at a slightly worse point. The B4 criterion 'identical flag sets' therefore FAILS; it was not loosened (BLOCKERS B-02). These are the same wing-identifiability artefacts described in flag_diff_A.md section e.


### Expiries where the new fitter found a lower objective

| date | expiry | obj_A | obj_B | max_div_vp | drmse_vp |
| --- | --- | --- | --- | --- | --- |
| 2026-10-27 | 2026-11-17 | 0.000 | 0.000 | 0.007 | 0.000 |
| 2026-10-27 | 2026-11-23 | 0.000 | 0.000 | 0.004 | -0.000 |
| 2026-10-28 | 2026-11-17 | 0.000 | 0.000 | 0.003 | -0.000 |
| 2026-10-28 | 2026-11-23 | 0.000 | 0.000 | 0.004 | -0.000 |
| 2026-10-29 | 2026-11-17 | 0.000 | 0.000 | 0.003 | -0.000 |
| 2026-11-02 | 2027-01-25 | 0.000 | 0.000 | 0.004 | -0.000 |
| 2026-11-09 | 2026-11-17 | 0.000 | 0.000 | 0.001 | -0.000 |
| 2026-11-12 | 2026-11-17 | 0.001 | 0.001 | 0.001 | -0.000 |
| 2026-11-27 | 2027-02-23 | 0.000 | 0.000 | 0.000 | -0.000 |
| 2026-12-04 | 2026-12-22 | 0.001 | 0.001 | 0.002 | -0.000 |
| 2026-12-04 | 2027-02-23 | 0.000 | 0.000 | 0.000 | -0.000 |
| 2026-12-07 | 2026-12-22 | 0.001 | 0.001 | 0.026 | -0.000 |
| 2026-12-07 | 2027-01-05 | 0.000 | 0.000 | 0.001 | -0.000 |
| 2026-12-07 | 2027-02-23 | 0.000 | 0.000 | 0.001 | -0.000 |
| 2026-12-08 | 2027-01-05 | 0.000 | 0.000 | 0.008 | -0.000 |
| 2026-12-08 | 2027-02-23 | 0.000 | 0.000 | 0.000 | -0.000 |
