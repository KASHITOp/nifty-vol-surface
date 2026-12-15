# The Daily Smile (volsurface)

A NIFTY options volatility surface where every number has a receipt: end-of-day implied-vol smiles
from NSE's F&O bhavcopy, a raw SVI fit per expiry (the headline), flags for arbitrage and
off-curve strikes, and a clearly labelled repaired surface beside it.

```powershell
uv sync
uv run volsurface run-all      # build every cached trade date
uv run volsurface site         # write the static site to site/
uv run volsurface nightly      # add tonight's edition (fetch, build, check, swap)
```

Live site: <https://kashitop.github.io/nifty-vol-surface/> (repo: <https://github.com/KASHITOp/nifty-vol-surface>).

**Data note.** Derived from NSE's public F&O bhavcopy; raw files are not redistributed. The risk-free
rate is a hand-entered table of RBI 182-day T-bill cut-off yields with a press-release link per row.
Not affiliated with NSE or RBI. Not investment advice. Code: MIT (see `LICENSE`).

---

## Engine notes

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

## Nightly (local, Windows)

```powershell
uv run volsurface nightly                    # add tonight's edition; builds into site_next/, swaps on success
uv run volsurface site --base-url /vol-surface/   # same site under a sub-path (GitHub Pages); default is relative
```

`nightly` exits 0 with "not public yet" before 18:00 IST, and with "no file (holiday or late)" when NSE has not
published; it never builds a partial day, and any failed check leaves the previous `site/` untouched
(reason in `logs/nightly/<date>.log`, exit 1). Running it twice for one date changes nothing.
It never pushes or deploys.

Retry plan for late files: import `scripts\daily_smile_task.xml` in Task Scheduler (Action, Import Task, or
`schtasks /create /tn DailySmileNightly /xml scripts\daily_smile_task.xml`). It runs `scripts\nightly.ps1` on
weekdays at 18:45, 19:45 and 21:15 (the PC's local time, so keep it on India Standard Time), appending to
`logs\nightly\run-<date>.log`. Edit the two `D:\vol-surface` paths in the XML if the project moves.
