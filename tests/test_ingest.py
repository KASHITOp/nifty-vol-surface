from __future__ import annotations

import io
import math
import urllib.request
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from tests.conftest import D2, fixture_zip
from volsurface.config import IST
from volsurface.fetch import fetch_one, load_manifest
from volsurface.filters import apply_liquidity_filters
from volsurface.forwards import Forward, forwards_for_day, parity_forward
from volsurface.ingest import SCHEMA, asof_end_of_day, ingest, load_asof, parse_zip

PROVENANCE = ["row_id", "source_file", "source_url", "source_sha256", "trade_date", "available_at"]


@pytest.fixture(scope="module")
def day() -> pd.DataFrame:
    return parse_zip(fixture_zip(D2))


def test_schema(day: pd.DataFrame) -> None:
    assert list(day.columns) == list(SCHEMA)
    assert {str(t) for t in day.dtypes} == {str(pd.Series(dtype=t).dtype) for t in SCHEMA.values()}
    assert set(day["instrument"]) == {"OPT", "FUT"}
    opts = day[day["instrument"] == "OPT"]
    assert set(opts["option_type"]) == {"CE", "PE"}
    assert opts["strike"].gt(0).all()
    futs = day[day["instrument"] == "FUT"]
    assert futs["strike"].isna().all() and futs["option_type"].isna().all()
    # the fixture contains 20 non-NIFTY rows; none may survive
    assert len(day) == 1859


def test_provenance_on_every_row(day: pd.DataFrame) -> None:
    assert day[PROVENANCE].notna().all().all()
    assert day["row_id"].is_unique
    assert (day["available_at"] == pd.Timestamp("2026-12-09 18:00", tz=IST)).all()
    assert day["source_url"].str.startswith("https://nsearchives.nseindia.com/content/fo/").all()


def test_row_id_points_at_the_source_line(day: pd.DataFrame) -> None:
    with zipfile.ZipFile(fixture_zip(D2)) as z:
        lines = z.read(z.namelist()[0]).decode().splitlines()
    for _, r in day.sample(50, random_state=0).iterrows():
        f = lines[int(r["line_no"]) - 1].split(",")
        assert f[7] == "NIFTY"
        assert float(f[21]) == r["settle"]
        if r["instrument"] == "OPT":
            assert float(f[11]) == r["strike"] and f[12] == r["option_type"]


def test_future_price_per_expiry(day: pd.DataFrame) -> None:
    monthly = day[day["expiry"] == pd.Timestamp("2026-12-29")]
    assert monthly["future_price"].eq(26025.9).all()
    weekly = day[day["expiry"] == pd.Timestamp("2026-12-15")]
    assert weekly["future_price"].isna().all()


def _plant_future_file(raw: Path, ymd: str) -> None:
    """A copy of the D2 file relabelled as a later trade date."""
    with zipfile.ZipFile(fixture_zip(D2)) as z:
        inner = z.namelist()[0]
        text = z.read(inner).decode()
    iso = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
    text = text.replace("2026-12-09,2026-12-09,", f"{iso},{iso},")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(inner.replace(D2, ymd), text)
    (raw / f"BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip").write_bytes(buf.getvalue())


def test_planted_future_file_never_leaks(raw_dir: Path, tmp_path: Path) -> None:
    _plant_future_file(raw_dir, "20261210")
    store = tmp_path / "store"
    ingest(raw_dir, store)

    eod = load_asof(store, asof_end_of_day(date(2026, 12, 9)))
    assert pd.Timestamp("2026-12-10") not in set(eod["trade_date"])
    assert (eod["available_at"] <= pd.Timestamp(asof_end_of_day(date(2026, 12, 9)))).all()

    before_pub = load_asof(store, datetime(2026, 12, 9, 17, 59, tzinfo=IST))
    assert set(before_pub["trade_date"]) == {pd.Timestamp("2026-12-08")}

    # sanity: the planted file is really in the store and becomes visible once public
    later = load_asof(store, datetime(2026, 12, 10, 18, 0, tzinfo=IST))
    assert pd.Timestamp("2026-12-10") in set(later["trade_date"])


