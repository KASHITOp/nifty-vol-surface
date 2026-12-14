"""Phase A: point-in-time rates (A2), parity forwards (A3), degenerate guard (A4)."""

from __future__ import annotations

import json
import math
import shutil
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from volsurface import black76 as b
from volsurface.cli import build_cutoff, surface_for
from volsurface.config import IST, Settings
from volsurface.forwards import forwards_for_day
from volsurface.ingest import ingest
from volsurface.outputs import save_surface
from volsurface.rates import RateError, load_rate, write_manifest
from volsurface.report import render
from volsurface.surface import build_surface
from volsurface.svi import SVIParams

REPO_RATES = Path(__file__).parents[1] / "data" / "rates" / "rates.csv"
TD = pd.Timestamp("2026-12-09")
F0, R = 26000.0, 0.0545
ST = Settings()
FLAT = SVIParams(a=0.0, b=0.0, rho=0.0, m=0.0, sigma=0.1)  # replaced per test


def _rows(
    expiry: pd.Timestamp,
    p: SVIParams,
    ks: np.ndarray,
    F: float = F0,
    future: bool = False,
    tag: str = "syn",
) -> list[dict[str, object]]:
    """Exact Black-76 prices off an SVI smile; every strike quoted as a CE + PE pair."""
    T = (expiry - TD).days / 365
    base = {
        "source_file": f"{tag}.csv",
        "source_url": "synthetic",
        "source_sha256": "0" * 64,
        "trade_date": TD,
        "available_at": pd.Timestamp(datetime(2026, 12, 9, 18, tzinfo=IST)),
        "expiry": expiry,
        "open": 0.0,
        "high": 0.0,
        "low": 0.0,
        "oi": 100_000,
        "chg_oi": 0,
        "volume": 100,
        "spot": F,
        "future_price": F if future else math.nan,
        "future_row_id": f"{tag}#fut" if future else pd.NA,
    }
    out: list[dict[str, object]] = []
    for i, k in enumerate(ks):
        K = F * math.exp(k)
        iv = math.sqrt(float(p.w(k)) / T)
        for ot in ("CE", "PE"):
            px = float(b.price(F, K, T, R, iv, ot == "CE"))
            rid = f"{tag}#{expiry.date()}-{i}{ot}"
            out.append(
                base
                | {
                    "row_id": rid,
                    "line_no": i,
                    "instrument": "OPT",
                    "strike": K,
                    "option_type": ot,
                    "close": px,
                    "settle": px,
                }
            )
    if future:
        out.append(
            base
            | {
                "row_id": f"{tag}#fut",
                "line_no": 0,
                "instrument": "FUT",
                "strike": math.nan,
                "option_type": pd.NA,
                "close": F,
                "settle": F,
            }
        )
    return out


SMILE = SVIParams(a=0.0004, b=0.02, rho=-0.4, m=0.01, sigma=0.05)  # T = 20d, ATM ~17%
WEEKLY = TD + pd.Timedelta(days=20)
MONTHLY = TD + pd.Timedelta(days=50)
KS = np.linspace(-0.12, 0.10, 41)


