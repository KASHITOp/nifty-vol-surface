# The Daily Smile — a NIFTY options vol surface where every number has a receipt.

**Live:** <https://kashitop.github.io/nifty-vol-surface/> · **Repo:** <https://github.com/KASHITOp/nifty-vol-surface>

![Front page of the live site](docs/img/front.png)

![Smile page for one edition](docs/img/smile.png)

## What it does

- Reads NSE's public F&O bhavcopy and keeps only rows public at the time.
- Inverts Black-76 for implied vol. The forward is the listed future where one exists, else put-call parity.
- Fits a raw SVI curve to each expiry. The raw fit is the headline.
- Runs butterfly, calendar and Lee wing checks. Checks flag; none fixes.
- Publishes a static evening edition with receipts.

## Rules it lives by

- **No lookahead.** A build for trade date *t* sees only inputs public by 18:00 IST on *t*.
- **Flag, don't fix.** The raw surface keeps its flags. A repaired surface is drawn beside it, labelled as repaired.
- **Every number is traceable** to a file, its sha256 and its trade date.
- **Point-in-time rates.** The risk-free rate is the RBI 182-day T-bill cut-off yield published by 18:00 IST on each date.

## What we found

- **A settle-vs-close correction.** The first version priced options off NSE's settle price. On 2026-12-09, settle differed from close on 57% of option rows. For thin strikes, settle is a model price: Jan-25 23750 PE closed at 34.00 but settled at 12.99. That produced a flat 14.3% IV block and 17 spurious mispricings. Switching to close (D-17) cut the Jan-25 fit RMSE from 1.2 to 0.17 vol points and removed those flags.
- **The mispricing backtest is "not shown".** It had 5 deduplicated events over 88 trade dates. The pre-registered rule needs at least 10, so no result is claimed. See `reports/backtest_C.md`.
- **Noise in end-of-day closes.** A residual of 0.25 to 1 vol point is often gone by the next close: 29% [24%, 35%] (n=5019) for 0.25–0.5 vol pts, and 34% [28%, 40%] (n=987) for 0.5–1. Bhavcopy has no bid or ask, so none of this is a tradable edge. See `reports/residual_noise_C2.md`.
- **Repair cost.** An arbitrage-free SSVI surface, fitted to the same quotes, sits a median 0.791 vol points RMSE from the raw SVI fit (worst 2.591). Its dense-grid checks found 0 failures across 690 expiry-slices. The cost is an upper bound on the price of being arbitrage-free. See `reports/repair_E1.md`.
- **Rates correction.** The old seed rate was a flat 5.45%; the RBI path runs 5.4702% to 6.5300%. The change moved one flag and added two; the largest ATM IV shift was 0.1117 vol points. See `reports/rates_G0.md`.
- **A one-time history rewrite.** Two real NSE bhavcopy files, committed as test fixtures, were removed from history (D-68). Commit count, order and dates are unchanged; old-to-new hashes are in `docs/history-rewrite-commit-map.csv`.

## Run it

Windows PowerShell, with `uv` installed:

```powershell
uv sync
uv run volsurface run-all          # build every cached trade date
uv run volsurface site             # write the static site to site/
uv run volsurface nightly --publish  # add pending editions, then push site/ to gh-pages only
```

**Windows Task Scheduler.** `scripts\daily_smile_task.xml` registers `DailySmileNightly`: weekdays at 18:45, 19:45 and 21:15 IST, running `scripts\nightly.ps1`. Register it with `schtasks /create /tn DailySmileNightly /xml scripts\daily_smile_task.xml`. Edit the two `D:\vol-surface` paths in the XML if the project moves.

## Repo map

- `src/volsurface/` — the engine. `scripts/` — studies, timing, screenshots, Task Scheduler files.
- `tests/` — the test suite and synthetic bhavcopy fixtures. `reports/` — study write-ups and preregistrations.
- `data/rates/` — the hand-entered RBI rate table. `docs/` — write-ups and images.
- `DECISIONS.md`, `DESIGN.md`, `BLOCKERS.md`, `HANDOFF.md` — decisions, design, open issues, status.

## Data and licence

Derived from NSE's public F&O bhavcopy. The raw NSE files are not redistributed. The risk-free rate is a hand-entered table of RBI 182-day T-bill cut-off yields, each row linked to its press release. This project is not affiliated with NSE or RBI. Code is MIT-licensed (see `LICENSE`).

Not investment advice. Nothing here is a trading signal.

## Numbers and where they come from

| Number | Meaning | Source file |
| --- | --- | --- |
| 57% | Option rows where settle ≠ close, 2026-12-09 | DECISIONS.md (D-17) |
| 14.3% | Flat IV block from settle prices | DECISIONS.md (D-17) |
| 17 | Spurious mispricings removed by the close switch | DECISIONS.md (D-17) |
| 1.2 → 0.17 | Jan-25 fit RMSE, vol pts, before → after | DECISIONS.md (D-17) |
| 5 | Deduplicated mispricing events | reports/backtest_C.md |
| 88 | Trade dates in the backtest | reports/backtest_C.md |
| 10 | Minimum events the pre-registered rule needs | reports/backtest_C.md |
| 29% [24%, 35%], n=5019 | Residual gone by next close, 0.25–0.5 vol pts | reports/residual_noise_C2.md |
| 34% [28%, 40%], n=987 | Residual gone by next close, 0.5–1 vol pt | reports/residual_noise_C2.md |
| 0.791 vp | Median repair RMSE, 690 slices | reports/repair_E1.md |
| 2.591 vp | Worst repair RMSE | reports/repair_E1.md |
| 0 | Dense-grid check failures, repair | reports/repair_E1.md |
| 5.45% | Old flat seed rate | reports/rates_G0.md |
| 5.4702%–6.5300% | RBI rate range used | reports/rates_G0.md |
| 108.0 bp | Largest rate gap | reports/rates_G0.md |
| 0.1117 vp | Largest ATM IV change from rates | reports/rates_G0.md |
| 18:00 IST | Build cutoff and availability time | DESIGN.md (D-25) |
| 3 s | Minimum gap between NSE requests | config (REQUEST_INTERVAL_S) |
| 15 | Maximum dates per nightly run | config (CATCHUP_MAX_DATES), DECISIONS.md (D-69) |
| 91 | Editions on the live site | live masthead, 2026-12-14 edition |
| 12.99 / 34.00 | Jan-25 23750 PE settle / close, 2026-12-09 | DECISIONS.md (D-17) |
| 182-day | RBI T-bill tenor used as the rate | DESIGN.md / data/rates/rates.csv |
| D-68 | History rewrite decision: two blobs removed | DECISIONS.md (D-68) |
| 18:45, 19:45, 21:15 IST | Scheduled nightly triggers | scripts/daily_smile_task.xml |
