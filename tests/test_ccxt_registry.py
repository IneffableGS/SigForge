import asyncio

import pytest

from sigforge.core.config.settings import EnvSettings, SigForgeSettings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.registry import register_ccxt_sources


class _MockSpot:
    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=100):
        _ = (symbol, timeframe, since, limit)
        return [[1_700_000_000_000, 100.0, 105.0, 99.0, 103.0, 12.0]]


class _MockFuture:
    def fetch_funding_rate(self, symbol):
        _ = symbol
        return {"fundingRate": 0.00025}

    def fetch_open_interest(self, symbol):
        _ = symbol
        return {"openInterestAmount": 500000.0}


@pytest.mark.asyncio
async def test_register_ccxt_sources_fetches_snapshot(monkeypatch):
    hub = MarketDataHub()
    env = EnvSettings(api_key="key", api_secret="secret", testnet=True)
    settings = SigForgeSettings(testnet=True)
    # DerivativesStackSource autostarts a real Binance liquidation WS feed. Isolate
    # this unit test from the network so it is deterministic in sandboxed/offline CI.
    dp = settings.data_providers.model_copy(deep=True)
    dp.derivatives_extra_enabled = False
    dp.liquidation_feed = dp.liquidation_feed.model_copy(
        update={"binance_ws_enabled": False, "ws_autostart": False}
    )
    settings = settings.model_copy(update={"data_providers": dp})
    # Hermeticity: earlier tests may leak non-daemon threads into the shared
    # default asyncio executor (paper-app builds), which can delay
    # ``asyncio.to_thread`` submissions past the source timeout and make this
    # wiring test fall back to the real network. Run the mocked source
    # synchronously in the loop instead: the mock is instant and the test only
    # verifies source wiring + snapshot assembly, not executor scheduling.
    async def _sync_to_thread(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", _sync_to_thread)
    register_ccxt_sources(hub, env, settings, spot_client=_MockSpot(), future_client=_MockFuture())

    snapshot = await hub.get_snapshot(SnapshotQuery(symbol="BTC/USDT"), publish=False)
    assert len(snapshot.ohlcv) == 1
    assert snapshot.funding_rate == 0.00025
    assert snapshot.open_interest == 500000.0
    assert snapshot.fear_greed_index is not None
