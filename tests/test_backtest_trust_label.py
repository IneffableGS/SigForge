from __future__ import annotations
from sigforge.application.backtest_service import BacktestResult
from sigforge.contracts.backtest_disclosure import BacktestDisclosure


def _disc(**kw):
    base = dict(assumptions=['no slip'], live_gap='x', slippage_model='zero',
                funding_included=False, partial_fill_model='full', data_period='2024/2026')
    base.update(kw)
    return BacktestDisclosure(**base)


def test_backtest_result_carries_disclosure():
    disc = _disc(walk_forward_passed=True)
    r = BacktestResult(symbol='BTC/USDT', bars=100, signals=10, wins=6,
        win_rate=0.6, avg_return_pct=1.0, notes='test', disclosure=disc)
    assert r.disclosure is not None
    assert r.disclosure.trust_label() == 'TRUSTED'


def test_backtest_result_no_disclosure_default_none():
    r = BacktestResult(symbol='BTC/USDT', bars=100, signals=10, wins=6,
        win_rate=0.6, avg_return_pct=1.0, notes='test')
    assert r.disclosure is None
