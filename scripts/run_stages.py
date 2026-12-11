"""A5: re-run all dates with Phase A stages switched on cumulatively, plus the
min_per_side sensitivity. Writes baselines/stages_A/<name>/ and baselines/post_A/."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from volsurface import baseline
from volsurface.config import PRE_A, load_settings


def main() -> None:
    ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "baselines"
    WORKERS = 6
    shipped = load_settings(ROOT / "volsurface.toml")
    a1 = replace(PRE_A, a1_liquidity=True)
    a2 = replace(a1, a2_pit_rate=True)
    a3 = replace(a2, a3_parity_all=True)
    runs = {
        "stages_A/a1": a1,
        "stages_A/a1_a2": a2,
        "stages_A/a1_a2_a3": a3,
        "post_A": shipped,
        **{f"stages_A/min_per_side_{n}": replace(shipped, min_per_side=n) for n in (3, 4, 6)},
    }
    assert shipped == replace(a3, a4_degenerate_guard=True), "volsurface.toml must ship all stages"
    for name, st in runs.items():
        baseline.run(ROOT, OUT / name, WORKERS, build_kwargs={"st": st})
        print("done", name, flush=True)


if __name__ == "__main__":
    main()
