"""Read-only Binance account + test-connection on the /api bridge (offline).

Credentials, the signed transport and the public ping are monkeypatched: no
network, and the real environment's BINANCE_API_KEY is never read.
"""

from __future__ import annotations

import io
import json
import urllib.request

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import sigforge.api.binance_account_readonly as acct
import sigforge.api.frontend_bridge as bridge
from sigforge.api.app import create_app
from sigforge.application.binance_funding_income import (
    ERROR_FORBIDDEN_ENDPOINT,
    BinanceCredentials,
    BinanceIncomeError,
)
from sigforge.application.factory import build_paper_app
from sigforge.application.futures_preflight import (
    FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS,
    FuturesReadOnlyAccountClient,
)

API_KEY = "k"
FAKE_KEY = "AbCdEf0123456789ZyXwVu"
FAKE_SECRET = "s3cr3t-value-never-rendered"
CREDS = BinanceCredentials(api_key=FAKE_KEY, api_secret=FAKE_SECRET)

ACCOUNT_FIELDS = {
    "connected", "authenticated", "totalWalletBalance", "availableBalance",
    "totalMarginBalance", "totalUnrealizedProfit", "canTrade", "positions", "serverTime",
    "outboundIp", "exactRejectedIp", "allDetectedIps", "apiKeyMasked", "hasApiKey",
    "positionMode", "dualSidePosition",
}
POSITION_FIELDS = {
    "symbol", "positionAmt", "entryPrice", "markPrice", "unrealizedProfit",
    "liquidationPrice", "leverage", "marginType", "isolatedMargin",
}

