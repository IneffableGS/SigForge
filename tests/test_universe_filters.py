from sigforge.core.config.settings import UniverseFilterSettings
from sigforge.layer0_universe.filters import apply_universe_filters, is_leverage_token


def test_is_leverage_token():
    assert is_leverage_token("BTCUP/USDT")
    assert is_leverage_token("ETHBULL/USDT")
    assert not is_leverage_token("BTC/USDT")


def test_apply_universe_filters_volume_and_exclude():
    filters = UniverseFilterSettings(
        min_volume_24h_usdt=1_000_000,
        exclude_symbols=["USDC/USDT"],
        exclude_leverage_tokens=True,
        max_symbols=2,
    )
    symbols = ["BTC/USDT", "ETH/USDT", "USDC/USDT", "BTCUP/USDT", "SOL/USDT"]
    volumes = {
        "BTC/USDT": 5_000_000_000,
        "ETH/USDT": 2_000_000_000,
        "USDC/USDT": 9_000_000_000,
        "BTCUP/USDT": 50_000_000,
        "SOL/USDT": 800_000,
    }
    out = apply_universe_filters(symbols, filters=filters, volumes=volumes)
    assert out == ["BTC/USDT", "ETH/USDT"]
