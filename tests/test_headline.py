"""E2-0: each headline fires on its own rule only (DESIGN.md section 7)."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from volsurface.config import Settings
from volsurface.web.headline import KICKERS, RULES, Ctx, Metrics, metrics, pick

ST = Settings()
PREV = Metrics(atm30=13.0, rr30=-1.0, atm90=14.0, n_arb=1, n_wing=0, n_mis=0)


def cur(**kw: object) -> Metrics:
    return replace(PREV, **kw)  # type: ignore[arg-type]


CASES: dict[str, tuple[Metrics, Metrics | None]] = {
    "FIRST_EDITION": (PREV, None),
    "THIN_PAPER": (cur(atm30=None), PREV),
    "VOL_JUMPS": (cur(atm30=14.0, atm90=15.0), PREV),
    "VOL_SHEDS": (cur(atm30=12.0, atm90=13.0), PREV),
    "CURVE_FLIPS": (cur(atm90=12.9), PREV),
    "CURVE_STAYS_FLIPPED": (cur(atm90=12.8), replace(PREV, atm90=12.8)),
    "PUTS_PAY_UP": (cur(rr30=-1.3), PREV),
    "CALLS_CATCH_UP": (cur(rr30=-0.6), PREV),
    "FLATTENS": (cur(atm90=13.6), PREV),
    "STEEPENS": (cur(atm90=14.4), PREV),
    "VOL_EDGES_UP": (cur(atm30=13.5, atm90=14.5), PREV),
    "VOL_EASES": (cur(atm30=12.5, atm90=13.5), PREV),
    "BUSY_BLOTTER": (cur(n_arb=3), PREV),
    "OFF_THE_CURVE": (cur(n_mis=1), PREV),
    "WINGS_WARNED": (cur(n_wing=3), PREV),
    "NOTHING_MOVES": (cur(), PREV),
    "QUIET_BLOTTER": (cur(atm30=13.2, atm90=14.2, n_arb=0), PREV),
    "SMILE_HOLDS": (cur(atm30=13.2, atm90=14.2), PREV),
}

# just inside each threshold: the rule must NOT fire
NEAR_MISS: dict[str, tuple[Metrics, Metrics | None]] = {
    "VOL_JUMPS": (cur(atm30=13.99, atm90=14.99), PREV),
    "VOL_SHEDS": (cur(atm30=12.01, atm90=13.01), PREV),
    "CURVE_FLIPS": (cur(atm90=13.0), PREV),
    "PUTS_PAY_UP": (cur(rr30=-1.29), PREV),
    "CALLS_CATCH_UP": (cur(rr30=-0.71), PREV),
    "FLATTENS": (cur(atm90=13.71), PREV),
    "STEEPENS": (cur(atm90=14.29), PREV),
    "VOL_EDGES_UP": (cur(atm30=13.39, atm90=14.39), PREV),
    "VOL_EASES": (cur(atm30=12.61, atm90=13.61), PREV),
    "BUSY_BLOTTER": (cur(n_arb=2), PREV),
    "OFF_THE_CURVE": (cur(n_mis=0), PREV),
    "WINGS_WARNED": (cur(n_wing=2), PREV),
    "NOTHING_MOVES": (cur(atm30=13.11, atm90=14.11), PREV),
}


def test_rule_set_shape() -> None:
    ids = [r[0] for r in RULES]
    assert 15 <= len(RULES) <= 20 and len(set(ids)) == len(ids)
    assert set(CASES) == set(ids) == set(KICKERS)
    assert len({r[2] for r in RULES}) == len(RULES), "every rule has its own headline"


@pytest.mark.parametrize("rid", list(CASES))
def test_each_rule_fires_on_its_case(rid: str) -> None:
    c, p = CASES[rid]
    assert pick(c, p, ST)[0] == rid


@pytest.mark.parametrize("rid", list(NEAR_MISS))
def test_rule_does_not_fire_just_inside_threshold(rid: str) -> None:
    c, p = NEAR_MISS[rid]
    rule = dict((r[0], r[1]) for r in RULES)[rid]
    assert not rule(Ctx(c, p, ST))
    assert pick(c, p, ST)[0] != rid


def test_chosen_rule_holds_and_no_earlier_rule_does() -> None:
    rng = np.random.default_rng(7)
    seen = set()
    for _ in range(5000):

        def m() -> Metrics:
            a = None if rng.random() < 0.05 else 13 + rng.normal(0, 0.8)
            return Metrics(
                a,
                None if rng.random() < 0.05 else -1 + rng.normal(0, 0.3),
                None if a is None or rng.random() < 0.05 else a + rng.normal(0.5, 0.6),
                int(rng.integers(0, 5)),
                int(rng.integers(0, 5)),
                int(rng.integers(0, 2)),
            )

        c, p = m(), (None if rng.random() < 0.02 else m())
        rid, _ = pick(c, p, ST)
        seen.add(rid)
        ctx = Ctx(c, p, ST)
        i = [r[0] for r in RULES].index(rid)
        assert RULES[i][1](ctx)
        assert not any(r[1](ctx) for r in RULES[:i]), rid
    assert len(seen) >= 14, sorted(seen)


def test_metrics_interpolate_in_total_variance() -> None:
    ts = pd.DataFrame(
        {
            "T": [10 / 365, 50 / 365, 120 / 365],
            "atm_iv": [0.12, 0.14, 0.15],
            "rr25": [-0.01, -0.02, -0.03],
        }
    )
    m = metrics(ts, 0, 0, 0)
    t0, t1 = 10 / 365, 50 / 365
    w = np.interp(30 / 365, [t0, t1], [0.12**2 * t0, 0.14**2 * t1])
    assert m.atm30 == pytest.approx(100 * math.sqrt(w / (30 / 365)))
    assert m.rr30 == pytest.approx(-1.5)
    assert m.atm90 is not None and m.slope == pytest.approx(m.atm90 - m.atm30)
    short = metrics(ts[ts["T"] > 40 / 365], 0, 0, 0)
    assert short.atm30 is None and short.slope is None
