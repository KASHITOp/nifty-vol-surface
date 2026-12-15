# Phase C: lookahead-free backtest of mispricing flags

Pre-registered in `reports/C_prereg.md` (commit 401cad0 (rewritten 2026-12-15 to remove redistributed NSE files; old id fc30549) 2026-12-12T23:51:10+05:30), committed before any outcome was computed. Rules applied exactly as written; nothing was changed after seeing results.

**Verdict: not shown.** Over 88 trade dates (2026-08-03 .. 2026-12-09) the shipped surface raised 6 mispricing flags, 5 distinct events after the 5-day dedupe. That is far too few to test anything: the pre-registered rule needs at least 10 events with an outcome at h=1 and h=3, so the result is 'not shown' whatever the point estimates say. The numbers below describe these few contracts and nothing more; they are not evidence for or against reversion of mispricing flags. 4 of the 5 events fall in the week 2026-11-30 .. 2026-12-07, and 4 of 5 have no h=3 outcome (the contract left the fitted universe or t+3 is past the last date). The near-miss comparison, which asks whether the flag threshold adds anything beyond plain regression to the mean, cannot be settled at this sample size. A real test needs far more history or a lower flag threshold, and a lower threshold would be a new, separately pre-registered analysis.

## Headline (all horizons, both controls)

