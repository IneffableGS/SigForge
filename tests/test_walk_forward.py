from __future__ import annotations
from sigforge.application.walk_forward import WalkForwardService, WalkForwardReport


def _bars(n: int) -> list[dict]:
    import math
    return [{'open': 100+i, 'high': 101+i, 'low': 99+i,
             'close': 100.0+i+math.sin(i)*2, 'volume': 1000.0}
            for i in range(n)]


def test_empty_bars_not_passed():
    r = WalkForwardService().run([], symbol='BTC/USDT', train_size=100, test_size=50, step=25)
    assert isinstance(r, WalkForwardReport)
    assert r.passed is False
    assert r.windows == []


def test_insufficient_bars_no_windows():
    r = WalkForwardService().run(_bars(100), train_size=100, test_size=50, step=25)
    assert r.windows == []
    assert r.passed is False


def test_enough_bars_creates_windows():
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60)
    assert len(r.windows) >= 1
    assert 0.0 <= r.mean_win_rate <= 1.0
    assert r.std_win_rate >= 0.0


def test_disclosure_updated_with_passed():
    from sigforge.contracts.backtest_disclosure import BacktestDisclosure
    disc = BacktestDisclosure(assumptions=['no slip'], live_gap='x',
        slippage_model='zero', funding_included=False,
        partial_fill_model='full', data_period='2024/2026')
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60,
        disclosure=disc)
    assert r.disclosure is not None
    assert r.disclosure.walk_forward_passed == r.passed


def test_to_report_has_required_keys():
    r = WalkForwardService().run(_bars(300), train_size=100, test_size=80, step=60)
    rep = r.to_report()
    for k in ['symbol', 'windows', 'mean_win_rate', 'std_win_rate', 'passed']:
        assert k in rep, f'missing key: {k}'


from sigforge.layer2_forecast.walkforward import WalkForwardResult


def test_walkforward_result_new_fields_default_none():
    # backward-compat: old construction without new fields defaults to None
    r = WalkForwardResult(
        symbol="BTCUSDT",
        horizon=12,
        evaluated=0,
        direction_correct=0,
        direction_accuracy=None,
        mae_return_pct=0.0,
    )
    assert r.sharpe is None
    assert r.max_dd is None
    assert r.calmar is None
