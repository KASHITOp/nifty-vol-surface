"""G3 screenshot pass from the LIVE site: front, smile, blotter, archive, corrections at 1440 and 390.

Usage: uv run python scripts/shots_G3.py   (writes site/_shots/live-*.png)"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page, sync_playwright

LIVE = "https://kashitop.github.io/nifty-vol-surface/"
OUT = Path("site/_shots")
WIDTHS = {1440: 900, 390: 844}
PAGES = {
    "front": "e/2026-12-09/index.html",
    "smile": "e/2026-12-09/smile.html",
    "blotter": "blotter.html",
    "archive": "archive.html",
    "corrections": "corrections.html",
}


def _settle(page: Page) -> None:
    for y in range(0, page.evaluate("document.body.scrollHeight") + 900, 600):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(120)
    page.wait_for_timeout(1500)
    page.evaluate("window.scrollTo(0, 0)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        for w, h in WIDTHS.items():
            ctx = br.new_context(viewport={"width": w, "height": h})
            for name, path in PAGES.items():
                pg = ctx.new_page()
                errs: list[str] = []
                bad: list[str] = []
                pg.on("pageerror", lambda e, er=errs: er.append(str(e)))
                pg.on("response", lambda r, b=bad: b.append(r.url) if r.status >= 400 else None)
                pg.goto(LIVE + path, wait_until="networkidle")
                _settle(pg)
                over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                pg.screenshot(path=str(OUT / f"live-{name}-{w}.png"), full_page=True)
                print(f"live-{name}-{w}.png overflow {over}px js-errors {len(errs)} 4xx {bad}")
                pg.close()
            ctx.close()
        br.close()


if __name__ == "__main__":
    main()
