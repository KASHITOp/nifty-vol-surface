# Handoff — Nifty Volatility Surface Engine

## Run 2 status (2026-12-11, unattended): Phase A0 done

- A0 committed: `baselines/pre_A/` (30 dates; flags lee_wing 28, mispricing 6, butterfly 4,
  calendar 1; CP_GAP median 0.23 vol pts; runtime median 42 s/date under 6 workers).
- Next: Phase A (A1 OI filter + ledger, A2 point-in-time rates, A3 parity forwards,
  A4 degenerate guard, A5 staged re-runs and flag diff), then Phase B (speed).
- Resume: `uv run pytest`; decisions from D-21 on in DECISIONS.md.

---

# Run 1 handoff (2026-12-10)

**Status: done.** Phases 0–6 are committed locally (no remote, nothing pushed). 79 tests pass
offline; ruff and mypy --strict are clean. Reports were built for all 30 real trade dates.

## Results

- Real data: 30 official NSE UDiFF F&O bhavcopies, 2026-10-27 .. 2026-12-09, downloaded
  politely (≤ 1 request / 3 s), cached in `data/raw/` with sha256 in `manifest.json`.
- `reports/<date>.html` (30 files, self-contained, about 5 MB each, open offline) and
  `reports/summary.json`. Start with `reports/2026-12-09.html`.
- Fit quality: mean SVI RMSE 0.12–0.28 vol points per date; worst slice 0.54.
- Flags over 30 dates: 28 Lee-wing, 4 butterfly, 1 calendar, 6 mispricing.
  Full table and the proof list: `VERIFICATION.md`.
- Build artifacts with provenance per date: `data/store/surface/<date>/`.

## Resume / reproduce

```
cd D:\vol-surface
uv sync
uv run pytest
uv run volsurface fetch --days 30    # only downloads what is not cached
uv run volsurface ingest
uv run volsurface run-all            # ~1–2 min per date
uv run python scripts/summarize.py
```
One date: `uv run volsurface report --date 2026-12-09` (add `--as-of 2026-12-09T17:00` to
see the as-of guard refuse data not yet public).

## Decisions for your review (all in DECISIONS.md)

| ID | Short version | Worth a look? |
|---|---|---|
| D-01 | Project is in `D:\vol-surface`, not `C:\` (C: folder did not exist; session was on D:) | yes |
| D-02 | Planning docs in `.planning/` (GSD); review docs at the repo root | |
| D-03 | Data source: official UDiFF bhavcopy URL; format confirmed on a real file | |
| D-04 | available_at = trade date 18:00 IST (real zip timestamp: 17:54) | |
| D-05 | Forward: the listed future for monthlies; parity-implied for weeklies; spot·e^{rT} last resort | yes |
| D-06 | Liquidity flags: zero volume, < ₹0.50, \|k\|/(0.20√T) > 3, no forward | yes |
| D-07 | Parquet per trade date, read only via `load_asof` | |
| D-08 | ACT/365, 15:30 → 15:30, T = days/365 | |
| D-09 | r = 5.45% (RBI 182-day T-bill cut-off, 2026-06-24); no Dec-2026 print found | yes |
| D-10 | Fixtures are trimmed real files for 12-08 and 12-09 | |
| D-11 | OTM-only smiles; Brent [1e-4, 5] after a bounds check; failures get a reason code | |
| D-11a | Monthlies keep the future as F although parity says futures are 3–20 bp rich | **yes** |
| D-12 | Mispricing: > 2 vol pts AND > 2 robust σ (MAD) | |
| D-13 | SVI weights = vega, normalised, floor 0.05 | |
| D-14 | SVI fitted with box-bounded reparametrisation, 17 deterministic starts | |
| D-15 | ≥ 5 points to fit; arbitrage checks over the quoted k-range (±25% for butterfly) | |
| D-16 | Sticky-strike Black-76 Greeks; 25Δ via forward delta | |
| D-17 | **IVs use close, not settle**: NSE settle is theoretical for thin strikes | **yes** |
| D-18 | No fit for expiries with only a spot-carry forward | |
| D-19 | Report layout; surface drawn only where quoted | |
| D-20 | `reports/`, `data/` gitignored | |

Open questions for you:
1. **D-11a**: switch monthly expiries to the parity forward too? It is one condition in
   `forwards.py`. It would remove the small put/call kink at F and match how the weeklies
   are done.
2. **D-17**: happy with close + excluding settle ≠ close rows? The alternative is VWAP-like
   prices, which the bhavcopy does not have.
3. **D-09**: plug in the current 91-day T-bill yield (`config.RISK_FREE_RATE`).
4. Degenerate V-shaped SVI fits (σ at the 1e-4 bound) are flagged, not prevented. A lower σ
   bound (e.g. 0.005) or an SSVI/Gatheral-Jacquier repaired fit would fix it.

## Blockers

None (BLOCKERS.md). The official archive served every request on the first try.

## Not built (optional per spec)

- Repaired arbitrage-free fit alongside the raw one.

## Next steps

1. **Live intraday chain via a broker API** (e.g. Kite Connect / Upstox / Dhan) feeding the same
   `build_surface` input: bid/ask instead of close, a real-time forward, and available_at = quote time.
2. **Frontend** (Hallmark): the report sections map 1:1 to `data/store/surface/<date>/`
   outputs (surface.json, term_structure.csv, mispricing.csv).
3. **Backtest of mispricing flags**: for each flag (as-of safe), track the next-day
   IV/price change of that strike against the fitted vol. The row_ids and available_at
   needed for a no-lookahead backtest are already stored.
4. Speed: a full date takes 25–100 s, almost all of it SVI multi-starts. Fewer starts after
   the first good fit, or warm-starting from the previous day's parameters, would cut it 5–10×.
5. Repaired SVI / SSVI fit, plus the forward choice from open question 1.
