# LinkedIn drafts

## (a) What I built

I built a NIFTY options volatility surface from NSE's public end-of-day bhavcopy, and it publishes a static page each evening.

Three rules shaped it. Each build sees only data public by 18:00 IST on that date. Checks flag problems and never fix them. Every number on the page traces to a source file, its sha256 and its trade date.

The first version used settlement prices. On 2026-12-09, settle differed from close on 57% of option rows, and for thin strikes settle is a model price. Switching to close removed 17 spurious mispricings and cut one expiry's fit error from 1.2 to 0.17 vol points.

The raw SVI fit is the headline. A repaired, arbitrage-free surface sits beside it, labelled as repaired.

Live site: https://kashitop.github.io/nifty-vol-surface/

Not investment advice.

#options #volatility

## (b) The result that didn't work, and why I published it anyway

I pre-registered a backtest of my mispricing flags: the rules, horizons and minimum sample size, written before I looked at outcomes.

The sample was too small. Over 88 trade dates the surface raised 5 flags, and the rule needed 10. The verdict is "not shown". The numbers are in the report, but I am not treating them as evidence either way.

I published it anyway because a negative result, stated plainly, is more useful than a chart that looks like a signal. The same goes for the noise study: on end-of-day closes, 29% [24%, 35%] (n=5019) of a 0.25–0.5 vol point residual is gone by the next close. That is a data-quality finding, not a trading edge, since bhavcopy has no bid or ask.

Live site: https://kashitop.github.io/nifty-vol-surface/

Not investment advice.

## Numbers and where they come from

| Number | Meaning | Source file |
| --- | --- | --- |
| 57% | Option rows with settle ≠ close, 2026-12-09 | DECISIONS.md (D-17) |
| 17 | Spurious mispricings removed by switching to close | DECISIONS.md (D-17) |
| 1.2 → 0.17 | Jan-25 fit RMSE, vol pts, before → after | DECISIONS.md (D-17) |
| 88 | Trade dates in the backtest | reports/backtest_C.md |
| 5 | Deduplicated mispricing events | reports/backtest_C.md |
| 10 | Minimum events the pre-registered rule needs | reports/backtest_C.md |
| 29% [24%, 35%], n=5019 | Residual gone by next close, 0.25–0.5 vol pts | reports/residual_noise_C2.md |
| 18:00 IST | Build cutoff: nothing public later is used | DESIGN.md (D-25) |
