from __future__ import annotations
import json
from sigforge.application.live_comparison import LiveComparisonService, LiveComparisonReport


def test_disabled_no_live_data():
    svc = LiveComparisonService(live_comparison_v0=False)
    r = svc.compare('data', backtest_win_rate=0.6, backtest_avg_return=1.0)
    assert r.live_win_rate is None and r.comparable is False


def test_enabled_no_fills_not_comparable(tmp_path):
    svc = LiveComparisonService(live_comparison_v0=True, min_samples=5)
    r = svc.compare(str(tmp_path), backtest_win_rate=0.6, backtest_avg_return=1.0)
    assert r.live_sample_count == 0 and r.comparable is False


def test_enabled_with_fills_comparable(tmp_path):
    fills = [{'pnl_pct': 1.0}, {'pnl_pct': -0.5}, {'pnl_pct': 0.8},
             {'pnl_pct': 0.3}, {'pnl_pct': 1.2}]
    log = tmp_path / 'fills.jsonl'
    log.write_text(''.join(json.dumps(f) + chr(10) for f in fills))
    svc = LiveComparisonService(live_comparison_v0=True, min_samples=5)
    r = svc.compare(str(tmp_path), backtest_win_rate=0.5, backtest_avg_return=0.5)
    assert r.live_sample_count == 5 and r.comparable is True
    assert abs(r.live_win_rate - 4/5) < 1e-9


def test_disclosure_updated(tmp_path):
    from sigforge.contracts.backtest_disclosure import BacktestDisclosure
    fills = [{'pnl_pct': 1.0}] * 5
    log = tmp_path / 'fills.jsonl'
    log.write_text(''.join(json.dumps(f) + chr(10) for f in fills))
    svc = LiveComparisonService(live_comparison_v0=True, min_samples=5)
    disc = BacktestDisclosure(assumptions=['ok'], live_gap='x', slippage_model='zero',
        funding_included=False, partial_fill_model='full', data_period='2024/2026')
    r = svc.compare(str(tmp_path), backtest_win_rate=0.5, backtest_avg_return=0.5, disclosure=disc)
    assert r.comparable is True
