"""Time single-process builds of the given dates with whatever code is on sys.path; JSON out."""

from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

from volsurface.cli import build_cutoff, surface_for
from volsurface.config import load_settings

root, out = Path(sys.argv[1]), Path(sys.argv[2])
res = {}
for d_iso in sys.argv[3:]:
    d = date.fromisoformat(d_iso)
    t = time.perf_counter()
    surface_for(root, d, build_cutoff(d), load_settings(root / "volsurface.toml"))
    res[d_iso] = round(time.perf_counter() - t, 2)
    print(d_iso, res[d_iso], flush=True)
out.write_text(json.dumps(res, indent=1))
