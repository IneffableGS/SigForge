import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource


@pytest.mark.asyncio
async def test_macro_partial_when_coingecko_fails_but_fred_ok(monkeypatch):
    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *args, **kwargs):
            if "coingecko" in url:
                raise RuntimeError("429 Too Many Requests")
            if "stlouisfed" in url:
                series = kwargs.get("params", {}).get("series_id", "")
                val = "120.0" if series == "DTWEXBGS" else "4.5"
                return _Resp({"observations": [{"value": val}]})
            raise AssertionError(url)

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.fred_macro.httpx.AsyncClient",
        lambda *_a, **_k: _Client(),
    )

    out = await EnhancedMacroSource(fred_api_key="test-key").fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.MACRO)
    )
    assert out["status"] == "partial"
    assert out["dxy_index"] == 120.0
    assert out["treasury_10y_yield_pct"] == 4.5
    assert "coingecko_error" in out


@pytest.mark.asyncio
async def test_macro_fetch_failed_when_all_sources_fail(monkeypatch):
    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, *args, **kwargs):
            raise RuntimeError("network down")

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.fred_macro.httpx.AsyncClient",
        lambda *_a, **_k: _Client(),
    )

    out = await EnhancedMacroSource(fred_api_key="").fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.MACRO)
    )
    assert out["status"] == "fetch_failed"
