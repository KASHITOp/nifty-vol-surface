# I built a vol surface that refuses to lie

I wanted to know what NIFTY index options were saying about risk, day by day. So I built The Daily Smile: a volatility surface from NSE's public end-of-day bhavcopy, published as a static page each evening. Live at <https://kashitop.github.io/nifty-vol-surface/>, code at <https://github.com/KASHITOp/nifty-vol-surface>.

The hard part was not the maths. It was making sure the picture could not quietly be wrong.

## The problem

An implied-vol surface looks authoritative. A smile on a clean chart reads as a fact. But every point on it depends on choices: which price to invert, which forward, which interest rate, which strikes to keep. Get one wrong and the chart still looks fine.

So I set three rules before writing the engine. A build for trade date *t* sees only inputs public by 18:00 IST on *t*. Checks flag problems and never fix them. And every number on the page has to trace to a file, a sha256 and a date. A "receipt" is that trace.

## The settle-vs-close surprise

My first version inverted NSE's settlement price. It seemed the right choice. Then I looked at 2026-12-09. Settle differed from close on 57% of option rows. On thin strikes, settle is a model price, not a trade. The Jan-25 23750 put closed at 34.00 but settled at 12.99. That single contract produced a flat 14.3% IV block and 17 spurious mispricings.

Switching to close (decision D-17) cut the Jan-25 fit error from 1.2 to 0.17 vol points, and the spurious flags went away. The lesson was simple: the choice of price can change the answer a lot, so I now record it as a decision, not a default.

## Why flag, don't fix

It is tempting to smooth a bad point until the surface looks clean. I did not. The raw SVI fit is the headline, with its butterfly, calendar and Lee-wing flags attached. Where the raw surface breaks no-arbitrage, the page says so.

I also built a repaired surface, an arbitrage-free SSVI fitted to the same quotes, and drew it beside the raw one, labelled as repaired. Its median RMSE from the raw fit was 0.791 vol points, with a worst case of 2.591. The dense-grid checks found 0 failures across 690 expiry-slices. That gap is the price of being arbitrage-free on this data, as an upper bound. It is not a trading number.

## Pre-registration, and getting "not shown"

Before I looked at outcomes, I wrote down the rules for a backtest of mispricing flags: which horizons, which controls, what sample counts count as enough. The reports are in `reports/C_prereg.md`, committed before the results.

The result was "not shown". Over 88 trade dates the surface raised 5 mispricing flags, which is 5 deduplicated events. The rule needed at least 10. So the backtest says nothing about whether flags revert, whatever the point estimates look like. The headline rows show the numbers, but I am not presenting them as evidence. Publishing "not shown" is the honest outcome, and it is the one I would most want a reader to notice.

## What the noise study says about end-of-day data

A second study (C2) asked how much of a day-to-day residual on an option close is noise. The answer is: a good part. For residuals of 0.25 to 0.5 vol points, 29% [24%, 35%] (n=5019) of the residual is gone by the next close. For 0.5 to 1 vol point, it is 34% [28%, 40%] (n=987).

That is a data-quality finding. Bhavcopy has no bid or ask, and option closes are not synchronous with each other or with the index. A reverting residual is not a profit after costs. One liquidity bin supported my hypothesis, but it rested on one observation, so I say so in the report rather than count it.

## What I would do next

Intraday quotes would help separate noise from stale closes, which bhavcopy cannot do. I would also move the repaired surface to an extended SSVI form (eSSVI), since part of the cost I measured comes from one shared skew across expiries. And the backtest needs far more history, or a lower threshold under a new pre-registration.

Not investment advice. Nothing here is a trading signal.

## Numbers and where they come from

| Number | Meaning | Source file |
| --- | --- | --- |
| 57% | Option rows where settle ≠ close, 2026-12-09 | DECISIONS.md (D-17) |
| 14.3% | Flat IV block from settle prices | DECISIONS.md (D-17) |
| 17 | Spurious mispricings from settle prices | DECISIONS.md (D-17) |
| 34.00 / 12.99 | Jan-25 23750 PE close / settle | DECISIONS.md (D-17) |
| 1.2 → 0.17 | Jan-25 fit RMSE, vol pts, before → after | DECISIONS.md (D-17) |
| 0.791 vp | Median repair RMSE, 690 slices | reports/repair_E1.md |
| 2.591 vp | Worst repair RMSE | reports/repair_E1.md |
| 690 | Expiry-slices in the repair check | reports/repair_E1.md |
| 0 | Dense-grid check failures, repair | reports/repair_E1.md |
| 88 | Trade dates in the backtest | reports/backtest_C.md |
| 5 | Deduplicated mispricing events | reports/backtest_C.md |
| 10 | Minimum events the pre-registered rule needs | reports/backtest_C.md |
| 29% [24%, 35%], n=5019 | Residual gone by next close, 0.25–0.5 vol pts | reports/residual_noise_C2.md |
| 34% [28%, 40%], n=987 | Residual gone by next close, 0.5–1 vol pt | reports/residual_noise_C2.md |
| 18:00 IST | Build cutoff | DESIGN.md (D-25) |
| 182-day | RBI T-bill tenor used as the rate | DESIGN.md / data/rates/rates.csv |
