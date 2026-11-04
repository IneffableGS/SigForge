"""Point-in-time daily price factors on a membership schedule (07 DP-5)."""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.pit_price_panel import FACTOR_IDS, build_pit_price_factors

D0 = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _closes(n: int, tail: float | None = None) -> dict[str, float]:
    out = {(D0 + timedelta(days=i)).isoformat(): 100.0 * (1.01 ** i) * (1 + 0.02 * ((-1) ** i)) for i in range(n)}
    if tail is not None:  # replace everything from day 40 on (the scored day and later)
        out.update({(D0 + timedelta(days=i)).isoformat(): tail for i in range(40, n)})
    return out


def test_factors_ignore_the_scored_day_and_later() -> None:
    ts = (D0 + timedelta(days=40)).isoformat()
    members = {"2024-02": ["AUSDT"]}
    a, _ = build_pit_price_factors(members, {"AUSDT": _closes(60)}, start=ts, end=ts)
    b, _ = build_pit_price_factors(members, {"AUSDT": _closes(60, tail=1.0)}, start=ts, end=ts)
    assert set(a) == set(FACTOR_IDS)
    for fid in FACTOR_IDS:
        assert a[fid][ts]["AUSDT"] == pytest.approx(b[fid][ts]["AUSDT"])


def test_definitions_and_membership() -> None:
    c = _closes(60)
    ts = (D0 + timedelta(days=40)).isoformat()
    day = lambda k: (D0 + timedelta(days=k)).isoformat()  # noqa: E731
    factors, forwards = build_pit_price_factors({"2024-02": ["AUSDT"], "2024-01": []}, {"AUSDT": c},
                                                start=day(20), end=ts)
    assert factors["ret_1d"][ts]["AUSDT"] == pytest.approx(c[day(39)] / c[day(38)] - 1)
    assert factors["ret_7d"][ts]["AUSDT"] == pytest.approx(c[day(39)] / c[day(32)] - 1)
    assert factors["ret_28d"][ts]["AUSDT"] == pytest.approx(c[day(39)] / c[day(11)] - 1)
    rets = [math.log(c[day(k)] / c[day(k - 1)]) for k in range(12, 40)]
    assert factors["vol_28d"][ts]["AUSDT"] == pytest.approx(statistics.stdev(rets))
    assert forwards[ts]["AUSDT"] == pytest.approx(c[ts] / c[day(39)] - 1)
    assert day(25) not in forwards  # January: not a member
