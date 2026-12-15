# The Daily Smile

A NIFTY options volatility surface from NSE's public bhavcopy, published as a static evening edition. Every number links to a receipt (source file, checksum, date). Where checks fail, the page says so, and the backtest reports "not shown" rather than an unsupported result.

- 91 editions on the live site
- 88 trade dates in the backtest; its verdict is "not shown" (5 events, 10 required)
- 57% of option rows had settle ≠ close on 2026-12-09, so the engine uses close

Stack: Python 3.12 · uv · NumPy · SciPy · pandas · pyarrow · Plotly · Jinja2 · pytest · ruff · mypy --strict · static HTML · GitHub Pages

Live: https://kashitop.github.io/nifty-vol-surface/ · Not investment advice.

## Numbers and where they come from

| Number | Meaning | Source file |
| --- | --- | --- |
| 91 | Editions on the live site | live masthead, 2026-12-14 edition |
| 88 | Trade dates in the backtest | reports/backtest_C.md |
| 5 | Deduplicated events; 10 required | reports/backtest_C.md |
| 57% | Option rows with settle ≠ close, 2026-12-09 | DECISIONS.md (D-17) |
| 3.12 | Python version, requires-python >=3.12,<3.13 | pyproject.toml |
