"""HO-TAKER-4H (two-stage batch 2): the frozen H-TAKER-4H construction on unused history - the taker
buy/sell ratio of the USD-M 4h bar before each decision, held as measure.factor_long_short_periods'
book on spot 4h returns, net of 2 x 17 bps x turnover."""
from __future__ import annotations

import math
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import factor_long_short_periods
from sigforge.layer7_evolution.research import holdout_taker_4h as ho

SYMS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT", "LTCUSDT")
FRAC = {s: 0.40 + 0.04 * k for k, s in enumerate(SYMS)}  # taker buy share of volume
STEP = {s: 0.001 * (k - 2.5) for k, s in enumerate(SYMS)}  # spot return per 4h bar
START = datetime(2022, 1, 1, tzinfo=timezone.utc)
BARS = 6 * 12
SEG = ((date(2022, 1, 2), date(2022, 1, 10)),)
H4 = 4 * 3_600_000


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "bars_4h.db"
    with sqlite3.connect(path) as conn:
        conn.execute(ho.BARS_SCHEMA)
        for s in SYMS:
            for i in range(BARS):
                t = _ms(START) + i * H4
                conn.execute("INSERT INTO bars_4h VALUES ('um', ?, ?, 100.0, 1000.0, ?)", (s, t, 1000.0 * FRAC[s]))
                conn.execute("INSERT INTO bars_4h VALUES ('spot', ?, ?, ?, 1.0, 0.5)",
                             (s, t, 100.0 * (1 + STEP[s]) ** i))
    return path


class _Store:
    def __init__(self, factors, forwards):
        self.factors, self.forwards = factors, forwards

    def load_panel(self, *, ts, exchange):
        return {s: {"taker_4h": v} for s, v in self.factors.get(ts, {}).items()}

    def load_forward_returns(self, *, ts, exchange, horizon):
        return self.forwards.get(ts, {})


def _expected():
    stamps = [t for t in ho.decision_stamps(SEG)]
    iso = [datetime.fromtimestamp(t / 1000, tz=timezone.utc).isoformat() for t in stamps]
    factors = {ts: {s: math.log(FRAC[s] / (1 - FRAC[s])) for s in SYMS} for ts in iso}
    forwards = {ts: {s: STEP[s] for s in SYMS} for ts in iso}
    return factor_long_short_periods(_Store(factors, forwards), exchange="x", factor_id="taker_4h", horizon="4h",
                                     timestamps=iso, expected_direction="long", quantile=ho.QUANTILE)


def test_construction_is_the_frozen_unit_s():
    assert (ho.DIRECTION, ho.QUANTILE, ho.PERIOD_HOURS, ho.BLOCK_SIZE) == ("long", 0.3, 4.0, 6)
    assert len(ho.V2_SYMBOLS) == 20 and "MATICUSDT" in ho.V2_SYMBOLS


def test_periods_equal_the_frozen_construction_on_point_in_time_values(db):
    periods = ho.build_periods(db, segments=SEG, symbols=SYMS)
    expected = _expected()
    assert len(periods) == len(expected) == 9 * 6
    for p, (ts, gross, turnover) in zip(periods, expected):
        assert p.timestamp == int(datetime.fromisoformat(ts).timestamp())
        assert p.gross_bps == pytest.approx(gross * 1e4, rel=1e-9)
        assert p.net_bps == pytest.approx(gross * 1e4 - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * turnover, rel=1e-9)
    assert all(p.gross_bps > 0 for p in periods)


def test_signal_reads_only_the_bar_that_closed_at_the_decision():
    t = _ms(START) + 10 * H4
    perp = {"BTCUSDT": {t - H4: (100.0, 1000.0, 600.0), t: (100.0, 1000.0, 990.0)}}
    assert ho.taker_factor(perp, t) == {"BTCUSDT": pytest.approx(math.log(600.0 / 400.0))}
    assert ho.taker_factor(perp, t + 2 * H4) == {}  # no bar closed at that decision


def test_coverage_counts_periods_with_two_usable_symbols(db):
    assert ho.coverage(db, segments=SEG, symbols=SYMS) == {"decision_periods": 54, "scorable_periods": 54}
    later = ((date(2022, 1, 10), date(2022, 1, 14)),)  # bars end 2022-01-12 23:59
    assert ho.coverage(db, segments=later, symbols=SYMS) == {"decision_periods": 30, "scorable_periods": 18}


def test_declared_windows_are_unused_except_for_this_unit_s_own_record():
    assert {h["id"] for h in ho.unused_check()} <= {"HOLDOUT-B2-HO-TAKER-4H", "HOLDOUT-B2-HO-TAKER-4H-ORDERFLOW"}


def test_a_window_touching_used_order_flow_is_refused():
    edge = ((date(2023, 8, 2), date(2023, 9, 1)),)  # the signal reads 2023-08-01, used by H-OFLOW-CHD
    assert "H-OFLOW-CHD" in {h["id"] for h in ho.unused_check(segments=edge)}