def test_load_asof_requires_tz(raw_dir: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        load_asof(tmp_path, datetime(2026, 12, 9))


def test_cached_file_never_redownloaded(raw_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> None:
        raise AssertionError("network used")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    manifest: dict[str, dict[str, str | int]] = {}
    assert fetch_one(date(2026, 12, 9), raw_dir, manifest) == "cached"
    entry = manifest[fixture_zip(D2).name]
    assert len(str(entry["sha256"])) == 64
    assert load_manifest(raw_dir) == {}  # fetch_one does not write; fetch_recent saves


def test_parity_forward_recovers_F() -> None:
    F, r, T = 26000.0, 0.06, 0.05
    rows = []
    for i, K in enumerate(range(25500, 26550, 50)):
        c = max(F - K, 0) * math.exp(-r * T) + 50.0  # any C with C - P = e^{-rT}(F - K)
        p = c - math.exp(-r * T) * (F - K)
        for ot, px in (("CE", c), ("PE", p)):
            rows.append(
                {
                    "strike": float(K),
                    "option_type": ot,
                    "settle": px,
                    "close": px,
                    "volume": 10,
                    "row_id": f"f#{i}{ot}",
                }
            )
    res = parity_forward(pd.DataFrame(rows), T, r)
    assert res is not None
    assert res[0] == pytest.approx(F, abs=1e-8)
    assert len(res[1]) == 10


def test_forwards_use_future_when_listed(day: pd.DataFrame) -> None:
    f = forwards_for_day(day)
    assert f[pd.Timestamp("2026-12-29")].method == "future"
    assert f[pd.Timestamp("2026-12-15")].method == "parity"
    assert pytest.approx(6 / 365) == f[pd.Timestamp("2026-12-15")].T


def test_liquidity_filters_flag_not_delete() -> None:
    exp = pd.Timestamp("2026-12-29")
    fw = {exp: Forward(exp, 20 / 365, 26000.0, "future", "x#1")}
    opts = pd.DataFrame(
        {
            "expiry": [exp] * 5,
            "strike": [26000.0, 26100.0, 26200.0, 30000.0, 25900.0],
            "settle": [150.0, 100.0, 0.30, 0.55, 40.0],
            "close": [150.0, 100.0, 0.30, 0.55, 61.5],
            "volume": [100, 0, 50, 5, 9],
        }
    )
    out = apply_liquidity_filters(opts, fw)
    assert len(out) == len(opts)
    assert out["flag_zero_volume"].tolist() == [False, True, False, False, False]
    assert out["flag_below_floor"].tolist() == [False, False, True, False, False]
    # 30000: k = 0.143, sigma_ref*sqrt(T) = 0.0468 -> z = 3.06 > 3
    assert out["flag_far_wing"].tolist() == [False, False, False, True, False]
    assert out["flag_theoretical_settle"].tolist() == [False, False, False, False, True]
    assert out["excluded"].tolist() == [False, True, True, True, True]


def test_fixtures_are_synthetic_and_reproducible() -> None:
    """G1 (B-04): the committed fixtures come from the generator, not from an NSE file."""
    from tests.conftest import D1
    from tests.fixtures.make_synthetic_bhavcopy import HEADER, build_zip

    for ymd in (D1, D2):
        name, blob = build_zip(datetime.strptime(ymd, "%Y%m%d").date())
        assert fixture_zip(ymd).read_bytes() == blob and fixture_zip(ymd).name == name
        with zipfile.ZipFile(fixture_zip(ymd)) as z:
            rows = [ln.split(",") for ln in z.read(z.namelist()[0]).decode().splitlines()]
        assert ",".join(rows[0]) == HEADER
        assert {r[7] for r in rows[1:]} - {"NIFTY"} <= {f"SYNTH{chr(65 + i)}" for i in range(20)}


REAL = sorted((Path(__file__).parents[1] / "data" / "raw").glob("BhavCopy_NSE_FO_*.csv.zip"))


@pytest.mark.skipif(not REAL, reason="no real NSE files in data/raw/ (local-only check)")
def test_real_file_has_the_layout_the_synthetic_fixture_copies() -> None:
    from tests.fixtures.make_synthetic_bhavcopy import HEADER

    with zipfile.ZipFile(REAL[-1]) as z:
        first = z.read(z.namelist()[0]).decode().splitlines()[0]
    assert first == HEADER
    assert not parse_zip(REAL[-1]).empty