def _day(*chains: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame([r for c in chains for r in c])


# ---------------------------------------------------------------- A3 parity forward


def test_parity_forward_recovers_F_exactly() -> None:
    f = forwards_for_day(_day(_rows(WEEKLY, SMILE, KS)), R, ST)[WEEKLY]
    assert f.method == "parity" and f.n_pairs == 5
    assert abs(f.F / F0 - 1) < 1e-8
    assert f.spread_bp < 1e-4


def test_parity_forward_noisy_chain() -> None:
    day = _day(_rows(WEEKLY, SMILE, KS))
    rng = np.random.default_rng(0)
    day["close"] += rng.uniform(-0.5, 0.5, len(day))  # +-half a rupee on every leg
    day["settle"] = day["close"]
    f = forwards_for_day(day, R, ST)[WEEKLY]
    # each F_i is off by at most e^{rT} * 1.0 rupee, so the median is too: < 0.5 bp of F
    assert abs(f.F / F0 - 1) < 5e-5


def test_parity_forward_monthly_falls_back_to_future() -> None:
    day = _day(_rows(MONTHLY, SMILE, KS, future=True))
    opt = day["instrument"] == "OPT"
    day.loc[opt & (day["line_no"] > 1), "volume"] = 0  # only 2 liquid pairs left
    f = forwards_for_day(day, R, ST)[MONTHLY]
    assert f.method == "future" and f.F == F0 and f.n_pairs == 2
    assert "2 liquid pairs < 3" in f.reason


def test_parity_forward_weekly_insufficient_data() -> None:
    day = _day(_rows(WEEKLY, SMILE, KS))
    day.loc[day["line_no"] > 1, "volume"] = 0
    assert forwards_for_day(day, R, ST)[WEEKLY].method == "none"
    s = build_surface(day, R, ST)
    (sl,) = s.slices
    assert sl.status == "insufficient_data" and "no listed future" in sl.reason
    assert s.violations == [] and s.mispricing.empty


def test_parity_selection_never_uses_filtered_strike() -> None:
    day = _day(_rows(WEEKLY, SMILE, KS))
    atm = (day["strike"] - F0).abs()
    hit = atm == atm.min()  # the pair with the smallest |C - P|
    day.loc[hit, "oi"] = ST.min_oi - 1
    day.loc[hit & (day["option_type"] == "CE"), ["close", "settle"]] += 30.0  # would move F
    f = forwards_for_day(day, R, ST)[WEEKLY]
    assert abs(f.F / F0 - 1) < 1e-8
    assert not set(day.loc[hit, "row_id"]) & set(f.source_rows.split(";"))


# ---------------------------------------------------------------- A4 guards


def test_genuine_butterfly_arbitrage_still_flagged() -> None:
    # Vogt's smile (Gatheral & Jacquier 2014), T = 1y: g(k) < 0 for k in ~(0.63, 1.25)
    vogt = SVIParams(a=-0.0410, b=0.1331, rho=0.3060, m=0.3586, sigma=0.4153)
    ks = np.array([k for k in np.arange(-0.55, 0.551, 0.05) if abs(k) > 1e-9])
    expiry = TD + pd.Timedelta(days=365)
    s = build_surface(_day(_rows(expiry, vogt, ks)), R, ST)
    (sl,) = s.slices
    assert sl.status == "fitted" and min(sl.extra["n_put"], sl.extra["n_call"]) >= 8
    assert any(v.kind == "butterfly" for _, v in s.violations)


def test_genuine_calendar_arbitrage_still_flagged() -> None:
    far = SVIParams(a=0.0012, b=0.015, rho=-0.9, m=0.0, sigma=0.05)  # less variance for k > 0.05
    day = _day(_rows(WEEKLY, SMILE, KS), _rows(MONTHLY, far, KS, future=True))
    s = build_surface(day, R, ST)
    assert [sl.status for sl in s.slices] == ["fitted", "fitted"]
    assert any(v.kind == "calendar" for _, v in s.violations)


def test_four_strikes_one_side_is_insufficient_and_shown() -> None:
    ks = np.array([-0.10, -0.08, -0.06, -0.04, -0.02, 0.01, 0.02, 0.03, 0.04])  # 4 calls
    s = build_surface(_day(_rows(WEEKLY, SMILE, ks)), R, ST)
    (sl,) = s.slices
    assert sl.status == "insufficient_data" and sl.fit is None
    assert (sl.extra["n_put"], sl.extra["n_call"]) == (5, 4)
    assert s.violations == [] and s.mispricing.empty
    page = render(s, datetime(2026, 12, 9, 18, tzinfo=IST))
    assert "Expiries not fitted" in page and "5 puts / 4 calls" in page


# ---------------------------------------------------------------- A2 point-in-time rate


def _rates(tmp: Path, *extra: str) -> Path:
    p = tmp / "data" / "rates" / "rates.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO_RATES, p)
    with open(p, "a", encoding="utf-8") as fh:
        fh.writelines(e + "\n" for e in extra)
    write_manifest(p)
    return p


CUT = datetime(2026, 12, 9, 18, tzinfo=IST)


def test_rate_latest_published_row_wins(tmp_path: Path) -> None:
    p = _rates(tmp_path, "2026-12-01,2026-12-02T09:00:00+05:30,6.00,t,u")
    assert load_rate(p, CUT)[0] == pytest.approx(0.06)
    assert load_rate(p, datetime(2026, 12, 1, 18, tzinfo=IST))[0] == pytest.approx(0.065288)


def test_rate_table_is_point_in_time_on_the_auction_boundary(tmp_path: Path) -> None:
    """G0: a 2026-10-13 build uses the 10-07 print (6.0999); 10-14 uses 10-14's (6.2896)."""
    p = _rates(tmp_path)
    r13, row13 = load_rate(p, build_cutoff(date(2026, 10, 13)))
    r14, row14 = load_rate(p, build_cutoff(date(2026, 10, 14)))
    assert r13 == pytest.approx(0.060999) and row13["auction_date"] == "2026-10-07"
    assert r14 == pytest.approx(0.062896) and row14["auction_date"] == "2026-10-14"
    just_before = datetime(2026, 10, 14, 17, 59, tzinfo=IST)
    assert load_rate(p, just_before)[0] == pytest.approx(0.060999)


def test_rate_fails_loudly(tmp_path: Path) -> None:
    p = _rates(tmp_path)
    with pytest.raises(RateError, match="no rate"):
        load_rate(p, datetime(2026, 6, 24, 17, 59, tzinfo=IST))  # before the first row was public
    with pytest.raises(ValueError):
        load_rate(p, datetime(2026, 12, 9, 18))
    with open(p, "a", encoding="utf-8") as fh:
        fh.write("2026-12-01,2026-12-02T09:00:00+05:30,7.0,t,u\n")
    with pytest.raises(RateError, match="manifest"):
        load_rate(p, CUT)
    with pytest.raises(RateError, match="missing"):
        load_rate(tmp_path / "nope.csv", CUT)


def test_planted_future_rate_never_leaks(raw_dir: Path, tmp_path: Path) -> None:
    ingest(raw_dir, tmp_path / "data" / "store")
    d = date(2026, 12, 9)
    _rates(tmp_path)
    s1 = surface_for(tmp_path, d, build_cutoff(d), ST)
    out1 = save_surface(s1, tmp_path / "a")
    # one second after the cutoff, with an absurd rate
    _rates(tmp_path, "2026-12-09,2026-12-09T18:00:01+05:30,50.00,planted,u")
    s2 = surface_for(tmp_path, d, build_cutoff(d), ST)
    out2 = save_surface(s2, tmp_path / "b")
    assert s2.r == pytest.approx(0.065288)
    for f in sorted(out1.iterdir()):
        a, c = f.read_bytes(), (out2 / f.name).read_bytes()
        if f.name != "surface.json":
            assert a == c, f.name
            continue
        ja, jc = json.loads(a), json.loads(c)
        assert ja["rate_row"].pop("sha256") != jc["rate_row"].pop("sha256")  # file did change
        assert ja == jc


def test_lee_wing_support_label() -> None:
    from volsurface.arbitrage import Violation
    from volsurface.surface import with_wing_support

    v = Violation("lee_wing", math.nan, math.nan, math.nan, -0.5, "x right wing slope 2.5 > 2")
    k = np.array([-0.1, -0.05, 0.0, 0.02, 0.04, 0.06])
    assert with_wing_support(v, 0.01, k).wing_support == "PINNED"  # 3 quotes above m
    assert with_wing_support(v, 0.03, k).wing_support == "EXTRAPOLATED"  # 2 above m
    left = Violation("lee_wing", math.nan, math.nan, math.nan, -0.5, "x left wing slope 3 > 2")
    assert with_wing_support(left, -0.04, k).wing_support == "EXTRAPOLATED"  # 1 below m


def test_svi_vertex_stays_in_quoted_range() -> None:
    from volsurface.svi import fit_svi

    k = np.linspace(-0.1, 0.05, 25)
    far = SVIParams(a=0.0005, b=0.05, rho=0.9, m=0.2, sigma=0.02)  # true vertex beyond the data
    fit = fit_svi(k, far.w(k), m_margin=0.0)  # the optional bound still works when asked
    assert k.min() <= fit.params.m <= k.max()


def test_extrapolated_lee_is_wing_warning_not_arbitrage() -> None:
    from volsurface.arbitrage import Violation

    v = Violation("lee_wing", math.nan, math.nan, math.nan, -0.5, "x right wing slope 2.5 > 2")
    assert not v.wing_warning  # unlabelled
    assert replace(v, wing_support="EXTRAPOLATED").wing_warning
    assert not replace(v, wing_support="PINNED").wing_warning
    assert not replace(v, kind="butterfly", wing_support="EXTRAPOLATED").wing_warning
