# Nifty Volatility Surface Engine

## What This Is

A Python library + CLI that turns NSE's official end-of-day F&O bhavcopy into an auditable
NIFTY implied-volatility surface: Black-76 IVs, raw-SVI fits per expiry, static-arbitrage flags,
sticky-strike Greeks and mispricing flags, rendered as a self-contained HTML report per date.

## Core Value

Every number on the surface traces back to a public source file and is computed only from data
that was public at the as-of time (no lookahead).

## Requirements

### Active

- [x] INGEST-01: Download official NSE UDiFF F&O bhavcopy politely, cache with sha256 manifest
- [x] INGEST-02: Parse NIFTY options + futures to a typed table with provenance on every row
- [x] INGEST-03: As-of queries only return rows with available_at <= as_of (leak test)
- [x] INGEST-04: Liquidity filters flag (never delete) rows
- [x] IV-01: Black-76 pricing on the matching future, ACT/365 to 15:30 IST expiry
- [x] IV-02: Brent IV solver with no-arb bound check; out-of-bounds -> no_iv
- [x] IV-03: OTM smile construction and put-call parity residuals
- [x] SVI-01: Constrained raw-SVI weighted fit, multi-start, deterministic
- [x] SVI-02: Durrleman butterfly + calendar checks, flagged with location and size
- [x] GREEK-01: Black-76 Greeks from fitted vol (sticky strike)
- [x] MISP-01: Mispricing flags with provenance; ATM term structure, 25d RR/BF
- [x] OUT-01: CLI build/report; self-contained Plotly HTML; summary.json
- [x] VER-01: VERIFICATION.md, full suite green, ruff + mypy clean

### Out of Scope

- Intraday / live chains (EOD only for v1)
- Frontend design (later, with Hallmark)
- Trading signals / backtests (next milestone)

## Non-negotiables

1. NO LOOKAHEAD: every row stores source_file, source_url, trade_date, available_at. As-of queries
   filter on available_at <= as_of. A test plants a future file and fails if it leaks.
2. Every number traces back: IV, SVI params, Greeks and flags link to source_file + row id +
   trade_date + available_at.
3. Math is verified against known answers, never just "it runs".

## Constraints

- Python 3.12, uv, pytest, ruff, mypy --strict on src/
- Local git only. Never push. No secrets.
- Tests never touch the network; small committed fixtures only.
- Official NSE archive downloads only (no HTML scraping, no unofficial APIs); ≤1 request / 3 s.

## Key Decisions

See `/DECISIONS.md` (D-01 ...).
