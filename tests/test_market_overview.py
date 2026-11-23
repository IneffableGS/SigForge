"""Market overview projections and the /api/market/* bridge (no network: venue fetches are stubbed)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_market
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer1_data import market_overview as mo

NOW = int(datetime(2026, 11, 10, 7, 0, tzinfo=timezone.utc).timestamp() * 1000)
HOUR = 3_600_000


def _opt(name: str, oi: float, index: float = 75_000.0, volume: float = 0.0) -> dict:
    return {"instrument_name": name, "open_interest": oi, "estimated_delivery_price": index, "volume": volume}


# --- options --------------------------------------------------------------------------------------


def test_parse_option_instrument():
    assert mo.parse_option_instrument("BTC-25DEC26-104000-C") == ("BTC", date(2026, 12, 25), 104000.0, "C")
    assert mo.parse_option_instrument("XRP_USDC-27NOV26-0d5-P") == ("XRP_USDC", date(2026, 11, 27), 0.5, "P")
    assert mo.parse_option_instrument("BTC-PERPETUAL") is None
    assert mo.parse_option_instrument("BTC-32FOO26-1-C") is None


def test_max_pain_minimizes_the_payout_to_holders():
    # calls at 70k and puts at 80k: settling anywhere in [70k, 80k] pays least; 75k pays 5k*10 + 5k*10.
    strikes = {70_000.0: (10.0, 0.0), 75_000.0: (0.0, 0.0), 80_000.0: (0.0, 10.0)}
    assert mo.max_pain(strikes) == 70_000.0  # ties keep the lowest strike (pay 100k at 70k, 75k, 80k)
    skew = {70_000.0: (1.0, 0.0), 75_000.0: (0.0, 0.0), 80_000.0: (0.0, 30.0)}
    assert mo.max_pain(skew) == 80_000.0
    assert mo.max_pain({}) is None
    assert mo.max_pain({1.0: (0.0, 0.0)}) is None


def test_summarize_options_groups_by_expiry_and_skips_expired():
    rows = [
        _opt("BTC-11NOV26-75000-C", 100, volume=5),
        _opt("BTC-11NOV26-75000-P", 150, volume=10),
        _opt("BTC-11NOV26-80000-C", 50),
        _opt("BTC-25DEC26-100000-C", 200),
        _opt("BTC-10NOV26-74000-C", 999),  # expired at 08:00 UTC today? no: NOW is 07:00 -> still live
        _opt("BTC-09NOV26-74000-C", 999),  # expired yesterday
        _opt("ETH-11NOV26-2000-C", 5),  # another currency
        {"instrument_name": "BTC-PERPETUAL", "open_interest": 1},
    ]
    s = mo.summarize_options(rows, currency="BTC", now_ms=NOW)
    assert [e["expiry"] for e in s["expiries"]] == ["2026-11-10", "2026-11-11", "2026-12-25"]
    nov11 = s["expiries"][1]
    assert nov11["call_oi"] == 150 and nov11["put_oi"] == 150 and nov11["put_call_ratio"] == 1.0
    assert nov11["oi_usd"] == 300 * 75_000
    assert [k["strike"] for k in nov11["strikes"]] == [75_000.0, 80_000.0]
    assert nov11["days_to_expiry"] == pytest.approx(25 / 24, abs=0.01)
    assert s["call_oi"] == 999 + 150 + 200 and s["put_oi"] == 150
    assert s["put_call_volume_ratio"] == 2.0
    assert s["index_price"] == 75_000.0


def test_futures_parsers_and_ratio():
    assert mo.binance_um_oi_usd([{"sumOpenInterestValue": "7390399311.15"}]) == pytest.approx(7_390_399_311.15)
    assert mo.binance_cm_oi_usd({"openInterest": "14944666"}, currency="BTC") == 1_494_466_600.0
    assert mo.bybit_oi_usd({"result": {"list": [{"openInterestValue": "5088751416.65"}]}}) == pytest.approx(5.08875e9, rel=1e-4)
    assert mo.okx_oi_usd({"data": [{"oiUsd": "2617624803.45"}]}) == pytest.approx(2.6176e9, rel=1e-4)
    assert mo.deribit_futures_oi_usd([{"open_interest": 100, "quote_currency": "USD"},
                                      {"open_interest": 7, "quote_currency": "USDC"}]) == 100
    assert mo.bybit_oi_usd({}) is None and mo.okx_oi_usd(None) is None
    r = mo.options_futures_ratio(25.0, [{"venue": "a", "oi_usd": 10.0}, {"venue": "b", "oi_usd": None}])
    assert r == {"options_oi_usd": 25.0, "futures_oi_usd": 10.0, "ratio": 2.5,
                 "venues": [{"venue": "a", "oi_usd": 10.0}, {"venue": "b", "oi_usd": None}], "missing_venues": ["b"]}
    assert mo.options_futures_ratio(None, [])["ratio"] is None


# --- heatmap / ratios / fear-greed ----------------------------------------------------------------


def test_heatmap_keeps_live_usdt_perpetuals_by_volume():
    tickers = [
        {"symbol": "BTCUSDT", "quoteVolume": "100", "priceChangePercent": "1.5", "lastPrice": "75000", "closeTime": NOW},
        {"symbol": "ETHUSDT", "quoteVolume": "300", "priceChangePercent": "-2", "lastPrice": "2100", "closeTime": NOW},
        {"symbol": "BTCUSDT_261225", "quoteVolume": "999", "closeTime": NOW},
        {"symbol": "OLDUSDT", "quoteVolume": "999", "closeTime": NOW - 2 * HOUR},
        {"symbol": "BTCUSDC", "quoteVolume": "999", "closeTime": NOW},
    ]
    tiles = mo.heatmap_tiles(tickers, limit=10, now_ms=NOW)
    assert [t["symbol"] for t in tiles] == ["ETHUSDT", "BTCUSDT"]
    assert tiles[0] == {"symbol": "ETHUSDT", "base": "ETH", "last_price": 2100.0, "change_pct": -2.0, "quote_volume": 300.0}
    assert len(mo.heatmap_tiles(tickers, limit=1, now_ms=NOW)) == 1


def test_ratio_and_fear_greed_series_are_oldest_first():
    rows = [{"timestamp": 2, "longShortRatio": "2.5", "longAccount": "0.71"}, {"timestamp": 1, "longShortRatio": "x"},
            {"timestamp": 0, "longShortRatio": "1.2"}]
    assert mo.ratio_series(rows, field="longShortRatio") == [
        {"t": 0, "value": 1.2, "long_share": None}, {"t": 2, "value": 2.5, "long_share": 0.71}]
    fg = mo.fear_greed_series({"data": [{"value": "32", "value_classification": "Fear", "timestamp": "200"},
                                        {"value": "40", "value_classification": "Fear", "timestamp": "100"}]})
    assert fg == [{"t": 100_000, "value": 40, "classification": "Fear"},
                  {"t": 200_000, "value": 32, "classification": "Fear"}]
    assert mo.fear_greed_series(None) == []


# --- liquidations (Coinalyze) ---------------------------------------------------------------------

MARKETS = [
    {"symbol": "BTCUSDT_PERP.A", "exchange": "A", "base_asset": "BTC", "quote_asset": "USDT", "is_perpetual": True, "margined": "STABLE"},
    {"symbol": "BTCUSD_PERP.A", "exchange": "A", "base_asset": "BTC", "quote_asset": "USD", "is_perpetual": True, "margined": "COIN"},
    {"symbol": "BTCUSDC_PERP.A", "exchange": "A", "base_asset": "BTC", "quote_asset": "USDC", "is_perpetual": True, "margined": "STABLE"},
    {"symbol": "BTCUSDT_261225.A", "exchange": "A", "base_asset": "BTC", "quote_asset": "USDT", "is_perpetual": False, "margined": "STABLE"},
    {"symbol": "BTCUSDT.6", "exchange": "6", "base_asset": "BTC", "quote_asset": "USDT", "is_perpetual": True, "margined": "STABLE"},
    {"symbol": "BTCUSDT_PERP.3", "exchange": "3", "base_asset": "BTC", "quote_asset": "USDT", "is_perpetual": True, "margined": "STABLE"},
    {"symbol": "1000PEPEUSDT_PERP.A", "exchange": "A", "base_asset": "1000PEPE", "quote_asset": "USDT", "is_perpetual": True, "margined": "STABLE"},
    {"symbol": "ETHUSDT_PERP.A", "exchange": "A", "base_asset": "ETH", "quote_asset": "USDT", "is_perpetual": True, "margined": "STABLE"},
]


def test_normalize_base_drops_scale_prefixes():
    assert [mo.normalize_base(x) for x in ("1000PEPE", "1000000MOG", "1MBABYDOGE", "kPEPE", "BTC", "1INCH")] == [
        "PEPE", "MOG", "BABYDOGE", "PEPE", "BTC", "1INCH"]


def test_coinalyze_markets_pick_one_usdt_perpetual_per_coin_and_venue():
    markets = mo.coinalyze_liquidation_markets(MARKETS, ["BTC", "1000PEPE"])
    assert markets == {
        "1000PEPEUSDT_PERP.A": {"base": "PEPE", "venue": "binance", "margined": "STABLE"},
        "BTCUSDT.6": {"base": "BTC", "venue": "bybit", "margined": "STABLE"},
        "BTCUSDT_PERP.A": {"base": "BTC", "venue": "binance", "margined": "STABLE"},
    }


def test_summarize_coinalyze_sums_long_short_by_venue_hour_and_coin():
    markets = mo.coinalyze_liquidation_markets(MARKETS, ["BTC", "ETH"])
    h = lambda ms: (ms - ms % HOUR) // 1000  # noqa: E731 - Coinalyze hour start, in seconds
    blocks = [
        {"symbol": "BTCUSDT_PERP.A", "history": [{"t": h(NOW - HOUR), "l": 100.0, "s": 40.0},
                                                 {"t": h(NOW - 30 * HOUR), "l": 9e9, "s": 9e9}]},  # outside the window
        {"symbol": "BTCUSDT.6", "history": [{"t": h(NOW - HOUR), "l": 10.0, "s": 5.0}]},
        {"symbol": "ETHUSDT_PERP.A", "history": [{"t": h(NOW - 3 * HOUR), "l": 1.0, "s": 2.0}]},
        {"symbol": "XYZ.Q", "history": [{"t": h(NOW - HOUR), "l": 5e9, "s": 5e9}]},  # not a covered market
    ]
    s = mo.summarize_coinalyze_liquidations(blocks, markets, hours=24, now_ms=NOW)
    assert s["long_usd"] == 111.0 and s["short_usd"] == 47.0
    binance, bybit = s["venues"]
    assert binance == {"venue": "binance", "available": True, "long_usd": 101.0, "short_usd": 42.0, "events": 2,
                       "markets_covered": 2, "coverage": "Coinalyze: 2 USDT perpetuals of the Crypto 20 members"}
    assert bybit["long_usd"] == 10.0 and bybit["events"] == 1
    assert len(s["hourly"]) == 25 and sum(x["events"] for x in s["hourly"]) == 3
    assert len(s["gap_hours"]) == 23 - 2  # two whole hours reported
    assert s["top_symbols"][0] == {"symbol": "BTC", "long_usd": 110.0, "short_usd": 45.0}
    assert s["coins"] == ["BTC", "ETH"]
    short = mo.summarize_coinalyze_liquidations(blocks, markets, hours=2, now_ms=NOW)
    assert short["long_usd"] == 110.0  # the ETH hour is outside a 2 h window


def test_summarize_coinalyze_without_reports_is_absent_not_zero():
    s = mo.summarize_coinalyze_liquidations([], mo.coinalyze_liquidation_markets(MARKETS, ["BTC"]), hours=24, now_ms=NOW)
    assert s["long_usd"] is None and s["hourly"] == [] and s["gap_hours"] == []
    assert all(not v["available"] for v in s["venues"])


# --- bridge ----------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path, monkeypatch):
    bridge_market._CACHE.clear()
    bridge_market._LIQ_CACHE.clear()
    bridge_market._COINALYZE_HOLD["until"] = 0.0
    monkeypatch.setattr(bridge_market, "_coinalyze_key", lambda: "")  # never the real .env
    sf = build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k"))


def test_market_routes_are_public_and_shape_the_venue_answers(client, monkeypatch):
    now_ms = bridge_market._now_ms()

    async def fapi(path, params=None):
        if path == "/fapi/v1/ticker/24hr":
            return [{"symbol": "BTCUSDT", "quoteVolume": "10", "priceChangePercent": "1", "lastPrice": "1", "closeTime": now_ms}]
        if path == "/fapi/v1/premiumIndex":
            return [{"symbol": "BTCUSDT", "lastFundingRate": "0.0001", "nextFundingTime": now_ms + HOUR, "markPrice": "1"},
                    {"symbol": "DEADUSDT", "lastFundingRate": "0", "nextFundingTime": 0}]
        if path == "/futures/data/openInterestHist":
            return [{"sumOpenInterestValue": "100"}]
        if path.startswith("/futures/data/"):
            return [{"timestamp": 1, "longShortRatio": "2.0", "buySellRatio": "1.1", "longAccount": "0.66"}]
        raise AssertionError(path)

    async def public(url, params=None):
        if "get_book_summary_by_currency" in url and params["kind"] == "option":
            return {"result": [_opt("BTC-25DEC27-80000-C", 1.0, index=100.0)]}
        if "get_book_summary_by_currency" in url:
            return {"result": [{"open_interest": 50, "quote_currency": "USD"}]}
        if "alternative.me" in url:
            return {"data": [{"value": "32", "value_classification": "Fear", "timestamp": "100"}]}
        raise RuntimeError("venue down")  # Binance COIN-M, Bybit, OKX

    async def funding_intervals():
        return {"BTCUSDT": 8}

    monkeypatch.setattr(bridge_market, "_fapi", fapi)
    monkeypatch.setattr(bridge_market, "_public_get", public)
    monkeypatch.setattr("sigforge.api.frontend_bridge._funding_intervals", funding_intervals)

    assert [t["symbol"] for t in client.get("/api/market/heatmap").json()["tiles"]] == ["BTCUSDT"]
    funding = client.get("/api/market/funding").json()
    assert [r["symbol"] for r in funding["rates"]] == ["BTCUSDT"]
    ls = client.get("/api/market/long-short").json()
    assert ls["symbols"]["BTCUSDT"]["series"]["global_account"][0]["value"] == 2.0
    assert ls["symbols"]["ETHUSDT"]["series"]["taker_volume"][0]["value"] == 1.1
    opts = client.get("/api/market/options?currency=BTC").json()
    assert opts["summary"]["oi_usd"] == 100.0
    ratio = opts["ratio"]
    assert ratio["futures_oi_usd"] == 150.0 and ratio["ratio"] == pytest.approx(0.6667, abs=1e-4)
    assert set(ratio["missing_venues"]) == {"binance_coin_m", "bybit_linear", "okx_swap"}
    assert all(v["error"] for v in ratio["venues"] if v["oi_usd"] is None)
    fg = client.get("/api/market/fear-greed").json()
    assert fg["latest"]["value"] == 32
    liq = client.get("/api/market/liquidations").json()
    assert liq["long_usd"] is None and liq["source"] == "coinalyze:no-key" and "COINALYZE_API_KEY" in liq["error"]
    assert client.get("/api/market/options?currency=DOGE").status_code == 422


def test_market_route_failures_name_the_source(client, monkeypatch):
    async def down(*args, **kwargs):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(bridge_market, "_fapi", down)
    monkeypatch.setattr(bridge_market, "_public_get", down)
    heat = client.get("/api/market/heatmap").json()
    assert heat["tiles"] == [] and heat["source"] == "binance-fapi:error" and "upstream down" in heat["error"]
    opts = client.get("/api/market/options").json()
    assert opts["summary"] is None and opts["source"] == "deribit:error"
    assert client.get("/api/market/fear-greed").json()["latest"] is None
    ls = client.get("/api/market/long-short").json()
    assert ls["symbols"]["BTCUSDT"]["series"]["global_account"] == []
    assert "upstream down" in ls["symbols"]["BTCUSDT"]["errors"]["global_account"]


def _coinalyze_stub(calls, *, fail_second=False):
    h = (NOW - HOUR - (NOW - HOUR) % HOUR) // 1000

    async def get(path, params=None):
        calls.append((path, (params or {}).get("symbols")))
        if path == "/future-markets":
            return MARKETS
        if fail_second and len([c for c in calls if c[0] == "/liquidation-history"]) == 2:
            raise bridge_market.CoinalyzeRateLimited("Coinalyze 429: retry after 57 s")
        return [{"symbol": sym, "history": [{"t": h, "l": 10.0, "s": 1.0}]} for sym in params["symbols"].split(",")]

    return get


def test_liquidations_route_batches_by_venue_and_reports_a_refused_batch(client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(bridge_market, "_coinalyze_key", lambda: "k")
    monkeypatch.setattr(bridge_market, "_crypto20_bases", lambda data_dir: ["BTC", "ETH"])
    monkeypatch.setattr(bridge_market, "_coinalyze_get", _coinalyze_stub(calls, fail_second=True))
    monkeypatch.setattr(bridge_market, "_now_ms", lambda: NOW)
    monkeypatch.setattr(mo, "COINALYZE_BATCH", 2)  # Binance's two symbols still go in one request
    body = client.get("/api/market/liquidations?hours=24").json()
    batches = [c[1] for c in calls if c[0] == "/liquidation-history"]
    assert batches == ["BTCUSDT_PERP.A,ETHUSDT_PERP.A", "BTCUSDT.6"]  # Binance first, one venue per request
    assert body["source"] == "coinalyze:liquidation-history" and body["markets_covered"] == 3
    assert body["error"].startswith("bybit: CoinalyzeRateLimited")
    binance, bybit = body["venues"]
    assert binance["available"] and binance["long_usd"] == 20.0 and binance["fetched_at_ms"] == NOW
    assert not bybit["available"] and bybit["fetched_at_ms"] is None

    # The next refresh asks only for the refused venue; Binance comes from its own cache.
    calls.clear()
    monkeypatch.setattr(bridge_market, "_coinalyze_get", _coinalyze_stub(calls))
    again = client.get("/api/market/liquidations?hours=24").json()
    assert [c[1] for c in calls if c[0] == "/liquidation-history"] == ["BTCUSDT.6"]
    assert again["error"] is None and all(v["available"] for v in again["venues"])
    assert again["long_usd"] == 30.0
    assert client.get("/api/market/liquidations?hours=25").status_code == 422

    # Once both venues are cached, a subsequent expired-TTL Coinalyze 429 reuses the cached snapshot silently.
    for key, (_, cached_payload) in list(bridge_market._LIQ_CACHE.items()):
        bridge_market._LIQ_CACHE[key] = (0.0, cached_payload)
    monkeypatch.setattr(bridge_market, "_coinalyze_get", _coinalyze_stub(calls, fail_second=True))
    stale_ok = client.get("/api/market/liquidations?hours=24").json()
    assert stale_ok["error"] is None and stale_ok["long_usd"] == 30.0


def test_liquidations_route_without_the_index_contract_fails_closed(client, monkeypatch):
    def no_contract(data_dir):
        raise ValueError("index contract unreadable")

    monkeypatch.setattr(bridge_market, "_coinalyze_key", lambda: "k")
    monkeypatch.setattr(bridge_market, "_crypto20_bases", no_contract)
    body = client.get("/api/market/liquidations").json()
    assert body["source"] == "coinalyze:no-universe" and body["long_usd"] is None


def test_coinalyze_429_holds_further_requests_until_retry_after(monkeypatch):
    import asyncio

    import httpx

    from sigforge.layer1_data.sources.coinalyze import client as coinalyze_client

    sent: list = []

    async def refuse(self, path, params=None):
        sent.append(path)
        request = httpx.Request("GET", "https://api.coinalyze.net/v1" + path)
        raise httpx.HTTPStatusError("429", request=request,
                                    response=httpx.Response(429, headers={"Retry-After": "30"}, request=request))

    monkeypatch.setattr(coinalyze_client.CoinalyzeClient, "get", refuse)
    monkeypatch.setattr(bridge_market, "_coinalyze_key", lambda: "k")
    bridge_market._COINALYZE_HOLD["until"] = 0.0
    try:
        with pytest.raises(bridge_market.CoinalyzeRateLimited, match="retry after 30"):
            asyncio.run(bridge_market._coinalyze_get("/liquidation-history"))
        with pytest.raises(bridge_market.CoinalyzeRateLimited, match="held"):
            asyncio.run(bridge_market._coinalyze_get("/liquidation-history"))
        assert sent == ["/liquidation-history"]  # the held call never reached Coinalyze
    finally:
        bridge_market._COINALYZE_HOLD["until"] = 0.0
