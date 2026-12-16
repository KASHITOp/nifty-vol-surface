"""E5 screenshots: What Is This? and The Masthead at 1440 and 390 (full page).

Usage: uv run python scripts/shots_E5.py [site_dir] [out_dir]   (default: site, site/_shots)"""

from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

WIDTHS = {1440: 900, 390: 844}
PAGES = ("about", "masthead")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("site")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else site / "_shots"
    out.mkdir(parents=True, exist_ok=True)
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(site))
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        for w, h in WIDTHS.items():
            pg = br.new_page(viewport={"width": w, "height": h})
            for name in PAGES:
                errors: list[str] = []
                pg.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                pg.goto(f"{base}/{name}.html", wait_until="load")
                pg.wait_for_timeout(800)
                over = pg.evaluate("document.documentElement.scrollWidth - innerWidth")
                pg.screenshot(path=str(out / f"e5-{name}-{w}.png"), full_page=True)
                print(f"{name} {w}: overflow {over}px, js errors {errors}")
        br.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
