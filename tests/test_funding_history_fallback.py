"""Tests for funding/OI history fallback (Binance preferred, Gate.io fallback)."""

import pytest

from sigforge.layer1_data.sources.funding_history import (
    SOURCE_BINANCE,
    SOURCE_GATE,
    _gate_futures_symbol,
    fetch_funding_history_with_source,
    fetch_open_interest_history_with_source,
)


def test_gate_futures_symbol_mapping():
    assert _gate_futures_symbol("BTC/USDT") == "BTC_USDT"
    assert _gate_futures_symbol("ETH/USDT:USDT") == "ETH_USDT"


class _BinanceOK:
    """Mock Binance fapi endpoint that succeeds."""

    def __init__(self, rows):
        self._rows = rows

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, params=None):
        class _Resp:
            def __init__(self, rows):
                self._rows = rows

            def raise_for_status(self):
                return None

            def json(self):
                return self._rows

        return _Resp(self._rows)


class _BinanceFailThenGateOK:
    """Mock chain: Binance 451 -> Gate returns data."""

    def __init__(self, gate_rows):
        self._gate_rows = gate_rows
        self._binance_called = False
        self._gate_called = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, params=None):
        if "binance.com" in url:
            self._binance_called = True

            class _Resp451:
                def raise_for_status(self):
                    raise RuntimeError("451 geo-restricted")

            return _Resp451()

        self._gate_called = True

        class _Resp:
            def __init__(self, rows):
                self._rows = rows

            def raise_for_status(self):
                return None

            def json(self):
                return self._rows

        return _Resp(self._gate_rows)


@pytest.mark.asyncio
async def test_funding_history_binance_preferred_when_available(monkeypatch):
    rows = [
        {"fundingTime": 1785715200000, "fundingRate": "0.000100"},
        {"fundingTime": 1785686400000, "fundingRate": "0.000200"},
    ]
    fake = _BinanceOK(rows)

    def _fake_client(*, timeout=20.0):
        return fake

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.httpx.AsyncClient",
        lambda **kwargs: fake,
    )
    series, source = await fetch_funding_history_with_source("BTC/USDT", limit=10)
    assert source == SOURCE_BINANCE
    assert series[0] == (1785686400000, 0.0002)
    assert series[1] == (1785715200000, 0.0001)


@pytest.mark.asyncio
async def test_funding_history_falls_back_to_gate_on_binance_fail(monkeypatch):
    gate_rows = [
        {"r": "0.000029", "t": 1785715201},
        {"r": "0.000047", "t": 1785686401},
    ]
    fake = _BinanceFailThenGateOK(gate_rows)

    def _fake_client(*, timeout=20.0):
        return fake

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.httpx.AsyncClient",
        lambda **kwargs: fake,
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.market_data_http_client",
        _fake_client,
    )
    series, source = await fetch_funding_history_with_source("BTC/USDT", limit=10)
    assert source == SOURCE_GATE
    # Gate timestamps are seconds -> must be converted to ms.
    assert series[0][0] == 1785686401000
    assert series[0][1] == 0.000047
    assert series[1][0] == 1785715201000
    assert series[1][1] == 0.000029
    assert fake._binance_called
    assert fake._gate_called


@pytest.mark.asyncio
async def test_oi_history_falls_back_to_gate_with_interval(monkeypatch):
    gate_rows = [
        {"time": 1785711600, "open_interest": 640988040.0},
        {"time": 1785708000, "open_interest": 641500000.0},
    ]
    fake = _BinanceFailThenGateOK(gate_rows)

    def _fake_client(*, timeout=20.0):
        return fake

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.httpx.AsyncClient",
        lambda **kwargs: fake,
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.market_data_http_client",
        _fake_client,
    )
    series, source = await fetch_open_interest_history_with_source(
        "BTC/USDT", period="1h", limit=10
    )
    assert source == SOURCE_GATE
    assert series[0][0] == 1785708000000
    assert series[0][1] == 641500000.0


@pytest.mark.asyncio
async def test_history_raises_when_both_venues_fail(monkeypatch):
    class _BothFail:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            class _Resp451:
                def raise_for_status(self):
                    raise RuntimeError("451 geo-restricted")

            return _Resp451()

    fake = _BothFail()

    def _fake_client(*, timeout=20.0):
        return fake

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.httpx.AsyncClient",
        lambda **kwargs: fake,
    )
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.funding_history.market_data_http_client",
        _fake_client,
    )
    with pytest.raises(RuntimeError, match="funding history unavailable"):
        await fetch_funding_history_with_source("BTC/USDT", limit=10)
