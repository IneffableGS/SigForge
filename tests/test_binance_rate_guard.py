"""The /api bridge's shared Binance guard (2026-11-09: the IP was banned with HTTP 418 while every open
tab kept polling). Offline: the upstream fetch and the signed transport are replaced."""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import sigforge.api.binance_account_readonly as acct
import sigforge.api.frontend_bridge as bridge
from sigforge.api.binance_rate_guard import BinanceRateLimited, RateGuard, TtlCache
from sigforge.application.binance_funding_income import BinanceCredentials

BAN_BODY = ('{"code":-1003,"msg":"Way too many requests; IP(198.51.100.1) banned until 1794197988018. '
            'Please use the websocket for live updates to avoid bans."}')


def test_a_418_holds_requests_until_the_time_binance_named():
    now = [1794190000.0]
    guard = RateGuard(clock=lambda: now[0])
    guard.check()
    guard.note(418, BAN_BODY)
    assert guard.blocked_until == pytest.approx(1794197988.018)
    with pytest.raises(BinanceRateLimited, match="RATE_LIMITED until 2026-11-09T04:19:48"):
        guard.check()
    now[0] = 1794197989.0
    guard.check()  # the ban is over


def test_a_429_holds_for_retry_after_else_a_minute_and_other_replies_change_nothing():
    guard = RateGuard(clock=lambda: 1000.0)
    guard.note(200, "ok")
    guard.note(500, "boom")
    assert not guard.blocked()
    guard.note(429, "too many", retry_after="30")
    assert guard.blocked_until == 1030.0
    guard.note(429, "too many")  # an earlier end never shortens the hold
    assert guard.blocked_until == 1060.0


def test_the_cache_sends_one_request_for_concurrent_callers_and_none_within_its_ttl():
    now = [0.0]
    cache = TtlCache(clock=lambda: now[0])
    calls = []

    async def fetch():
        calls.append(1)
        await asyncio.sleep(0)
        return len(calls)

    async def scenario():
        first = await asyncio.gather(*(cache.get("k", 5.0, fetch) for _ in range(4)))
        now[0] = 4.9
        cached = await cache.get("k", 5.0, fetch)
        now[0] = 5.1
        fresh = await cache.get("k", 5.0, fetch)
        return first, cached, fresh

    assert asyncio.run(scenario()) == ([1, 1, 1, 1], 1, 2)


def test_the_cache_does_not_keep_failures():
    cache = TtlCache(clock=lambda: 0.0)
    attempts = []

    async def fetch():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("down")
        return "up"

    async def scenario():
        with pytest.raises(RuntimeError):
            await cache.get("k", 5.0, fetch)
        return await cache.get("k", 5.0, fetch)

    assert asyncio.run(scenario()) == "up"


# ------------------------------------------------------------------------------------------- the bridge


