"""volsurface CLI: fetch, ingest, build, report, run-all."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from volsurface import config
from volsurface.fetch import fetch_recent
from volsurface.ingest import asof_end_of_day, ingest, load_asof
from volsurface.outputs import save_surface, update_summary
from volsurface.report import write_report
from volsurface.surface import Surface, build_surface


def _as_of(args: argparse.Namespace) -> datetime:
    if args.as_of:
        t = datetime.fromisoformat(args.as_of)
        return t if t.tzinfo else t.replace(tzinfo=config.IST)
    return asof_end_of_day(date.fromisoformat(args.date))


def build(root: Path, d: date, as_of: datetime) -> Surface:
    """As-of safe: only rows with available_at <= as_of are visible."""
    rows = load_asof(root / config.STORE_DIR, as_of)
    day = rows[rows["trade_date"].dt.date == d]
    if day.empty:
        raise SystemExit(f"no bhavcopy for {d} is public as of {as_of.isoformat()}")
    s = build_surface(day)
    save_surface(s, root / config.STORE_DIR)
    update_summary(root / config.REPORT_DIR / "summary.json", s)
    return s


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="volsurface")
    ap.add_argument("--root", type=Path, default=Path("."), help="project root (data/, reports/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download recent official NSE F&O bhavcopies (polite)")
    f.add_argument("--days", type=int, default=30)
    sub.add_parser("ingest", help="parse cached zips into the Parquet store")
    for name in ("build", "report"):
        p = sub.add_parser(name)
        p.add_argument("--date", required=True, help="trade date YYYY-MM-DD")
        p.add_argument("--as-of", help="ISO timestamp (default: end of --date, IST)")
    sub.add_parser("run-all", help="build + report every ingested trade date")
    args = ap.parse_args(argv)
    root: Path = args.root

    if args.cmd == "fetch":
        r = fetch_recent(root / config.RAW_DIR, args.days)
        print(
            f"cached {len(r.got)} days ({r.got[0] if r.got else '-'} .. "
            f"{r.got[-1] if r.got else '-'}); not published: {[str(x) for x in r.missing]}"
        )
        for e in r.errors:
            print("error:", e, file=sys.stderr)
        return 1 if r.errors and not r.got else 0
    if args.cmd == "ingest":
        print(f"wrote {len(ingest(root / config.RAW_DIR, root / config.STORE_DIR))} trade dates")
        return 0
    if args.cmd in ("build", "report"):
        d, as_of = date.fromisoformat(args.date), _as_of(args)
        s = build(root, d, as_of)
        if args.cmd == "report":
            print(write_report(s, as_of, root / config.REPORT_DIR))
        else:
            print(
                f"built {d}: {len(s.fitted())} expiries fitted, {len(s.violations)} "
                f"arbitrage flags, {len(s.mispricing)} mispricing flags"
            )
        return 0
    if args.cmd == "run-all":
        store = root / config.STORE_DIR / "nifty_fo"
        for fp in sorted(store.glob("*.parquet")):
            d = date.fromisoformat(fp.stem)
            s = build(root, d, asof_end_of_day(d))
            print(write_report(s, asof_end_of_day(d), root / config.REPORT_DIR))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
