"""Amended evaluation of the frozen units (2026-11-04 owner decision; amendment record
docs/research/2026-11-04-unit-amendment-sequential-evaluation.md)."""
from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.application.single_evaluation import lock_mismatches
from sigforge.layer7_evolution.research import amended_units as au
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 4, tzinfo=timezone.utc)


class _Store:
    def __init__(self, periods):
        self._p = periods  # ts -> [(symbol, factor, forward_return)]

    def load_panel(self, *, ts, exchange):
        return {s: {"taker_4h": f} for s, f, _ in self._p[ts]}

    def load_forward_returns(self, *, ts, exchange, horizon):
        return {s: r for s, _, r in self._p[ts]}


def test_newinfo_cost_scales_with_turnover():
    stamps = [f"2026-10-26T{h:02d}:00:00+00:00" for h in (0, 4, 8)]
    # the ranking never changes, so only the first period trades
    store = _Store({ts: [("a", 1.0, 0.001), ("b", 2.0, 0.002), ("c", 3.0, -0.001), ("d", 4.0, 0.0)]
                    for ts in stamps})
    periods = au.newinfo_periods("H-TAKER-4H", store, exchange="binance", timestamps=stamps)
    assert [round(p.gross_bps - p.net_bps, 9) for p in periods] == [34.0, 0.0, 0.0]


def test_newinfo_units_and_alpha_are_bonferroni_over_three():
    newinfo = [u for u in au.AMENDED_UNITS.values() if u.kind == "newinfo"]
    assert sorted(u.unit_id for u in newinfo) == ["H-FUND-4H", "H-OICONF-4H", "H-TAKER-4H"]
    assert all(u.one_sided_alpha == pytest.approx(0.025 / 3) for u in newinfo)
    assert all(u.looks == (360, 720, 1080, 2190) and u.block_size == 6 for u in newinfo)
    hl = au.AMENDED_UNITS["H-HLPOS-24H"]
    assert (hl.looks, hl.one_sided_alpha, hl.block_size) == ((60, 120, 180, 365), 0.025, 3)


def _row(at: str, net: float) -> dict:
    return {"snapshot_at": at, "net_notional": net, "long_notional": 50.0, "short_notional": 50.0}


def test_hlpos_window_accepts_a_snapshot_at_0105_utc():
    daily = au.hlpos_decision_snapshots([_row("2026-10-28T01:05:00+00:00", 1.0)])
    assert list(daily) == ["2026-10-28"]


def test_hlpos_rejects_a_snapshot_at_0300_utc():
    assert au.hlpos_decision_snapshots([_row("2026-10-28T03:00:00+00:00", 1.0)]) == {}


def test_hlpos_one_period_per_day_averages_coins():
    positioning = {coin: [_row("2026-10-27T00:10:00+00:00", 0.0), _row("2026-10-28T00:10:00+00:00", 10.0)]
                   for coin in ("BTC", "ETH")}
    bars = {"BTC/USDT": [{"ts": "2026-10-28T01:00:00+00:00", "close": 100.0},
                         {"ts": "2026-10-29T01:00:00+00:00", "close": 101.0}],
            "ETH/USDT": [{"ts": "2026-10-28T01:00:00+00:00", "close": 100.0},
                         {"ts": "2026-10-29T01:00:00+00:00", "close": 99.0}]}
    periods = au.hlpos_periods(positioning, bars)
    assert len(periods) == 1
    assert periods[0].timestamp == int(datetime(2026, 10, 28, tzinfo=timezone.utc).timestamp())
    assert periods[0].gross_bps == pytest.approx(0.0)  # +100 and -100 bps averaged
    assert periods[0].gross_bps - periods[0].net_bps == pytest.approx(au.base_round_trip_cost_bps())


def test_hlpos_freeze_matches_the_frozen_script():
    spec = importlib.util.spec_from_file_location("h_hlpos_evaluate", ROOT / "scripts/research/h_hlpos_evaluate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert au.HLPOS_FREEZE_AT == module.FREEZE_AT


def test_withdrawn_units_are_not_evaluated(tmp_path):
    assert set(au.WITHDRAWN_UNITS) == {"H-XREV-4H", "H-OFLOW-1H"}
    for uid in au.WITHDRAWN_UNITS:
        with pytest.raises(KeyError):
            au.evaluate_unit(uid, data_dir=tmp_path, now=NOW)


def test_missing_panel_is_evidence_missing(tmp_path):
    out = au.evaluate_unit("H-FUND-4H", data_dir=tmp_path, now=NOW)
    assert out["verdict"] == "EVIDENCE MISSING"
    assert out["unit_id"] == "H-FUND-4H"


def test_hard_stop_after_the_deadline():
    late = datetime(2028, 2, 1, tzinfo=timezone.utc)
    trades = [PanelTrade(symbol="portfolio", timestamp=1_800_000_000 + 86400 * i, direction=1, regime="all",
                         gross_bps=1.0, net_bps=1.0, mae_bps=None) for i in range(10)]
    out = au.judge(au.AMENDED_UNITS["H-HLPOS-24H"], trades, now=late)
    assert out["verdict"] == "HARD STOP — DATA BUDGET INSUFFICIENT"


def test_frozen_lock_files_unchanged():
    for lock in ("docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json",
                 "docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json",
                 "docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json"):
        assert lock_mismatches(ROOT / lock, root=ROOT) == []
