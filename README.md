# volsurface — Nifty Volatility Surface Engine

End-of-day NIFTY index option volatility surfaces from NSE's official F&O bhavcopy:

ingest (with provenance, as-of safe) → Black-76 implied vol → raw SVI per expiry →
butterfly / calendar arbitrage flags → sticky-strike Greeks → mispricing flags → HTML report.

```
uv sync
uv run volsurface fetch --days 30            # polite download of official bhavcopy zips
uv run volsurface build --date 2026-12-09    # as-of safe build for one date
uv run volsurface report --date 2026-12-09   # writes reports/<date>.html
uv run pytest
```

Planning docs live in `.planning/` (GSD layout). Decisions: `DECISIONS.md`. Blockers: `BLOCKERS.md`.
Status for the next session: `HANDOFF.md`.
