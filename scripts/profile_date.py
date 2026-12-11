"""B0: cProfile one date's full build (shipped settings), print top hotspots."""

from __future__ import annotations

import cProfile
import pstats
import sys
from datetime import date
from pathlib import Path

from volsurface.cli import build_cutoff, surface_for
from volsurface.config import load_settings

d = date.fromisoformat(sys.argv[1])
out = Path(sys.argv[2])
pr = cProfile.Profile()
pr.enable()
surface_for(Path("."), d, build_cutoff(d), load_settings())
pr.disable()
pr.dump_stats(out)
pstats.Stats(str(out)).sort_stats("cumulative").print_stats(25)
pstats.Stats(str(out)).sort_stats("tottime").print_stats(15)
