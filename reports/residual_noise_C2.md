# C2: residual noise study (data quality, not a trading claim)

This measures how much SVI residuals on NSE bhavcopy **closing prices** revert from one day to the next. It is a data-quality measurement, not a trading claim: bhavcopy has no bid/ask, and option closes are not synchronous with each other or with the underlying. A reverting residual is not a profit after costs.

Pre-registered in `reports/C2_prereg.md` (commit 8713f6c (rewritten 2026-12-15 to remove redistributed NSE files; old id 2d29b06)) before any outcome was computed; rules applied as written. Surfaces: B3 code (commit 346456e (rewritten 2026-12-15 to remove redistributed NSE files; old id 5f75594)), 88 dates 2026-08-03 .. 2026-12-09. Universe: 40679 quote-days (3293 contracts); with an h=1 outcome 35330 on 87 dates. Excluded: {'r_t == 0': 0, 'volume < 1': 0}. Cluster bootstrap by date, 2000 draws, seed 20261212.

**What it means for EOD option closes.** Pooled over liquidity, the share of a residual gone by the next close is 29% [24%, 35%] (n=5019) for 0.25–0.5 vol pt residuals, 34% [28%, 40%] (n=987) for 0.5–1 vol pt and 22% [11%, 34%] (n=84) for 1–2 vol pt. So about a quarter to a third of a typical residual on an end-of-day close is noise that is gone by the next day. For a 1–2 vol pt residual split by liquidity: 1–10 contracts 74% [74%, 74%] (n=1), > 1000 contracts 4% [-7%, 13%] (n=35). The 1–10 figure is a single observation, so its bootstrap CI is degenerate and carries no information. H2's 'supported' in that bin rests on that one point too: it passes the pre-registered rule, but it is not evidence. The usable liquidity contrast is in the 0.5–1 vol pt bin: 1–10 contracts 67% [43%, 92%] (n=17) vs > 1000 contracts 29% [23%, 36%] (n=632). Thin strikes look noisier, but thin-strike observations are rare in this filtered universe. Without bid/ask, none of this says a deviation was tradable.

## H1: mean frac_1 > 0 in every |r| bin (all volume buckets pooled)

| r_bin | n | mean_frac | mean_frac_lo | mean_frac_hi | H1 |
| --- | --- | --- | --- | --- | --- |
| [0,0.25) | 29236 | 0.381 | -0.323 | 1.180 | not supported |
| [0.25,0.5) | 5019 | 0.294 | 0.241 | 0.352 | supported |
| [0.5,1) | 987 | 0.337 | 0.284 | 0.399 | supported |
| [1,2) | 84 | 0.222 | 0.111 | 0.339 | supported |
| [2,inf) | 4 | 0.425 | -0.016 | 0.698 | not supported |


**H1 overall: not supported in every bin.**

## H2: frac_1 higher for 1–10 contracts than for > 1000, within each |r| bin

| r_bin | n_low | n_high | diff_frac_low_minus_high | lo | hi | dropped_draws | H2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [0,0.25) | 93 | 16797 | -0.319 | -2.321 | 1.091 | 0 | not supported |
| [0.25,0.5) | 25 | 3354 | 0.143 | -0.489 | 0.670 | 0 | not supported |
| [0.5,1) | 17 | 632 | 0.375 | 0.142 | 0.642 | 0 | supported |
| [1,2) | 1 | 35 | 0.702 | 0.613 | 0.814 | 748 | supported |
| [2,inf) | 0 | 2 |  |  |  | 2000 | not supported |


**H2: supported in 2 of 5 bins.**

## Headline: |r| bin × liquidity × h ('all' = pooled)

R_h = −sign(r_t)·(r_{t+h} − r_t) in vol pts; frac_h = R_h/|r_t|. Attrition: 'beyond' = t+h past the last date, 'absent' = contract not in t+h's universe.

