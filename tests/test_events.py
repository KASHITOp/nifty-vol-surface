"""Phase C event study: leakage tests (prereg C1) and estimator recovery on synthetic panels."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from volsurface import events
from volsurface.ingest import available_at_for

EXPIRY = pd.Timestamp("2027-01-26")
SHOCK = (0.025, "CE")  # (k, type) of the contract that gets mispriced


def weekdays(n: int, start: date = date(2026, 1, 5)) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def day_quotes(d: date, i: int, shock: float, extra: float = 0.0) -> pd.DataFrame:
    rows = []
    for j, k in enumerate(np.round(np.linspace(-0.1, 0.1, 9), 3)):
        for typ in ("CE", "PE"):
            noise = 0.002 * (((j * 7 + i * 3 + (typ == "PE")) % 5) - 2) / 2
            resid = shock if (k, typ) == SHOCK else noise
            if (k, typ) == (-0.05, "PE"):
                resid = 0.016  # persistent near-miss: 1.6 vol pts, threshold 2
            rows.append(
                {
                    "trade_date": pd.Timestamp(d),
                    "available_at": available_at_for(d),
                    "expiry": EXPIRY,
                    "strike": 26000 * float(np.exp(k)),
                    "option_type": typ,
                    "k": float(k),
                    "T": 0.1,
                    "volume": 100 + 37 * j,
                    "oi": 5000 + 911 * ((j + 3) % 9),
                    "use_in_fit": True,
                    "svi_iv": 0.15,
                    "iv": 0.15 + resid + extra,
                    "row_id": f"{d}#{j}{typ}",
                    "source_file": f"{d}.zip",
                    "source_sha256": "x" * 64,
                }
            )
    return pd.DataFrame(rows)


def write(store: Path, d: date, q: pd.DataFrame) -> None:
    p = store / "surface" / str(d)
    p.mkdir(parents=True, exist_ok=True)
    q.to_parquet(p / "quotes.parquet", index=False)


def make_store(tmp: Path, n: int = 14, lam: float = 0.5) -> tuple[Path, list[date]]:
    """Shock of 5 vol pts on day 2 decaying by factor (1 - lam) per day."""
    ds = weekdays(n)
    for i, d in enumerate(ds):
        shock = 0.05 * (1 - lam) ** (i - 2) if i >= 2 else 0.0
        write(tmp, d, day_quotes(d, i, shock))
    return tmp, ds


def snap(store: Path, d: date) -> str:
    obs, n_raw = events.decisions_asof(store, available_at_for(d))
    return f"{n_raw}\n" + obs.to_csv(index=False)


def test_leak_mutating_future_leaves_decisions_identical(tmp_path: Path) -> None:
    store, ds = make_store(tmp_path)
    t = ds[5]
    before = snap(store, t)
    full_before = snap(store, ds[-1])
    for i in range(6, 11):  # mutate t+1 .. t+5: big residuals everywhere
        q = pd.read_parquet(store / "surface" / str(ds[i]) / "quotes.parquet")
        q["iv"] += np.linspace(-0.08, 0.08, len(q))
        write(store, ds[i], q)
    assert snap(store, ds[-1]) != full_before  # the mutation does create new decisions
    assert snap(store, t) == before
    # point-in-time: the full run's decisions up to t equal the as-of-t decisions
    full, _ = events.decisions_asof(store, available_at_for(ds[-1]))
    asof_t, _ = events.decisions_asof(store, available_at_for(t))
    upto = full[full["trade_date"] <= pd.Timestamp(t)].reset_index(drop=True)
    pd.testing.assert_frame_equal(upto, asof_t)


def test_leak_planted_future_file_never_seen(tmp_path: Path) -> None:
    store, ds = make_store(tmp_path)
    t = ds[5]
    before = snap(store, t)
    fut = ds[-1] + timedelta(days=30)
    write(store, fut, day_quotes(fut, 99, 0.09, extra=0.0))
    assert "event" in snap(store, fut)  # visible once public
    assert snap(store, t) == before


def test_leak_outcome_reads_only_t_plus_h(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, ds = make_store(tmp_path)
    obs, _ = events.decisions_asof(store, available_at_for(ds[3]))
    ev = obs[(obs["group"] == "event") & (obs["trade_date"] == pd.Timestamp(ds[2]))]
    assert len(ev) == 1
    read: list[str] = []
    real = pd.read_parquet

    def spy(path: Path, *a: object, **kw: object) -> pd.DataFrame:
        read.append(Path(path).parent.name)
        return real(path, *a, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(pd, "read_parquet", spy)
    out = events.outcomes(store, ev, events.surface_dates(store))
    assert sorted(set(read)) == sorted(str(ds[2 + h]) for h in events.HORIZONS)
    assert str(ds[2]) not in read
    assert out["R_h1"].iloc[0] == pytest.approx(2.5)  # 5 -> 2.5 vol pts


def test_end_to_end_reversion_and_controls(tmp_path: Path) -> None:
    store, ds = make_store(tmp_path, lam=0.5)
    obs, n_raw = events.decisions_asof(store, available_at_for(ds[-1]))
    assert n_raw == 2  # day 2 (5 vp) and day 3 (2.5 vp); day 3 is the same event
    assert (obs["group"] == "event").sum() == 1
    m = obs[obs["group"] == "matched"]
    assert len(m) == 3 and (m["option_type"] == "CE").all() and not m["flag"].any()
    nm = obs[obs["group"] == "near_miss"]
    assert len(nm) == len(ds) and (nm["r_t"].round(6) == 1.6).all()
    out = events.outcomes(store, obs, events.surface_dates(store))
    e = out[out["group"] == "event"].iloc[0]
    assert e["frac_h1"] == pytest.approx(0.5) and e["st_h5"] == "ok"
    assert (out.loc[out["group"] == "near_miss", "st_h1"] == "beyond").sum() == 1


def synthetic_obs(revert: float, n_dates: int = 40, seed: int = 1) -> pd.DataFrame:
    """Events (one per date) revert by `revert`; near-misses (3 per date) do not."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_dates):
        t = pd.Timestamp("2026-01-01") + pd.Timedelta(days=i)
        for group, n, size, rv in (("event", 1, 5.0, revert), ("near_miss", 3, 1.6, 0.0)):
            for _ in range(n):
                r0 = size * rng.choice([-1.0, 1.0])
                row: dict[str, object] = {"trade_date": t, "group": group, "r_t": r0}
                for h in events.HORIZONS:
                    rh = r0 * (1 - rv) + rng.normal(0, 0.3)
                    row |= {
                        f"st_h{h}": "ok",
                        f"R_h{h}": -np.sign(r0) * (rh - r0),
                        f"frac_h{h}": -np.sign(r0) * (rh - r0) / abs(r0),
                    }
                rows.append(row)
    return pd.DataFrame(rows)


def test_estimator_recovers_known_reversion() -> None:
    obs = synthetic_obs(0.5)
    s = events.summarize(obs, "event", 1)
    assert s["mean_frac_lo"] < 0.5 < s["mean_frac_hi"]
    assert s["hit"] == 1.0 and s["n"] == 40
    ok, _ = events.works(obs)
    assert ok


def test_estimator_reports_no_effect_when_none() -> None:
    obs = synthetic_obs(0.0)
    d = events.difference(obs, "near_miss", 1)
    assert d["lo"] < 0 < d["hi"]
    ok, _ = events.works(obs)
    assert not ok


def test_wilson_interval() -> None:
    lo, hi = events.wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-4) and hi == pytest.approx(0.9433, abs=1e-4)
