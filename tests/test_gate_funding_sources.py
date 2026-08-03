"""Unit tests for Gate.io funding / open-interest fallback sources."""

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.funding import GateFundingSource, _gate_futures_symbol
from sigforge.layer1_data.sources.open_interest import GateOpenInterestSource


def test_gate_futures_symbol_mapping():
    assert _gate_futures_symbol("BTC/USDT") == "BTC_USDT"
    assert _gate_futures_symbol("ETH/USDT:USDT") == "ETH_USDT"
    assert _gate_futures_symbol("SOL/USDT") == "SOL_USDT"


@pytest.mark.asyncio
async def test_gate_funding_source_parses_rate(monkeypatch):
    class _FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return [{"r": "0.000029", "t": 1785715201}]

    class _FakeClient:
        def __init__(self):
            self._url = None
            self._params = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            self._url = url
            self._params = params
            return _FakeResp()

    client = _FakeClient()

    def _fake_client(*, timeout: float = 15.0):
        return client

    import sigforge.layer1_data.sources.funding as funding_mod

    monkeypatch.setattr(funding_mod, "market_data_http_client", _fake_client)
    src = GateFundingSource()
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING))
    assert result == {"funding_rate": 2.9e-05}
    assert "funding_rate" in client._url
    assert client._params == {"contract": "BTC_USDT"}


@pytest.mark.asyncio
async def test_gate_open_interest_source_parses_oi(monkeypatch):
    class _FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return [{"time": 1785724500, "open_interest": 633549808.0}]

    class _FakeClient:
        def __init__(self):
            self._url = None
            self._params = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            self._url = url
            self._params = params
            return _FakeResp()

    client = _FakeClient()

    def _fake_client(*, timeout: float = 15.0):
        return client

    import sigforge.layer1_data.sources.open_interest as oi_mod

    monkeypatch.setattr(oi_mod, "market_data_http_client", _fake_client)
    src = GateOpenInterestSource()
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.OPEN_INTEREST))
    assert result == {"open_interest": 633549808.0}
    assert "contract_stats" in client._url
    assert client._params == {"contract": "BTC_USDT", "limit": 1}


@pytest.mark.asyncio
async def test_gate_funding_source_empty_raises(monkeypatch):
    class _FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return []

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            return _FakeResp()

    def _fake_client(*, timeout: float = 15.0):
        return _FakeClient()

    import sigforge.layer1_data.sources.funding as funding_mod

    monkeypatch.setattr(funding_mod, "market_data_http_client", _fake_client)
    src = GateFundingSource()
    with pytest.raises(RuntimeError, match="gate funding empty"):
        await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING))
