"""E3 screenshot pass: every page at 1440 and 390 for 2026-12-09 and 2026-08-03 into site/_shots/.

Usage: uv run volsurface site && uv run python scripts/shots_E3.py"""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

SITE, OUT = Path("site"), Path("site/_shots")
WIDTHS = {1440: 900, 390: 844}
DATES = ("2026-12-09", "2026-08-03")
GLOBAL = ("blotter",)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def _settle(page: Page) -> None:
    for y in range(0, page.evaluate("document.body.scrollHeight") + 900, 600):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(120)
    page.wait_for_timeout(1500)
    page.evaluate("window.scrollTo(0, 0)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(SITE))
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    pages = {
        f"{k}-{d}": f"e/{d}/{k2}"
        for d in DATES
        for k, k2 in (("front", "index.html"), ("smile", "smile.html"))
    }
    pages |= {g: f"{g}.html" for g in GLOBAL}
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        for w, h in WIDTHS.items():
            ctx = br.new_context(viewport={"width": w, "height": h})
            for name, path in pages.items():
                pg = ctx.new_page()
                errs: list[str] = []
                pg.on("pageerror", lambda e, er=errs: er.append(str(e)))
                pg.goto(base + path, wait_until="networkidle")
                _settle(pg)
                if name.startswith("smile") and w == 1440 and pg.locator(".toggle").count():
                    pg.click(".toggle")
                    pg.wait_for_timeout(2500)
                over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                pg.screenshot(path=str(OUT / f"{name}-{w}.png"), full_page=True)
                print(f"{name}-{w}.png overflow {over}px js-errors {len(errs)}")
                pg.close()
            ctx.close()
        br.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
