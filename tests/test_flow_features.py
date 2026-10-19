from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.flow_features import extract_flow_features


def test_flow_features_absent_is_unavailable():
    feats = extract_flow_features(MarketSnapshot(symbol="BTC/USDT"))
    assert feats.flow_available is False
    assert feats.whale_imbalance == 0.0


def test_flow_features_extracts_whale_and_taker():
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        orderflow={
            "source": "binance_futures_aggtrades",
            "cvd": 2.0,
            "taker_buy_notional": 150_000.0,
            "taker_sell_notional": 50_000.0,
            "whale_trade_count": 1,
            "whale_buy_notional": 120_000.0,
            "whale_sell_notional": 0.0,
            "whale_imbalance": 1.0,
        },
    )
    feats = extract_flow_features(snapshot)
    assert feats.flow_available is True
    assert feats.taker_imbalance == 0.5
    assert feats.whale_buy_usd == 120_000.0
    assert feats.whale_imbalance == 1.0
