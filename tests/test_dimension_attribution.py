from __future__ import annotations

from sigforge.layer7_evolution.alpha.attribution import build_dimension_attribution


def _rec(symbol, pnl_pct, pnl_usdt=None, regime=""):
    payload = {"pnl_pct": pnl_pct}
    if pnl_usdt is not None:
        payload["pnl_usdt"] = pnl_usdt
    return {"symbol": symbol, "regime": regime, "payload": payload}


def test_two_symbols_wins_and_rate():
    rows = build_dimension_attribution(
        [_rec("ETH/USDT", -1.0, -10), _rec("BTC/USDT", 2.0, 20), _rec("BTC/USDT", -1.0, -5)],
        dimension="symbol",
    )
    assert [r.key for r in rows] == ["BTC/USDT", "ETH/USDT"]
    btc = rows[0]
    assert (btc.trades, btc.wins, btc.win_rate) == (2, 1, 0.5)
    assert btc.total_pnl_pct == 1.0 and btc.avg_pnl_pct == 0.5 and btc.total_pnl_usdt == 15
    assert rows[1].wins == 0 and rows[1].win_rate == 0.0


def test_missing_usdt_makes_bucket_total_none():
    rows = build_dimension_attribution([_rec("BTC/USDT", 1.0, 5), _rec("BTC/USDT", 1.0)], dimension="symbol")
    assert rows[0].total_pnl_usdt is None
    assert rows[0].total_pnl_pct == 2.0


def test_empty_regime_is_none_bucket():
    rows = build_dimension_attribution([_rec("BTC/USDT", 1.0, 1, regime="")], dimension="regime")
    assert rows[0].key == "(none)"


def test_no_numeric_pnl_excluded_not_zero():
    rows = build_dimension_attribution(
        [_rec("BTC/USDT", None), _rec("ETH/USDT", "x"), _rec("SOL/USDT", True)], dimension="symbol"
    )
    assert rows == []
