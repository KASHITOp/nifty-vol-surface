"""Build a small committed fixture from a cached real bhavcopy: header, the first 20 non-NIFTY
rows (to exercise symbol filtering) and every NIFTY index option/future row. Same file name as
the original so the name parser is exercised; the sha256 differs and is recorded per row."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path


def main(src: Path, dst_dir: Path) -> None:
    with zipfile.ZipFile(src) as z:
        (inner,) = z.namelist()
        lines = z.read(inner).decode().splitlines()
    header, body = lines[0], lines[1:]
    other = [ln for ln in body if ",NIFTY," not in ln][:20]
    nifty = [
        ln for ln in body if ln.split(",")[7] == "NIFTY" and ln.split(",")[4] in ("IDO", "IDF")
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(inner, "\n".join([header, *other, *nifty]) + "\n")
    (dst_dir / src.name).write_bytes(buf.getvalue())


if __name__ == "__main__":
    for p in sys.argv[2:]:
        main(Path(p), Path(sys.argv[1]))
