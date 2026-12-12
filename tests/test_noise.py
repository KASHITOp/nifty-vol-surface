"""C2 residual noise study: leak test and recovery of a known noise level."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.test_events import EXPIRY, make_store, weekdays, write
from volsurface import noise
from volsurface.ingest import available_at_for


def test_leak_mutating_future_leaves_r_and_bins_identical(tmp_path: Path) -> None:
    store, ds = make_store(tmp_path)
    t = ds[5]

    def snap(d: date) -> str:
        obs, dropped = noise.observations(store, available_at_for(d))
        cols = ["trade_date", "expiry", "strike", "option_type", "r_t", "r_bin", "liq"]
        return f"{dropped}\n" + obs[cols].to_csv(index=False)

    before, full_before = snap(t), snap(ds[-1])
    for i in range(6, 9):  # t+1 .. t+3
        q = pd.read_parquet(store / "surface" / str(ds[i]) / "quotes.parquet")
        q["iv"] += np.linspace(-0.03, 0.05, len(q))
        q["volume"] = q["volume"][::-1].to_numpy()
        write(store, ds[i], q)
    assert snap(ds[-1]) != full_before  # the mutation is visible to a later as-of
    assert snap(t) == before


def ar1_store(tmp: Path, phi: float, n_dates: int = 40, n_k: int = 80) -> Path:
    """Residuals r_{t+1} = phi r_t + eta (vol pts), eta ~ N(0, 1): E[frac_1] = 1 - phi."""
    rng = np.random.default_rng(7)
    ks = np.linspace(-0.15, 0.15, n_k)
    r = rng.normal(0, 1 / np.sqrt(1 - phi**2), n_k)
    for d in weekdays(n_dates):
        write(
            tmp,
            d,
            pd.DataFrame(
                {
                    "trade_date": pd.Timestamp(d),
                    "available_at": available_at_for(d),
                    "expiry": EXPIRY,
                    "strike": 26000 * np.exp(ks),
                    "option_type": np.where(ks > 0, "CE", "PE"),
                    "k": ks,
                    "T": 0.1,
                    "volume": np.where(np.arange(n_k) % 2 == 0, 5, 5000),
                    "oi": 1000,
                    "use_in_fit": True,
                    "svi_iv": 0.15,
                    "iv": 0.15 + r / 100,
                    "row_id": [f"{d}#{j}" for j in range(n_k)],
                    "source_file": f"{d}.zip",
                    "source_sha256": "x" * 64,
                }
            ),
        )
        r = phi * r + rng.normal(0, 1, n_k)
    return tmp


def test_estimator_recovers_known_noise_level(tmp_path: Path) -> None:
    store = ar1_store(tmp_path, phi=0.4)
    obs, _ = noise.observations(store, available_at_for(weekdays(40)[-1]))
    head = noise.headline(noise.with_outcomes(store, obs))
    big = head[(head["liq"] == "all") & (head["h"] == 1) & head["r_bin"].isin(["[1,2)", "[2,inf)"])]
    for _, row in big.iterrows():
        assert row["mean_frac_lo"] < 0.6 < row["mean_frac_hi"], row.to_dict()
        assert row["mean_frac"] == pytest.approx(0.6, abs=0.15)
    h2 = noise.h2(noise.with_outcomes(store, obs))
    assert (h2["H2"] == "not supported").all()  # same noise in both buckets: no H2 effect
