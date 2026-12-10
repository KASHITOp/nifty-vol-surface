from __future__ import annotations

import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "bhavcopy"
D1 = "20261208"
D2 = "20261209"


def fixture_zip(ymd: str) -> Path:
    return FIXTURES / f"BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip"


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    d = tmp_path / "raw"
    d.mkdir()
    for ymd in (D1, D2):
        shutil.copy(fixture_zip(ymd), d)
    return d
