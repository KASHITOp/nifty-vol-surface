# Blockers

None. The official archive served all 30 requested trade dates (2026-10-27 .. 2026-12-09) on
the first attempt, at ≤ 1 request per 3 s. 2026-11-10 and 2026-11-24 returned no file
(market holidays). 2026-12-10's file was not yet published when fetched (~06:30 IST).

If the archive starts blocking later: download
`https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip`
in a browser, drop it into `data/raw/`, then run `uv run volsurface ingest`. Manually placed
files are registered in the manifest with their sha256 and are never re-downloaded.

## B-01 (open): rates.csv needs more RBI rows — user to approve source + supply rows

`data/rates/rates.csv` holds one row only: the 5.45% 182-day T-bill (auction 2026-06-24),
published_at set conservatively to 2026-06-25 09:00 IST because the exact RBI release time
was not verified. Every build uses this row. The run was offline and told not to fetch RBI
data or add rates from memory. Needed from you: approve a source (e.g. RBI weekly auction
results) and supply rows with their real publication datetimes; run `volsurface ingest` to
refresh the manifest sha256.
