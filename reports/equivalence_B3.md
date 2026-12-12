# B3: vertex bound reverted (D-40), Lee wing warnings (D-41): B4 equivalence vs post_A

- dates: 30; expiries fitted in both: 243
- max |dIV| on quoted strikes: 0.0256 vol pts (limit 0.05)
- max RMSE change: +0.0004 vol pts (limit +0.02)
- expiries failing IV/RMSE: 0
- arbitrage flag sets identical: True (9 post_A, 9 post_B3)
- WING_WARNING sets: 24 post_A, 27 post_B3; only in post_B3: ['2026-10-27 lee_wing 2026-11-17 right', '2026-12-07 lee_wing 2027-02-23 right', '2026-12-08 lee_wing 2027-01-05 right']; only in post_A: []
- **B4 PASSES** (IV/RMSE limits unchanged; flag identity on arbitrage flags; WING_WARNINGs are model-extrapolation warnings, not arbitrage).
