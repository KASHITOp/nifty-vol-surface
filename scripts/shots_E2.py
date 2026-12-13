"""E2-2 screenshot pass: every page type at 1440 and 390 into site/_shots/, plus overflow and
front-page weight. Drives the installed Chrome via Playwright (no browser download).

Usage: uv run volsurface site && uv run python scripts/shots_E2.py"""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

SITE = Path("site")
OUT = SITE / "_shots"
WIDTHS = {1440: 900, 390: 844}


def _pages() -> dict[str, str]:
    eds = sorted(p.name for p in (SITE / "e").iterdir())
    return {
        "front": "index.html",
        "smile": f"e/{eds[-1]}/smile.html",
        "blotter": "blotter.html",
        "archive": "archive.html",
        "corrections": "corrections.html",
        "back-issue-front": f"e/{eds[0]}/index.html",
        "back-issue-smile": f"e/{eds[0]}/smile.html",
    }


def _settle(page: Page) -> None:
    """Scroll through so every lazy chart draws, then return to the top."""
    h = page.evaluate("document.body.scrollHeight")
    for y in range(0, h + 900, 600):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(120)
    page.wait_for_timeout(1500)
    page.evaluate("window.scrollTo(0, 0)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    lines = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for w, h in WIDTHS.items():
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            for name, path in _pages().items():
                page = ctx.new_page()
                sizes: list[int] = []
                page.on("response", lambda r, s=sizes: s.append(len(r.body())) if r.ok else None)
                errors: list[str] = []
                page.on("pageerror", lambda e, er=errors: er.append(str(e)))
                page.goto(base + path, wait_until="networkidle")
                weight = sum(sizes)  # before scrolling: what the first load costs
                _settle(page)
                if name == "smile" and w == 1440:
                    page.click(".toggle")
                    page.wait_for_timeout(2500)
                over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                page.screenshot(path=str(OUT / f"{name}-{w}.png"), full_page=True)
                lines.append(
                    f"{name:18s} {w:5d}px  first-load {weight / 1024:7.0f} KB  "
                    f"overflow {over:3d}px  js-errors {len(errors)} {errors[:1]}"
                )
                page.close()
            ctx.close()
        browser.close()
    httpd.shutdown()
    print("\n".join(lines))


if __name__ == "__main__":
    main()