| h | r_bin | liq | n_obs | n | n_contracts | n_dates | attrition beyond/absent | mean R_h vp [95%] | mean frac_h [95%] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | [0,0.25) | 1-10 | 177 | 93 | 74 | 56 | 6/78 | 0.051 [-0.007, 0.105] | -0.307 [-2.437, 1.125] |
| 1 | [0,0.25) | 11-100 | 3156 | 2362 | 949 | 87 | 49/745 | 0.049 [0.042, 0.057] | -1.528 [-4.025, 0.371] |
| 1 | [0,0.25) | 101-1000 | 10950 | 9984 | 1977 | 87 | 100/866 | 0.035 [0.030, 0.040] | 1.461 [-0.398, 3.620] |
| 1 | [0,0.25) | >1000 | 19181 | 16797 | 2290 | 87 | 178/2206 | 0.024 [0.017, 0.030] | 0.012 [-0.529, 0.456] |
| 1 | [0,0.25) | all | 33464 | 29236 | 2902 | 87 | 333/3895 | 0.030 [0.025, 0.035] | 0.381 [-0.323, 1.180] |
| 1 | [0.25,0.5) | 1-10 | 50 | 25 | 25 | 20 | 0/25 | 0.139 [-0.037, 0.295] | 0.402 [-0.217, 0.927] |
| 1 | [0.25,0.5) | 11-100 | 499 | 364 | 267 | 84 | 5/130 | 0.160 [0.134, 0.186] | 0.464 [0.387, 0.538] |
| 1 | [0.25,0.5) | 101-1000 | 1402 | 1276 | 651 | 87 | 19/107 | 0.115 [0.092, 0.138] | 0.337 [0.271, 0.407] |
| 1 | [0.25,0.5) | >1000 | 3896 | 3354 | 1328 | 87 | 73/469 | 0.089 [0.068, 0.111] | 0.259 [0.197, 0.323] |
| 1 | [0.25,0.5) | all | 5847 | 5019 | 1796 | 87 | 97/731 | 0.101 [0.083, 0.120] | 0.294 [0.241, 0.352] |
| 1 | [0.5,1) | 1-10 | 27 | 17 | 16 | 15 | 0/10 | 0.468 [0.296, 0.640] | 0.668 [0.430, 0.916] |
| 1 | [0.5,1) | 11-100 | 152 | 108 | 93 | 54 | 2/42 | 0.313 [0.249, 0.380] | 0.489 [0.390, 0.590] |
| 1 | [0.5,1) | 101-1000 | 289 | 230 | 162 | 66 | 5/54 | 0.227 [0.167, 0.291] | 0.363 [0.267, 0.468] |
| 1 | [0.5,1) | >1000 | 767 | 632 | 358 | 77 | 18/117 | 0.180 [0.139, 0.223] | 0.293 [0.229, 0.363] |
| 1 | [0.5,1) | all | 1235 | 987 | 549 | 83 | 25/223 | 0.211 [0.176, 0.251] | 0.337 [0.284, 0.399] |
| 1 | [1,2) | 1-10 | 2 | 1 | 1 | 1 | 0/1 | 0.789 [0.789, 0.789] | 0.740 [0.740, 0.740] |
| 1 | [1,2) | 11-100 | 31 | 18 | 15 | 17 | 0/13 | 0.709 [0.448, 0.960] | 0.555 [0.349, 0.743] |
| 1 | [1,2) | 101-1000 | 42 | 30 | 22 | 16 | 1/11 | 0.297 [0.039, 0.550] | 0.220 [0.041, 0.393] |
| 1 | [1,2) | >1000 | 52 | 35 | 15 | 23 | 2/15 | 0.075 [-0.066, 0.204] | 0.038 [-0.073, 0.132] |
| 1 | [1,2) | all | 127 | 84 | 50 | 30 | 3/40 | 0.299 [0.151, 0.454] | 0.222 [0.111, 0.339] |
| 1 | [2,inf) | 1-10 | 0 | 0 | 0 | 0 | 0/0 | n/a | n/a |
| 1 | [2,inf) | 11-100 | 1 | 1 | 1 | 1 | 0/0 | 1.564 [1.564, 1.564] | 0.698 [0.698, 0.698] |
| 1 | [2,inf) | 101-1000 | 2 | 1 | 1 | 1 | 0/1 | 1.351 [1.351, 1.351] | 0.487 [0.487, 0.487] |
| 1 | [2,inf) | >1000 | 3 | 2 | 1 | 2 | 0/1 | 0.595 [-0.037, 1.226] | 0.257 [-0.016, 0.530] |
| 1 | [2,inf) | all | 6 | 4 | 3 | 3 | 0/2 | 1.026 [-0.037, 1.564] | 0.425 [-0.016, 0.698] |
| 3 | [0,0.25) | 1-10 | 177 | 89 | 72 | 55 | 17/71 | 0.096 [0.062, 0.131] | 1.374 [0.541, 2.245] |
| 3 | [0,0.25) | 11-100 | 3156 | 2227 | 897 | 85 | 159/770 | 0.053 [0.044, 0.061] | -1.737 [-5.824, 0.605] |
| 3 | [0,0.25) | 101-1000 | 10950 | 9233 | 1822 | 85 | 298/1419 | 0.038 [0.031, 0.045] | 0.617 [-0.811, 2.192] |
| 3 | [0,0.25) | >1000 | 19181 | 13855 | 2010 | 85 | 497/4829 | 0.037 [0.028, 0.046] | -0.159 [-0.897, 0.512] |
| 3 | [0,0.25) | all | 33464 | 25404 | 2648 | 85 | 971/7089 | 0.039 [0.032, 0.046] | -0.010 [-0.767, 0.706] |
| 3 | [0.25,0.5) | 1-10 | 50 | 22 | 22 | 19 | 3/25 | 0.137 [-0.009, 0.252] | 0.386 [-0.124, 0.800] |
| 3 | [0.25,0.5) | 11-100 | 499 | 355 | 261 | 82 | 17/127 | 0.216 [0.185, 0.247] | 0.616 [0.531, 0.701] |
| 3 | [0.25,0.5) | 101-1000 | 1402 | 1102 | 569 | 84 | 89/211 | 0.168 [0.144, 0.191] | 0.493 [0.422, 0.563] |
| 3 | [0.25,0.5) | >1000 | 3896 | 2456 | 1016 | 85 | 232/1208 | 0.165 [0.139, 0.191] | 0.482 [0.404, 0.560] |
| 3 | [0.25,0.5) | all | 5847 | 3935 | 1474 | 85 | 341/1571 | 0.170 [0.148, 0.192] | 0.496 [0.429, 0.564] |
| 3 | [0.5,1) | 1-10 | 27 | 12 | 12 | 11 | 3/12 | 0.619 [0.452, 0.780] | 0.914 [0.671, 1.142] |
| 3 | [0.5,1) | 11-100 | 152 | 90 | 75 | 46 | 7/55 | 0.439 [0.341, 0.536] | 0.693 [0.547, 0.835] |
| 3 | [0.5,1) | 101-1000 | 289 | 177 | 130 | 59 | 22/90 | 0.324 [0.244, 0.408] | 0.522 [0.390, 0.658] |
| 3 | [0.5,1) | >1000 | 767 | 426 | 237 | 72 | 83/258 | 0.399 [0.342, 0.445] | 0.656 [0.571, 0.725] |
| 3 | [0.5,1) | all | 1235 | 705 | 398 | 79 | 115/415 | 0.389 [0.346, 0.429] | 0.631 [0.567, 0.693] |
| 3 | [1,2) | 1-10 | 2 | 1 | 1 | 1 | 0/1 | 1.259 [1.259, 1.259] | 1.182 [1.182, 1.182] |
| 3 | [1,2) | 11-100 | 31 | 10 | 9 | 10 | 2/19 | 1.139 [0.921, 1.375] | 0.869 [0.704, 1.041] |
| 3 | [1,2) | 101-1000 | 42 | 20 | 15 | 11 | 4/18 | 0.459 [0.050, 0.717] | 0.334 [0.005, 0.531] |
| 3 | [1,2) | >1000 | 52 | 24 | 8 | 21 | 5/23 | 0.293 [-0.006, 0.643] | 0.143 [-0.063, 0.369] |
| 3 | [1,2) | all | 127 | 55 | 33 | 26 | 11/61 | 0.525 [0.287, 0.767] | 0.363 [0.183, 0.539] |
| 3 | [2,inf) | 1-10 | 0 | 0 | 0 | 0 | 0/0 | n/a | n/a |
| 3 | [2,inf) | 11-100 | 1 | 0 | 0 | 0 | 0/1 | n/a | n/a |
| 3 | [2,inf) | 101-1000 | 2 | 0 | 0 | 0 | 1/1 | n/a | n/a |
| 3 | [2,inf) | >1000 | 3 | 2 | 1 | 2 | 0/1 | 0.455 [0.357, 0.553] | 0.198 [0.157, 0.239] |
| 3 | [2,inf) | all | 6 | 2 | 1 | 2 | 1/3 | 0.455 [0.357, 0.553] | 0.198 [0.157, 0.239] |


