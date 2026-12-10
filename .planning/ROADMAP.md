# Roadmap: Nifty Volatility Surface Engine

## Overview

From an empty repo to a verified, as-of-safe EOD NIFTY vol surface with HTML reports, in seven
phases, each ending with green tests, clean ruff and a local commit.

## Phases

- [ ] **Phase 0: Setup** - uv project, tooling, planning docs
- [ ] **Phase 1: Ingest** - official NSE UDiFF F&O bhavcopy -> typed, provenance-tagged Parquet
- [ ] **Phase 2: Implied Vol** - Black-76, bounded Brent IV solver, OTM smiles, parity check
- [ ] **Phase 3: SVI + Arbitrage** - constrained raw-SVI fits, butterfly and calendar flags
- [ ] **Phase 4: Greeks + Mispricing** - sticky-strike Greeks, residual flags, ATM/RR/BF
- [ ] **Phase 5: Outputs** - CLI build/report, self-contained HTML, summary.json
- [ ] **Phase 6: Verify** - full suite, leak test re-run, VERIFICATION.md

## Phase Details

### Phase 0: Setup
**Goal**: Reproducible Python 3.12 project with ruff, mypy-strict and pytest wired up
**Depends on**: Nothing
**Success Criteria**:
  1. `uv run pytest`, `uv run ruff check`, `uv run mypy` all pass
**Plans**: 1 plan

### Phase 1: Ingest
**Goal**: Typed NIFTY options + futures table with provenance; as-of safe
**Depends on**: Phase 0
**Requirements**: INGEST-01..04
**Success Criteria**:
  1. Every row carries source_file, source_url, trade_date, available_at, row_id
  2. Planted future file never leaks into an as-of query
  3. Liquidity filters flag rows, row count unchanged
**Plans**: 1 plan

### Phase 2: Implied Vol
**Goal**: Correct Black-76 IVs on the matching future per expiry
**Depends on**: Phase 1
**Requirements**: IV-01..03
**Success Criteria**:
  1. Black-76 matches independent reference values
  2. price -> IV -> price round trip within 1e-8 over a grid
  3. Bound violations flagged no_iv
**Plans**: 1 plan

### Phase 3: SVI + Arbitrage
**Goal**: Raw SVI per expiry with butterfly/calendar flags
**Depends on**: Phase 2
**Requirements**: SVI-01..02
**Success Criteria**:
  1. Known parameters recovered from synthetic noiseless/noisy data
  2. Planted butterfly and calendar arbitrage detected; clean surface passes
**Plans**: 1 plan

### Phase 4: Greeks + Mispricing
**Goal**: Greeks and provenance-tagged mispricing flags
**Depends on**: Phase 3
**Requirements**: GREEK-01, MISP-01
**Success Criteria**:
  1. Greeks match finite differences
  2. Flags fire on planted outliers and stay silent on clean data
**Plans**: 1 plan

### Phase 5: Outputs
**Goal**: CLI and self-contained HTML report per date
**Depends on**: Phase 4
**Requirements**: OUT-01
**Success Criteria**:
  1. `volsurface build` and `volsurface report` work on fixtures and real dates
  2. summary.json lists RMSE, arbitrage and mispricing counts per date
**Plans**: 1 plan

### Phase 6: Verify
**Goal**: Evidence of correctness and honest limitations
**Depends on**: Phase 5
**Requirements**: VER-01
**Success Criteria**:
  1. Full suite, ruff, mypy green; VERIFICATION.md written
**Plans**: 1 plan