Raw flags 6 (= rows of the pipeline's mispricing.csv files), deduped events 5, matched controls 15, near-miss controls 29. R_h in vol pts; attrition 'beyond' = t+h after the last built date, 'absent' = contract not in t+h's fitted universe. Cluster bootstrap by date, 2000 draws, seed 20261212.

| h | group | n_obs | n | attrition beyond/absent | hit rate [Wilson 95%] | mean R_h vp [boot 95%] | median R_h vp [boot 95%] | mean frac reverted [boot 95%] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | event | 5 | 3 | 0/2 | 0.67 [0.21, 0.94] | 0.959 [-0.040, 1.563] | 1.354 [-0.040, 1.563] | 0.389 [-0.017, 0.697] |
| 1 | matched | 15 | 15 | 0/0 | 0.60 [0.36, 0.80] | 0.185 [-0.152, 0.610] | 0.022 [-0.284, 0.855] | 0.052 [-0.409, 0.434] |
| 1 | near_miss | 29 | 21 | 1/7 | 0.86 [0.65, 0.95] | 0.533 [0.275, 0.826] | 0.563 [0.157, 1.054] | 0.340 [0.177, 0.520] |
| 2 | event | 5 | 1 | 0/4 | 1.00 [0.21, 1.00] | 1.194 [1.194, 1.194] | 1.194 [1.194, 1.194] | 0.521 [0.521, 0.521] |
| 2 | matched | 15 | 12 | 0/3 | 0.58 [0.32, 0.81] | 0.035 [-0.332, 0.344] | 0.120 [-0.491, 0.346] | -0.126 [-0.859, 0.328] |
| 2 | near_miss | 29 | 17 | 1/11 | 0.88 [0.66, 0.97] | 0.727 [0.422, 1.025] | 0.755 [0.582, 1.159] | 0.453 [0.253, 0.638] |
| 3 | event | 5 | 1 | 1/3 | 1.00 [0.21, 1.00] | 0.359 [0.359, 0.359] | 0.359 [0.359, 0.359] | 0.157 [0.157, 0.157] |
| 3 | matched | 15 | 7 | 3/5 | 0.86 [0.49, 0.97] | 0.480 [0.105, 1.073] | 0.646 [0.155, 1.073] | 1.003 [0.064, 5.369] |
| 3 | near_miss | 29 | 18 | 1/10 | 1.00 [0.82, 1.00] | 1.046 [0.795, 1.294] | 0.971 [0.731, 1.323] | 0.640 [0.497, 0.779] |
| 5 | event | 5 | 1 | 1/3 | 1.00 [0.21, 1.00] | 1.317 [1.317, 1.317] | 1.317 [1.317, 1.317] | 0.575 [0.575, 0.575] |
| 5 | matched | 15 | 6 | 3/6 | 0.83 [0.44, 0.97] | 0.342 [-0.079, 0.764] | 0.443 [0.125, 0.818] | 0.008 [-0.542, 0.558] |
| 5 | near_miss | 29 | 10 | 7/12 | 1.00 [0.72, 1.00] | 1.030 [0.738, 1.359] | 0.988 [0.658, 1.566] | 0.654 [0.475, 0.854] |


| h | event minus | diff mean R_h vp [boot 95%] | dropped draws |
| --- | --- | --- | --- |
| 1 | matched | 0.775 [0.034, 1.611] | 20 |
| 1 | near_miss | 0.426 [-0.502, 1.129] | 68 |
| 2 | matched | 1.159 [0.850, 1.405] | 616 |
| 2 | near_miss | 0.467 [0.151, 0.779] | 683 |
| 3 | matched | -0.121 [-0.134, 0.254] | 580 |
| 3 | near_miss | -0.688 [-0.953, -0.430] | 696 |
| 5 | matched | 0.975 [0.975, 1.397] | 508 |
| 5 | near_miss | 0.288 [-0.065, 0.615] | 674 |


### Pre-registered criterion

- h=1: events with outcome 3, diff 0.426 [-0.502, 1.129] -> fail
- h=3: events with outcome 1, diff -0.688 [-0.953, -0.430] -> fail
- overall: **not shown**

## Events

| trade_date | expiry | strike | option_type | k | volume | oi | r_t | thr | r_h1 | r_h2 | r_h3 | r_h5 | R_h1 | R_h3 | row_id |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-10-27 00:00:00 | 2026-11-09 00:00:00 | 20400.000 | PE | -0.111 | 55 | 9555 | 2.242 | 2.000 | 0.679 |  |  |  | 1.563 |  | BhavCopy_NSE_FO_0_0_0_20261027_F_0000.csv.zip#32875 |
| 2026-11-30 00:00:00 | 2026-12-29 00:00:00 | 30000.000 | CE | 0.137 | 5410 | 1569935 | 2.292 | 2.000 | 2.331 | 1.098 | 1.933 | 0.974 | -0.040 | 0.359 | BhavCopy_NSE_FO_0_0_0_20261130_F_0000.csv.zip#28747 |
| 2026-12-01 00:00:00 | 2026-12-15 00:00:00 | 28700.000 | CE | 0.097 | 106 | 5395 | 2.779 | 2.000 | 1.425 |  |  |  | 1.354 |  | BhavCopy_NSE_FO_0_0_0_20261201_F_0000.csv.zip#31292 |
| 2026-12-02 00:00:00 | 2026-12-15 00:00:00 | 23000.000 | PE | -0.110 | 7543 | 194740 | 2.026 | 2.000 |  |  |  |  |  |  | BhavCopy_NSE_FO_0_0_0_20261202_F_0000.csv.zip#30254 |
| 2026-12-07 00:00:00 | 2026-12-22 00:00:00 | 23000.000 | PE | -0.121 | 449 | 53625 | 2.729 | 2.000 |  |  |  |  |  |  | BhavCopy_NSE_FO_0_0_0_20261207_F_0000.csv.zip#30704 |


## Concentration check (week 2026-11-30 .. 2026-12-07)

Events in that week: 4 of 5. Headline rerun excluding those dates (all groups):

| h | group | n_obs | n | attrition beyond/absent | hit rate [Wilson 95%] | mean R_h vp [boot 95%] | median R_h vp [boot 95%] | mean frac reverted [boot 95%] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | event | 1 | 1 | 0/0 | 1.00 [0.21, 1.00] | 1.563 [1.563, 1.563] | 1.563 [1.563, 1.563] | 0.697 [0.697, 0.697] |
| 1 | matched | 3 | 3 | 0/0 | 1.00 [0.44, 1.00] | 0.245 [0.245, 0.245] | 0.359 [0.359, 0.359] | 0.333 [0.333, 0.333] |
| 1 | near_miss | 19 | 14 | 1/4 | 0.93 [0.69, 0.99] | 0.650 [0.392, 0.927] | 0.604 [0.478, 0.992] | 0.409 [0.256, 0.576] |
| 3 | event | 1 | 0 | 0/1 | n/a | n/a | n/a | n/a |
| 3 | matched | 3 | 0 | 0/3 | n/a | n/a | n/a | n/a |
| 3 | near_miss | 19 | 14 | 1/4 | 1.00 [0.78, 1.00] | 0.962 [0.706, 1.182] | 0.971 [0.760, 1.247] | 0.604 [0.447, 0.739] |


| h | event minus | diff mean R_h vp [boot 95%] | dropped draws |
| --- | --- | --- | --- |
| 1 | matched | 1.319 [1.319, 1.319] | 0 |
| 1 | near_miss | 0.914 [0.610, 1.124] | 697 |
| 3 | matched | n/a | 0 |
| 3 | near_miss | n/a | 2000 |


## Exploratory breakdowns (descriptive only, not part of the verdict)

**By option_type**

| option_type | n | mean_R_h1 | mean_R_h3 |
| --- | --- | --- | --- |
| CE | 2 | 0.657 | 0.359 |
| PE | 3 | 1.563 |  |


**By money**

| money | n | mean_R_h1 | mean_R_h3 |
| --- | --- | --- | --- |
| >0.05 | 5 | 0.959 | 0.359 |


**By dte**

| dte | n | mean_R_h1 | mean_R_h3 |
| --- | --- | --- | --- |
| 8-30d | 5 | 0.959 | 0.359 |


**By month**

| month | n | mean_R_h1 | mean_R_h3 |
| --- | --- | --- | --- |
| 2026-10 | 1 | 1.563 |  |
| 2026-11 | 1 | -0.040 | 0.359 |
| 2026-12 | 3 | 1.354 |  |


## Sources

Per-date surfaces `data/store/surface/<date>/quotes.parquet`, each built from the one bhavcopy below (sha256 in `data/raw/manifest.json`). Rate: `data/rates/rates.csv` (sha256 in `data/rates/manifest.json`). Observations with row ids: `reports/backtest_C_obs.csv`.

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