## Known limitation

The same contract appears on consecutive dates. The date bootstrap covers cross-sectional dependence, not serial dependence, so the CIs are somewhat too narrow. In the smallest |r| bin frac_h divides by a tiny |r_t|, so its mean is noisy by construction.

## Sources

Per-date surfaces `data/store/surface/<date>/quotes.parquet`, each built from one bhavcopy (sha256 below and in `data/raw/manifest.json`).

| trade_date | source_file | source_sha256 |
| --- | --- | --- |
| 2026-08-03 | BhavCopy_NSE_FO_0_0_0_20260803_F_0000.csv.zip | 4caeaccc0e69507d6746fe263e54bb801dcea6914fa8f65b478e11cb43d7b734 |
| 2026-08-04 | BhavCopy_NSE_FO_0_0_0_20260804_F_0000.csv.zip | 66680e99150aa568e18927d78164dc9caefdb4cbfb92efb081c98188c1c978a9 |
| 2026-08-05 | BhavCopy_NSE_FO_0_0_0_20260805_F_0000.csv.zip | 4b6554d42fb40f33187272cc6f42ccbf86e320c77ccc69cb599ee28eb81ffa25 |
| 2026-08-06 | BhavCopy_NSE_FO_0_0_0_20260806_F_0000.csv.zip | 2525a6549c47e64e305baa6cc42c14685321ffb05f50728dddf55dcacec1daf2 |
| 2026-08-07 | BhavCopy_NSE_FO_0_0_0_20260807_F_0000.csv.zip | a5ca8f06fd69554ea123134fc823a8a868ccca454d286727c22290dc37daac82 |
| 2026-08-10 | BhavCopy_NSE_FO_0_0_0_20260810_F_0000.csv.zip | 8a97db352122ce75dc7cf4b1d2ffccfb7e15bab3d5e827c04519e9fa11349e05 |
| 2026-08-11 | BhavCopy_NSE_FO_0_0_0_20260811_F_0000.csv.zip | 0c4cff21f0e20e9a1aa0e27894597ff40e287ed3000567880abbc0f6775bc5c1 |
| 2026-08-12 | BhavCopy_NSE_FO_0_0_0_20260812_F_0000.csv.zip | a93fa82a1b43c48cc646eeaa369aee438ab3cb2ca437d7ebb6f2fbd9603ccf91 |
| 2026-08-13 | BhavCopy_NSE_FO_0_0_0_20260813_F_0000.csv.zip | 00d088350e833543939d7adab1fe9e2632bd9a9c6189d52ee972737395ad0a7b |
| 2026-08-14 | BhavCopy_NSE_FO_0_0_0_20260814_F_0000.csv.zip | 614807e1050487ad00d1ca825ab04ed0a444c4ba9451e8db095b6254377ea49f |
| 2026-08-17 | BhavCopy_NSE_FO_0_0_0_20260817_F_0000.csv.zip | a8ab5f733287bc097c318b8dda9ab00e86500ce5e775fda266e2a5683c3bcaec |
| 2026-08-18 | BhavCopy_NSE_FO_0_0_0_20260818_F_0000.csv.zip | ca8b662150517d3c343322e21bc1bf4c4496d65ef160a2331a498562e0bf59ae |
| 2026-08-19 | BhavCopy_NSE_FO_0_0_0_20260819_F_0000.csv.zip | d2607f215cc2e3e1e92b97aca97ec59be352ff920ceea1104117077f48464d4d |
| 2026-08-20 | BhavCopy_NSE_FO_0_0_0_20260820_F_0000.csv.zip | 9c5f793941678f5cf93ad0516c887efad617c466b73c06786f5b0b259b811db6 |
| 2026-08-21 | BhavCopy_NSE_FO_0_0_0_20260821_F_0000.csv.zip | 577c04c20bc7e4550f4a2ebfc849cada332611e94dbb1cdb11e5cff9e1e252f6 |
| 2026-08-24 | BhavCopy_NSE_FO_0_0_0_20260824_F_0000.csv.zip | 922d768844e8cce6a8e820606022b512e4f99f6a40a9df974c658290f31949ff |
| 2026-08-25 | BhavCopy_NSE_FO_0_0_0_20260825_F_0000.csv.zip | 398f2636d757c8fbdc9182ef2eb2be290afd6e9950cdbad6841e618846463837 |
| 2026-08-26 | BhavCopy_NSE_FO_0_0_0_20260826_F_0000.csv.zip | 254e419b0101eb26f8916314286f57b285d866b5228f9c5f3be2bd0eb90c894d |
| 2026-08-27 | BhavCopy_NSE_FO_0_0_0_20260827_F_0000.csv.zip | db31cbb3247a5a9ace5081088f7ea34d96373b7a99e5f8ddbf24d6d3282df2b7 |
| 2026-08-28 | BhavCopy_NSE_FO_0_0_0_20260828_F_0000.csv.zip | 33a1708ceba84a807e2b6e7bcf6b94e385ab0f65658eb99578eda92e735a88b5 |
| 2026-08-31 | BhavCopy_NSE_FO_0_0_0_20260831_F_0000.csv.zip | 1e435806057655142a50ce380d74dca174e26be98bfec625f8ded211e62c78b1 |
| 2026-09-01 | BhavCopy_NSE_FO_0_0_0_20260901_F_0000.csv.zip | 328cfdef6953b86b56c40b28f4b9677e8e4701f5027d00daa6b1d1708b64fa63 |
| 2026-09-02 | BhavCopy_NSE_FO_0_0_0_20260902_F_0000.csv.zip | cd5ce2d2aec05a9c97aafa726a72fd91a7bc16412fc7277c1ac183b92b3cc73c |
| 2026-09-03 | BhavCopy_NSE_FO_0_0_0_20260903_F_0000.csv.zip | 6157cbff5800f56c4c8ae0c1d1a88ca260ab1ab5c768288701f007dc50eae8b0 |
| 2026-09-04 | BhavCopy_NSE_FO_0_0_0_20260904_F_0000.csv.zip | 9e92b9e9f91b5951213b854e123edbdbb461a111adcf442d7fee1b341f2f3312 |
| 2026-09-07 | BhavCopy_NSE_FO_0_0_0_20260907_F_0000.csv.zip | d798b16fe2a330622d4b987cae07d99ab26a1937fc224a1de4bd56e919756c0c |
| 2026-09-08 | BhavCopy_NSE_FO_0_0_0_20260908_F_0000.csv.zip | d38a5676585ad9ef44ffd21cdd599404bdb0768b7d3c5ed967fe1f3256ef0feb |
| 2026-09-09 | BhavCopy_NSE_FO_0_0_0_20260909_F_0000.csv.zip | 50826bed50da889b90b208c9b6368d3768c0eabb416178b176f064d3f93de3f5 |
| 2026-09-10 | BhavCopy_NSE_FO_0_0_0_20260910_F_0000.csv.zip | ef39a7fefc5e6de6ad76334bdd96020c7c96d507cd0be0ec479c5590d7d057b1 |
| 2026-09-11 | BhavCopy_NSE_FO_0_0_0_20260911_F_0000.csv.zip | 532f111f183057b70433da2f7497a73a85da7a93c0a6230dbd898e9fef3463a2 |
| 2026-09-15 | BhavCopy_NSE_FO_0_0_0_20260915_F_0000.csv.zip | a45f7cad1a76fc2b289c079aa41d181788a9e23efe3b000b95ecc25e11b37231 |
| 2026-09-16 | BhavCopy_NSE_FO_0_0_0_20260916_F_0000.csv.zip | a787e7c68763f27a24749f60c805ece2f465886386a9b897a8a96b326d27c5b6 |
| 2026-09-17 | BhavCopy_NSE_FO_0_0_0_20260917_F_0000.csv.zip | 0edeaede69cdeff445c3f24c4db1cdd80d6b18002ba5d1efda32337f1c2cdd6e |
| 2026-09-18 | BhavCopy_NSE_FO_0_0_0_20260918_F_0000.csv.zip | ad7456e47a74b5ff3e127b09e844d94c9892fdee369307ea09c73a450d82d281 |
| 2026-09-21 | BhavCopy_NSE_FO_0_0_0_20260921_F_0000.csv.zip | 10cea28ce2ba1ffabfcdf5bfb87d32ce4bf255a0ddae6c827bc29fe5431953b4 |
| 2026-09-22 | BhavCopy_NSE_FO_0_0_0_20260922_F_0000.csv.zip | c9aee852b62f1ba207f14169140ada0b1673c83aef31abaeab661cd2872f57c7 |
| 2026-09-23 | BhavCopy_NSE_FO_0_0_0_20260923_F_0000.csv.zip | 99a555412d6ed86af678e74766fced4c81c10ffdb6b02be975febc12266b237f |
| 2026-09-24 | BhavCopy_NSE_FO_0_0_0_20260924_F_0000.csv.zip | 1ac55ad35507e8fad157b28af97db50e51f5721a44e8f89ae5b32f5f43640455 |
| 2026-09-25 | BhavCopy_NSE_FO_0_0_0_20260925_F_0000.csv.zip | d7fda7c5881bf6b1aff715af0c90ae5bdc8fccbb7d537c83e3b1e44470dfa4af |
| 2026-09-28 | BhavCopy_NSE_FO_0_0_0_20260928_F_0000.csv.zip | 8a6a3f6fb29e13ca17d771d4bdec6dd428ed78694c00b171a9e8056bdfdae28f |
| 2026-09-29 | BhavCopy_NSE_FO_0_0_0_20260929_F_0000.csv.zip | 2b8daec6f762dbee26dff11c3bd676bb9f5de4ce28a91615213dc4b90acd97d4 |
| 2026-09-30 | BhavCopy_NSE_FO_0_0_0_20260930_F_0000.csv.zip | 874f28a682ab426c6bed57ecb9ddaa3c81500e909a6ae675a699d52010d788bc |
| 2026-10-01 | BhavCopy_NSE_FO_0_0_0_20261001_F_0000.csv.zip | d44a052b79a3961910f74783960ebbd5043696dbed39e7fb86ec84929fd60338 |
| 2026-10-05 | BhavCopy_NSE_FO_0_0_0_20261005_F_0000.csv.zip | 60b5a846b4421c6985d9d7dcade93066fc4fb43dcf1be67ac8b174556b9f568a |
| 2026-10-06 | BhavCopy_NSE_FO_0_0_0_20261006_F_0000.csv.zip | f0dcc4b7506c723a3a7496c9fbb288f8b4a66b6a68a3c02364bbcd462eb33950 |
| 2026-10-07 | BhavCopy_NSE_FO_0_0_0_20261007_F_0000.csv.zip | 676932c7a62c953cd1a82c277a4bb040ace5cd593c661dac4b9030a49c1801df |
| 2026-10-08 | BhavCopy_NSE_FO_0_0_0_20261008_F_0000.csv.zip | 7223a223f12a5789a33e3018eeeb9f8dc7b5122129902eed23b329241b6bad7d |
| 2026-10-09 | BhavCopy_NSE_FO_0_0_0_20261009_F_0000.csv.zip | 3db31a70f80a3d3c3ee2f58c1ce0ec16d9f826b3b02f8553ab86f1288e422276 |
| 2026-10-12 | BhavCopy_NSE_FO_0_0_0_20261012_F_0000.csv.zip | 6998598b58dc9b856321958644a5ea1f34543146d7a785354df59807369cbae6 |
| 2026-10-13 | BhavCopy_NSE_FO_0_0_0_20261013_F_0000.csv.zip | d60574a1e4e3d6a805f6988cfb7853d89bdce0f4f33d192efaaa17b0d199d389 |
| 2026-10-14 | BhavCopy_NSE_FO_0_0_0_20261014_F_0000.csv.zip | 3e923241fa238ae1f2d2a86cc70ff63967d1fe9e0c96423716d1991bba372835 |
| 2026-10-15 | BhavCopy_NSE_FO_0_0_0_20261015_F_0000.csv.zip | b00554f8d333238330acd8c076dcd5c2a12094ae772565b1c3fd3e57306f3e50 |
| 2026-10-16 | BhavCopy_NSE_FO_0_0_0_20261016_F_0000.csv.zip | 28648e52e5bd5fc108aacaafa461a0acd60577d2657e9bf806ed60cfecd18b99 |
| 2026-10-19 | BhavCopy_NSE_FO_0_0_0_20261019_F_0000.csv.zip | 249a1fba339a121cb3b89c0a2dbb7c78cd266b9c48ff214038e479670c1c8b35 |
| 2026-10-21 | BhavCopy_NSE_FO_0_0_0_20261021_F_0000.csv.zip | ae3a26bc469647714c4a4fa4f953be0b288529e34a9ea1d21dfbb327fca19559 |
| 2026-10-22 | BhavCopy_NSE_FO_0_0_0_20261022_F_0000.csv.zip | bb7a9b9293a1a88d6baf41ab9372bef41b6896a19ec1138c85ab2caac9369d42 |
| 2026-10-23 | BhavCopy_NSE_FO_0_0_0_20261023_F_0000.csv.zip | 8da38fba97905d052867f80e63d9d4851cfc6c9b38c82dc01c84afe107472868 |
| 2026-10-26 | BhavCopy_NSE_FO_0_0_0_20261026_F_0000.csv.zip | 16a528b1e7f7ba1cfaf4d1e60846ca30f143f8d4f9d47a857d1573a2c5829ec1 |
| 2026-10-27 | BhavCopy_NSE_FO_0_0_0_20261027_F_0000.csv.zip | c086dbd47763ef7399dcb1b8dedb5c2396a04f36949fded8f42e641f0919d316 |
| 2026-10-28 | BhavCopy_NSE_FO_0_0_0_20261028_F_0000.csv.zip | e305565a840a9b4d2e721df6a393140d0088d8b4b438d2d71fbea028dc405439 |
| 2026-10-29 | BhavCopy_NSE_FO_0_0_0_20261029_F_0000.csv.zip | cb2dc239fad84efa1977c4925b3f0c4882fc8e94426dc94e9bb73cc608de7054 |
| 2026-10-30 | BhavCopy_NSE_FO_0_0_0_20261030_F_0000.csv.zip | 99da5162c5e18aa4f79183a0c546780d07d5c1dedfbbcb5f1a0fbf55af28158b |
| 2026-11-02 | BhavCopy_NSE_FO_0_0_0_20261102_F_0000.csv.zip | 0d8f21ca5c748f4c83e4a6a86e1248e82c2d7ff9b99dc94bd8fc4c0949eb793c |
| 2026-11-03 | BhavCopy_NSE_FO_0_0_0_20261103_F_0000.csv.zip | 5863a084668731f524dd2a07a197045bab78b4707811ba0e435be5b511166d44 |
| 2026-11-04 | BhavCopy_NSE_FO_0_0_0_20261104_F_0000.csv.zip | d6b839d45cc135d59caa76082f170355c28390f36c0221c5768c3d005f28fafa |
| 2026-11-05 | BhavCopy_NSE_FO_0_0_0_20261105_F_0000.csv.zip | 1ac402c56f92baaa7ffa8ecbc8e499b80f87c172b5f2e0c9e87975a92f692809 |
| 2026-11-06 | BhavCopy_NSE_FO_0_0_0_20261106_F_0000.csv.zip | 9021b35dccd79f13d642bee45dc0fc8660122fadcb673158c6969c43c1fbf8d5 |
| 2026-11-09 | BhavCopy_NSE_FO_0_0_0_20261109_F_0000.csv.zip | 0096fb96801cbef9ff2183eb72c65d8544b5ee5de96aa724190ea4d45986f03c |
| 2026-11-11 | BhavCopy_NSE_FO_0_0_0_20261111_F_0000.csv.zip | e7ab0ec53ac7b3bb7bcf36b575ca06ca290b8a0c699deab9231c22b34bd296c2 |
| 2026-11-12 | BhavCopy_NSE_FO_0_0_0_20261112_F_0000.csv.zip | 79285823ee47f0e6406e0a69c544071178d2337e6538ae32b0f9b1b94530f9b3 |
| 2026-11-13 | BhavCopy_NSE_FO_0_0_0_20261113_F_0000.csv.zip | 7455447c19eb138dd6799d701aab4fed7d94f0bf0dbac3a3f14ebe257bdeab2c |
| 2026-11-16 | BhavCopy_NSE_FO_0_0_0_20261116_F_0000.csv.zip | 8d05f146bb8d2d03fb47c5bcba0c8e9ede5cd1e3485fef33843f445a8e6f1d0e |
| 2026-11-17 | BhavCopy_NSE_FO_0_0_0_20261117_F_0000.csv.zip | 056b8567e71017a5e9b586e20ea0c7c98c4b63ae1a59f82cb6d3cca466dad7da |
| 2026-11-18 | BhavCopy_NSE_FO_0_0_0_20261118_F_0000.csv.zip | ec1a2fdad59b8e9804ee6da81bf7f1879a44c01446e5d10862491668ce34e771 |
| 2026-11-19 | BhavCopy_NSE_FO_0_0_0_20261119_F_0000.csv.zip | 4bc9834a61dbc0ad73559df1d12aa59cd6193e0ae491eff7e67ab625510e0ce7 |
| 2026-11-20 | BhavCopy_NSE_FO_0_0_0_20261120_F_0000.csv.zip | becc894692f4877071bcd9fa9dc1c91b09ea6274e830f8b299e8e4f43dfc4c6b |
| 2026-11-23 | BhavCopy_NSE_FO_0_0_0_20261123_F_0000.csv.zip | 103861e74b2103f8226f4f408dd0a25af45bf24412c12b6d7c8ac43605b4d487 |
| 2026-11-25 | BhavCopy_NSE_FO_0_0_0_20261125_F_0000.csv.zip | a7b925423e14081586c3ea70f65fcd2fb88c5a6e71c6c179954b7a2e4c524924 |
| 2026-11-26 | BhavCopy_NSE_FO_0_0_0_20261126_F_0000.csv.zip | 87f43cdbc879a0939bfbbf329fc45e13ae2e836396fca5dfd8d1c9650d9f5988 |
| 2026-11-27 | BhavCopy_NSE_FO_0_0_0_20261127_F_0000.csv.zip | eecb17f5ff8de20b606e7691133759ca10e4c320fb7e67afa417416e062012b2 |
| 2026-11-30 | BhavCopy_NSE_FO_0_0_0_20261130_F_0000.csv.zip | 278b9e719912e3f415469f8b70c88b88f710d3d57fbfddc2a8ad51cb9483917a |
| 2026-12-01 | BhavCopy_NSE_FO_0_0_0_20261201_F_0000.csv.zip | 30570556627c9cde398125e3fe1a30844040ca8c15a7ea5cadf879238d890d59 |
| 2026-12-02 | BhavCopy_NSE_FO_0_0_0_20261202_F_0000.csv.zip | 2db315c6a0e5d5f3a4edcae4d8372d4d457bb083a46c9166f17388f0fbc97848 |
| 2026-12-03 | BhavCopy_NSE_FO_0_0_0_20261203_F_0000.csv.zip | 2f819fb01ffe2c708608aae34625b63e73339a44f6fb3dc63ac0fb3df8a34a8e |
| 2026-12-04 | BhavCopy_NSE_FO_0_0_0_20261204_F_0000.csv.zip | e2032e4bf577e65cc92a8948ba4c8ebd9a7433d5fc587b5b70f79b088f7f6880 |
| 2026-12-07 | BhavCopy_NSE_FO_0_0_0_20261207_F_0000.csv.zip | 9c674de47571fc42b412d0f41bb435a1fb7063c2f9e2f7d5d04deeb20ec6ae9c |
| 2026-12-08 | BhavCopy_NSE_FO_0_0_0_20261208_F_0000.csv.zip | f1c37201b3c73c3dae8b7e934ddfc8bc9b5894b5fe814064c700e980da20954b |
| 2026-12-09 | BhavCopy_NSE_FO_0_0_0_20261209_F_0000.csv.zip | 3203f6bb4abe64073d1ce01f2575bb5f46f21946adb0fb57517a82a503e169e0 |


## Rates addendum (2026-12-15, after G0). Original results above are unchanged

**Labelled robustness, not a new verdict.** G0 replaced the single stale seed rate (5.45%) with the dated RBI 182-day T-bill table (5.47% to 6.53%). The same pre-registered script was rerun unchanged on the 88 rebuilt surfaces (`baselines/post_G0/robustness/residual_noise_C2_G0rates.md`).

**Headline numbers:** unchanged in every conclusion. H1 is supported in the same 3 of 5 bins and not supported overall; H2 is supported in the same 2 of 5 bins (the 1 to 2 vol pt bin still rests on one thin-strike observation). Share of a residual gone by the next close: 29% [24%, 35%] (n=5040) for 0.25 to 0.5 vol pt residuals (original 29%, n=5019), 34% [29%, 40%] (n=984) for 0.5 to 1 (original 34%, n=987), 22% [11%, 34%] (n=84) for 1 to 2 (identical). Universe 40678 quote-days against 40679. The only visible change is in the unsupported [0, 0.25) bin, whose mean fraction is ill-defined because dividing by a tiny residual explodes (0.381 originally, 1.622 now, both with intervals spanning 0).
