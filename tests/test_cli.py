"""End-to-end on the committed fixtures: ingest -> report, as-of safety at the CLI."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.conftest import D1, D2, fixture_zip
from volsurface.cli import main

REPO_RATES = Path(__file__).parents[1] / "data" / "rates" / "rates.csv"


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    r = tmp_path_factory.mktemp("proj")
    raw = r / "data" / "raw"
    raw.mkdir(parents=True)
    for ymd in (D1, D2):
        shutil.copy(fixture_zip(ymd), raw)
    (r / "data" / "rates").mkdir()
    shutil.copy(REPO_RATES, r / "data" / "rates" / "rates.csv")
    assert main(["--root", str(r), "ingest"]) == 0
    assert main(["--root", str(r), "report", "--date", "2026-12-09"]) == 0
    return r


def test_report_is_self_contained_with_provenance(root: Path) -> None:
    page = (root / "reports" / "2026-12-09.html").read_text(encoding="utf-8")
    assert "<script" in page and "Plotly" in page
    assert "<script src=" not in page  # plotly.js inlined, no external loads
    assert fixture_zip(D2).name in page
    assert "2026-12-09T18:00:00+05:30" in page
    for section in (
        "Smiles with SVI overlay",
        "Term structure",
        "Arbitrage flags",
        "Mispricing flags",
        "Provenance",
    ):
        assert section in page


def test_build_outputs_trace_back(root: Path) -> None:
    meta = json.loads((root / "data/store/surface/2026-12-09/surface.json").read_text())
    fitted = [s for s in meta["slices"] if s["status"] == "fitted"]
    assert len(fitted) >= 5
    for s in fitted:
        assert set(s["svi"]) == {"a", "b", "rho", "m", "sigma"}
        assert s["row_ids"] and all(r.startswith(fixture_zip(D2).name + "#") for r in s["row_ids"])
        assert s["forward_rows"]
    assert meta["available_at"] == "2026-12-09T18:00:00+05:30"
    summary = json.loads((root / "reports/summary.json").read_text())
    assert set(summary["2026-12-09"]["arbitrage"]) == {
        "butterfly",
        "calendar",
        "negative_variance",
        "lee_wing",
    }
    assert summary["2026-12-09"]["rmse_vol_mean"] < 0.01  # under 1 vol point on real data


def test_build_refuses_data_not_yet_public(root: Path) -> None:
    with pytest.raises(SystemExit, match="no bhavcopy for 2026-12-09"):
        main(
            ["--root", str(root), "build", "--date", "2026-12-09", "--as-of", "2026-12-09T17:59:59"]
        )


def _run_all(tmp: Path, workers: int) -> dict[str, bytes]:
    r = tmp / f"w{workers}"
    raw = r / "data" / "raw"
    raw.mkdir(parents=True)
    for ymd in (D1, D2):
        shutil.copy(fixture_zip(ymd), raw)
    (r / "data" / "rates").mkdir()
    shutil.copy(REPO_RATES, r / "data" / "rates" / "rates.csv")
    assert main(["--root", str(r), "ingest"]) == 0
    assert main(["--root", str(r), "run-all", "--workers", str(workers)]) == 0
    out = sorted([*(r / "data/store/surface").rglob("*.*"), *(r / "reports").glob("*.*")])
    return {str(p.relative_to(r)): p.read_bytes() for p in out}


def test_run_all_parallel_is_byte_identical(tmp_path: Path) -> None:
    one, many = _run_all(tmp_path, 1), _run_all(tmp_path, 2)
    assert set(one) == set(many) and len(one) >= 2 * 6 + 1
    for name in one:
        assert one[name] == many[name], name
