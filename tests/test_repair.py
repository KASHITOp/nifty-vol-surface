"""E1: SSVI repaired surface. Planted arbitrage is still flagged raw, the repair passes the dense
checks, and raw outputs are byte-identical with E1 on and off."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from tests.conftest import D1, D2, fixture_zip
from tests.test_cli import REPO_RATES
from volsurface.arbitrage import butterfly_violations, calendar_violations, check_grid
from volsurface.cli import main
from volsurface.repair import fit_ssvi, isotonic, verify
from volsurface.svi import SVIParams

NEAR = SVIParams(a=-0.0410, b=0.1331, rho=0.3586, m=0.3060, sigma=0.4153)  # Vogt: butterfly arb
FAR = SVIParams(a=0.005, b=0.03, rho=-0.3, m=0.0, sigma=0.1)  # below NEAR: calendar arb


def test_planted_arbitrage_flagged_raw_and_repaired_clean() -> None:
    Ts = np.array([1.0, 1.2])
    k = check_grid(-1.2, 1.2)
    assert any(v.kind == "butterfly" for v in butterfly_violations(NEAR, k))
    assert calendar_violations(NEAR, FAR, k)
    ks = [np.linspace(-1.2, 1.2, 41)] * 2
    targets = [NEAR.iv(ks[0], 1.0), FAR.iv(ks[1], 1.2)]
    theta_raw = np.array([float(NEAR.w(0.0)), float(FAR.w(0.0))])
    m = fit_ssvi(Ts, theta_raw, ks, targets)
    assert m.thetas[0] <= m.thetas[1]  # isotonic step on θ (repaired layer only)
    assert verify(m) == []
    # the raw slices are untouched objects: still flagged afterwards
    assert any(v.kind == "butterfly" for v in butterfly_violations(NEAR, k))


def test_isotonic() -> None:
    assert isotonic(np.array([1.0, 3.0, 2.0, 4.0])).tolist() == [1.0, 2.5, 2.5, 4.0]
    assert isotonic(np.array([3.0, 2.0, 1.0])).tolist() == [2.0, 2.0, 2.0]


def _run(tmp: Path, name: str, e1: bool) -> dict[str, bytes]:
    r = tmp / name
    raw = r / "data" / "raw"
    raw.mkdir(parents=True)
    for ymd in (D1, D2):
        shutil.copy(fixture_zip(ymd), raw)
    (r / "data" / "rates").mkdir()
    shutil.copy(REPO_RATES, r / "data" / "rates" / "rates.csv")
    (r / "volsurface.toml").write_text(f"[layers]\ne1_repair = {str(e1).lower()}\n")
    assert main(["--root", str(r), "ingest"]) == 0
    assert main(["--root", str(r), "run-all", "--workers", "1"]) == 0
    out = sorted([*(r / "data/store/surface").rglob("*.*"), *(r / "reports").glob("*.*")])
    return {p.relative_to(r).as_posix(): p.read_bytes() for p in out}


def test_raw_outputs_identical_with_e1_on_and_off(tmp_path: Path) -> None:
    on, off = _run(tmp_path, "on", True), _run(tmp_path, "off", False)
    rep = {n for n in on if "repaired" in n}
    assert rep and not any("repaired" in n for n in off)  # E1 adds its own files only
    assert set(on) - rep == set(off)
    for name in off:
        assert on[name] == off[name], name
