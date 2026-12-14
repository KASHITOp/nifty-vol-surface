"""G0: rebuild all trade dates with the volsurface.toml settings into baselines/post_G0."""

from __future__ import annotations

from pathlib import Path

from volsurface import baseline, config

if __name__ == "__main__":
    baseline.run(
        Path("."), Path("baselines/post_G0"), 6, build_kwargs={"st": config.load_settings()}
    )
    print("wrote baselines/post_G0")