ACCOUNT_PAYLOAD = {
    "totalWalletBalance": "1234.50",
    "availableBalance": "1000.25",
    "totalMarginBalance": "1240.00",
    "totalUnrealizedProfit": "5.50",
    "canTrade": True,
    "positions": [
        {"symbol": "BTCUSDT", "positionAmt": "0.010", "entryPrice": "100000", "unrealizedProfit": "5.5",
         "leverage": "5", "isolated": False, "isolatedMargin": "0", "positionSide": "LONG"},
        {"symbol": "ETHUSDT", "positionAmt": "0", "entryPrice": "0", "unrealizedProfit": "0",
         "leverage": "10", "isolated": True, "isolatedMargin": "0", "positionSide": "LONG"},
    ],
}
POSITION_RISK = [
    {"symbol": "BTCUSDT", "positionAmt": "0.010", "entryPrice": "100000", "markPrice": "100550",
     "unRealizedProfit": "5.5", "liquidationPrice": "81000", "leverage": "5",
     "marginType": "cross", "isolatedMargin": "0", "positionSide": "LONG"},
    {"symbol": "ETHUSDT", "positionAmt": "0", "entryPrice": "0", "markPrice": "4000",
     "unRealizedProfit": "0", "liquidationPrice": "0", "leverage": "10",
     "marginType": "isolated", "isolatedMargin": "0", "positionSide": "SHORT"},
]
OK_ROUTES = {
    "/fapi/v2/account": (200, ACCOUNT_PAYLOAD),
    "/fapi/v1/positionSide/dual": (200, {"dualSidePosition": True}),
    "/fapi/v2/positionRisk": (200, POSITION_RISK),
}
REJECTED = (401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action, request ip: 203.0.113.7"})


class FakeVenue:
    """Stands in for the socket layer of the GET-only transport."""

    def __init__(self, routes):
        self.routes = routes
        self.urls: list[str] = []
        self.headers: list[dict] = []

    def __call__(self, url, headers, timeout_s):
        from urllib.parse import urlsplit

        self.urls.append(url)
        self.headers.append(dict(headers))
        path = urlsplit(url).path
        if path not in self.routes:
            raise AssertionError(f"unexpected signed path {path}")
        result = self.routes[path]
        if isinstance(result, Exception):
            raise result
        status, body = result
        return status, json.dumps(body)


@pytest.fixture(autouse=True)
def _fresh_bridge_guard():
    """The account read is cached for every tab and held during a Binance ban: none of it crosses tests."""
    bridge.RATE_GUARD.reset()
    bridge._ACCOUNT_CACHE.clear()
    bridge._FAPI_CACHE.clear()
    yield
    bridge.RATE_GUARD.reset()
    bridge._ACCOUNT_CACHE.clear()
    bridge._FAPI_CACHE.clear()


@pytest.fixture
def venue(monkeypatch):
    fake = FakeVenue(dict(OK_ROUTES))
    monkeypatch.setattr(acct, "_http_get_transport", fake)
    return fake


@pytest.fixture
def creds(monkeypatch):
    holder = {"value": CREDS}
    monkeypatch.setattr(bridge, "_resolve_account_credentials", lambda: holder["value"])
    return holder


@pytest.fixture
def ping(monkeypatch):
    calls: list[str] = []

    async def fake_fapi_get(path, params=None):
        calls.append(path)
        assert path == "/fapi/v1/ping"
        return {}

    async def fake_ip():
        return "198.51.100.9"

    monkeypatch.setattr(bridge, "_fapi_get", fake_fapi_get)
    monkeypatch.setattr(bridge, "_detect_outbound_ip", fake_ip)
    return calls


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(bridge.router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    return TestClient(app)


def _no_secret_leak(body: dict) -> None:
    text = json.dumps(body)
    assert FAKE_SECRET not in text
    assert FAKE_KEY[:6] not in text and FAKE_KEY[-4:] not in text


# --- /binance/account ------------------------------------------------------------


def test_account_without_credentials_is_unauthenticated_never_fake_balance(client, creds, venue):
    creds["value"] = None
    body = client.get("/api/binance/account").json()
    account = body["account"]
    assert ACCOUNT_FIELDS <= set(account)
    assert account["connected"] is False and account["authenticated"] is False
    assert account["reason"] == "CREDENTIALS_NOT_CONFIGURED"
    assert account["totalWalletBalance"] is None and account["availableBalance"] is None
    assert account["positions"] == [] and account["canTrade"] is False
    assert account["hasApiKey"] is False and account["authError"]["message"]
    assert account["outboundIp"] is None and account["allDetectedIps"] == []
    assert venue.urls == []  # nothing was called


def test_account_authenticated_read_only_snapshot(client, creds, venue):
    account = client.get("/api/binance/account").json()["account"]
    assert account["connected"] is True and account["authenticated"] is True
    assert account["totalWalletBalance"] == 1234.5 and account["availableBalance"] == 1000.25
    assert account["totalMarginBalance"] == 1240.0 and account["totalUnrealizedProfit"] == 5.5
    assert account["canTrade"] is True
    assert account["positionMode"] == "HEDGE" and account["dualSidePosition"] is True
    assert account["positionsSource"] == "positionRisk"
    assert len(account["positions"]) == 1  # zero-size rows are dropped
    pos = account["positions"][0]
    assert POSITION_FIELDS <= set(pos)
    assert pos["markPrice"] == 100550.0 and pos["liquidationPrice"] == 81000.0
    assert pos["marginType"] == "CROSS" and pos["leverage"] == 5 and pos["unrealizedProfit"] == 5.5
    assert account["apiKeyMasked"] == f"sha256:{CREDS.fingerprint}"
    assert account["environment"] == "mainnet" and account["readOnly"] is True
    _no_secret_leak(account)
    paths = sorted({u.split("?")[0].replace("https://fapi.binance.com", "") for u in venue.urls})
    assert paths == sorted(FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS)
    assert all("signature=" in u for u in venue.urls)


def test_account_falls_back_to_account_rows_without_inventing_prices(client, creds, venue):
    venue.routes["/fapi/v2/positionRisk"] = BinanceIncomeError("SERVER_ERROR", "http 500")
    venue.routes["/fapi/v1/positionSide/dual"] = (400, {"code": -1000, "msg": "x"})
    account = client.get("/api/binance/account").json()["account"]
    assert account["authenticated"] is True
    assert account["positionsSource"] == "account"
    assert account["positionMode"] is None and account["dualSidePosition"] is None
    pos = account["positions"][0]
    assert pos["markPrice"] is None and pos["liquidationPrice"] is None


def test_account_rejected_key_reports_binance_code_and_ip(client, creds, venue):
    venue.routes["/fapi/v2/account"] = REJECTED
    account = client.get("/api/binance/account").json()["account"]
    assert account["connected"] is True and account["authenticated"] is False
    assert account["authError"]["code"] == -2015
    assert account["exactRejectedIp"] == account["outboundIp"] == "203.0.113.7"
    assert account["authError"]["exactRejectedIp"] == "203.0.113.7"
    assert account["totalWalletBalance"] is None and account["positions"] == []
    assert account["reason"].startswith("AUTH_ERROR")
    _no_secret_leak(account)


def test_account_network_failure_never_raises(client, creds, venue):
    venue.routes["/fapi/v2/account"] = OSError("unreachable")
    resp = client.get("/api/binance/account")
    assert resp.status_code == 200
    account = resp.json()["account"]
    assert account["connected"] is False and account["authenticated"] is False
    assert account["reason"] == "NETWORK_ERROR"


def test_bridge_only_calls_read_only_client_methods(client, creds, venue, ping, monkeypatch):
    used: list[str] = []

    class Spy:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            used.append(name)
            return getattr(self._inner, name)

    real_factory = acct.build_account_client
    monkeypatch.setattr(bridge, "_account_client", lambda c, t: Spy(real_factory(c, t)))
    client.get("/api/binance/account")
    assert set(used) == set(acct.READ_ONLY_ACCOUNT_METHODS)
    used.clear()
    client.get("/api/binance/test-connection?detectIp=false")
    assert used == ["fetch_account"]


def test_read_only_client_is_get_only_and_allowlisted(monkeypatch):
    seen: list[urllib.request.Request] = []

    class Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        seen.append(request)
        return Resp(json.dumps({"dualSidePosition": False}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    transport = acct.RecordingTransport()
    client = acct.build_account_client(CREDS, transport)
    assert isinstance(client, FuturesReadOnlyAccountClient)
    assert client.fetch_position_mode() is False
    assert [r.get_method() for r in seen] == ["GET"]
    assert transport.paths == ["/fapi/v1/positionSide/dual"]
    for forbidden in ("/fapi/v1/order", "/fapi/v1/leverage", "/fapi/v1/positionSide/dual/set", "/fapi/v1/marginType"):
        with pytest.raises(BinanceIncomeError) as err:
            client._signed_get(forbidden, {})
        assert err.value.kind == ERROR_FORBIDDEN_ENDPOINT
    assert len(seen) == 1  # forbidden paths never reached the socket


# --- /binance/test-connection ---------------------------------------------------


def test_test_connection_without_credentials(client, creds, venue, ping):
    creds["value"] = None
    body = client.get("/api/binance/test-connection").json()
    assert body["ping"] is True and isinstance(body["pingLatencyMs"], int)
    assert body["detectedIp"] == "198.51.100.9"
    assert body["futuresStatus"] == {"ok": False, "code": None, "message": "credentials not configured", "probed": False}
    assert body["spotStatus"]["ok"] is False and body["spotStatus"]["probed"] is False
    assert body["diagnosis"] == "未配置 API Key 与 Secret"
    assert body["connected"] is True and body["latencyMs"] == body["pingLatencyMs"]  # legacy fields
    assert venue.urls == [] and ping == ["/fapi/v1/ping"]


def test_test_connection_signed_probe_ok_and_rejected(client, creds, venue, ping):
    ok = client.get("/api/binance/test-connection?detectIp=false").json()
    assert ok["futuresStatus"]["ok"] is True and ok["detectedIp"] is None
    assert [u.split("?")[0] for u in venue.urls] == ["https://fapi.binance.com/fapi/v2/account"]

    venue.routes["/fapi/v2/account"] = REJECTED
    bad = client.get("/api/binance/test-connection").json()
    assert bad["futuresStatus"]["ok"] is False and bad["futuresStatus"]["code"] == -2015
    assert bad["rejectedIp"] == "203.0.113.7"
    assert "-2015" in bad["diagnosis"] and "203.0.113.7" in bad["diagnosis"]
    _no_secret_leak(bad)


def test_test_connection_ping_failure_is_reported(client, creds, venue, monkeypatch):
    async def down(path, params=None):
        raise RuntimeError("no route")

    async def no_ip():
        return None

    monkeypatch.setattr(bridge, "_fapi_get", down)
    monkeypatch.setattr(bridge, "_detect_outbound_ip", no_ip)
    body = client.get("/api/binance/test-connection").json()
    assert body["ping"] is False and body["pingLatencyMs"] is None
    assert body["connected"] is False and "no route" in body["detail"]


# --- auth: sensitive reads need the API key ------------------------------------


@pytest.fixture
def app(tmp_path, creds, venue, ping):
    creds["value"] = None
    return create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True), api_key=API_KEY)


@pytest.mark.parametrize("path", ["/api/binance/account", "/api/binance/test-connection"])
def test_sensitive_reads_require_api_key(app, path):
    assert TestClient(app).get(path).status_code == 401
    assert TestClient(app).get(path + "/").status_code == 401
    assert TestClient(app, headers={"X-API-Key": "wrong"}).get(path).status_code == 401
    resp = TestClient(app, headers={"X-API-Key": API_KEY}).get(path)
    assert resp.status_code == 200
    bearer = TestClient(app, headers={"Authorization": f"Bearer {API_KEY}"}).get(path)
    assert bearer.status_code == 200


def test_other_bridge_reads_stay_public_and_order_stays_refused(app):
    anon = TestClient(app)
    assert anon.get("/api/binance/leverage-brackets?symbol=BTCUSDT").status_code == 200
    assert anon.get("/api/health").status_code == 200
    assert anon.post("/api/binance/order", json={}).status_code == 401
    keyed = TestClient(app, headers={"X-API-Key": API_KEY})
    refused = keyed.post("/api/binance/order", json={"symbol": "BTCUSDT", "side": "BUY", "quantity": 1})
    assert refused.status_code == 403


def test_no_credential_or_leverage_write_routes_exist(app):
    keyed = TestClient(app, headers={"X-API-Key": API_KEY})
    assert keyed.post("/api/binance/credentials", json={"apiKey": "a", "apiSecret": "b"}).status_code in (404, 405)
    binance_paths = {p for p in app.openapi()["paths"] if p.startswith("/api/binance")}
    assert not any("credentials" in p for p in binance_paths)
    assert {p for p in binance_paths if "leverage" in p} == {"/api/binance/leverage-brackets"}