@pytest.fixture(autouse=True)
def _fresh_guard():
    bridge.RATE_GUARD.reset()
    bridge._FAPI_CACHE.clear()
    bridge._ACCOUNT_CACHE.clear()
    yield
    bridge.RATE_GUARD.reset()
    bridge._FAPI_CACHE.clear()
    bridge._ACCOUNT_CACHE.clear()


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(bridge.router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    return TestClient(app)


def test_tickers_polled_by_several_tabs_reach_binance_once_per_ttl(client, monkeypatch):
    upstream = []

    async def fetch(path, params=None):
        upstream.append(path)
        if path == "/fapi/v1/ticker/24hr":
            return [{"symbol": "BTCUSDT", "lastPrice": "100000"}]
        return [{"symbol": "BTCUSDT", "markPrice": "100010", "indexPrice": "100005"}]

    monkeypatch.setattr(bridge, "_fapi_fetch", fetch)
    for _ in range(3):
        assert "BTCUSDT" in client.get("/api/binance/tickers?symbols=BTCUSDT").json()["tickers"]
    assert sorted(upstream) == ["/fapi/v1/premiumIndex", "/fapi/v1/ticker/24hr"]


def test_nothing_is_sent_to_binance_while_the_ip_is_banned(client, monkeypatch):
    class Http:
        calls = 0

        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            Http.calls += 1
            import httpx

            return httpx.Response(418, text=BAN_BODY, request=httpx.Request("GET", url))

    import sigforge.layer1_data.http_client as http_client

    monkeypatch.setattr(http_client, "market_data_http_client", Http)
    first = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=2").json()
    second = client.get("/api/binance/klines?symbol=ETHUSDT&interval=1h&limit=2").json()
    assert Http.calls == 1
    assert first["source"] == second["source"] == "binance-fapi:error"
    assert "RATE_LIMITED until" in second["error"]


def _flaky_http(failures: int):
    """A market-data client whose first ``failures`` requests drop the connection (no message, as behind
    the local proxy on 2026-11-10), then answers one 1h bar."""
    import httpx

    class Http:
        calls = 0

        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            Http.calls += 1
            if Http.calls <= failures:
                raise httpx.ConnectError("")
            row = [1_700_000_000_000, "1", "2", "0.5", "1.5", "10", 1_700_003_599_999, "0", 0, "0", "0", "0"]
            return httpx.Response(200, json=[row], request=httpx.Request("GET", url))

    return Http


def test_a_dropped_connection_is_retried_once(client, monkeypatch):
    import sigforge.layer1_data.http_client as http_client

    Http = _flaky_http(failures=1)
    monkeypatch.setattr(http_client, "market_data_http_client", Http)
    monkeypatch.setattr(bridge, "FAPI_RETRY_DELAYS_S", (0.0,))
    body = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=2").json()
    assert Http.calls == 2
    assert [k["close"] for k in body["klines"]] == [1.5]


def test_a_connection_that_keeps_dropping_is_reported_after_one_retry(client, monkeypatch):
    import sigforge.layer1_data.http_client as http_client

    Http = _flaky_http(failures=5)
    monkeypatch.setattr(http_client, "market_data_http_client", Http)
    monkeypatch.setattr(bridge, "FAPI_RETRY_DELAYS_S", (0.0,))
    body = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=2").json()
    assert Http.calls == 2
    assert body["klines"] == [] and body["detail"] == "ConnectError"


def test_closed_history_pages_are_reused_long_after_the_live_ttl(client, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(bridge, "_FAPI_CACHE", TtlCache(clock=lambda: now[0]))
    upstream = []

    async def fetch(path, params=None):
        upstream.append(params.get("endTime"))
        return [[1_600_000_000_000, "1", "2", "0.5", "1.5", "10", 1_600_003_599_999, "0", 0, "0", "0", "0"]]

    monkeypatch.setattr(bridge, "_fapi_fetch", fetch)
    history = "/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=1500&endTime=1600003599999"
    latest = "/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=3"
    for _ in range(2):
        assert client.get(history).json()["klines"]
        assert client.get(latest).json()["klines"]
        now[0] += 60.0  # well past the 5 s live TTL, well within the history TTL
    assert upstream == [1_600_003_599_999, None, None]


def test_the_signed_account_read_is_shared_and_stops_after_a_ban(client, monkeypatch):
    creds = BinanceCredentials(api_key="AbCdEf0123456789ZyXwVu", api_secret="secret")
    monkeypatch.setattr(bridge, "_resolve_account_credentials", lambda: creds)
    # A fixed clock before the ban's end (BAN_BODY: 1794197988018 ms); the wall clock passed it on 2026-11-09.
    monkeypatch.setattr(bridge.RATE_GUARD, "_clock", lambda: 1_794_190_000.0)
    signed = []

    def venue(url, headers, timeout_s):
        signed.append(url)
        return 418, BAN_BODY

    monkeypatch.setattr(acct, "_http_get_transport", venue)
    first = client.get("/api/binance/account").json()["account"]
    assert first["authenticated"] is False and first["reason"].endswith("http_418")
    assert len(signed) == 1 and bridge.RATE_GUARD.blocked()

    bridge._ACCOUNT_CACHE.clear()  # past the cache: the guard alone keeps the request back
    held = client.get("/api/binance/account").json()["account"]
    assert len(signed) == 1
    assert held["reason"] == "RATE_LIMIT:local_hold" and held["rateLimitedUntil"] == "2026-11-09T04:19:48+00:00"
    assert held["authenticated"] is False and held["totalWalletBalance"] is None


def test_a_successful_account_read_is_reused_within_its_ttl(client, monkeypatch):
    creds = BinanceCredentials(api_key="AbCdEf0123456789ZyXwVu", api_secret="secret")
    monkeypatch.setattr(bridge, "_resolve_account_credentials", lambda: creds)
    signed = []
    routes = {"/fapi/v2/account": {"totalWalletBalance": "10", "positions": []},
              "/fapi/v1/positionSide/dual": {"dualSidePosition": False}, "/fapi/v2/positionRisk": []}

    def venue(url, headers, timeout_s):
        from urllib.parse import urlsplit

        signed.append(url)
        return 200, json.dumps(routes[urlsplit(url).path])

    monkeypatch.setattr(acct, "_http_get_transport", venue)
    for _ in range(3):
        assert client.get("/api/binance/account").json()["account"]["authenticated"] is True
    assert len(signed) == 3  # one read: account, position mode, position risk
