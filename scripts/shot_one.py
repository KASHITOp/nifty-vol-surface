"""Screenshot one built page: scripts/shot_one.py <path> <width> <out.png> [selector]"""

from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def main(path: str, width: int, out: str, sel: str | None) -> None:
    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory="site")
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        pg = br.new_page(viewport={"width": width, "height": 900})
        pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/{path}", wait_until="networkidle")
        if sel:
            pg.evaluate(f"document.querySelector('{sel}').scrollIntoView()")
            pg.wait_for_timeout(2500)
            pg.locator(sel).first.screenshot(path=out)
        else:
            pg.screenshot(path=out, full_page=True)
        br.close()
    httpd.shutdown()


if __name__ == "__main__":
    Path(sys.argv[3]).parent.mkdir(parents=True, exist_ok=True)
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
