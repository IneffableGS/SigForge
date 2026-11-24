"""Master-compatible Binance market-data contracts on the /api bridge (offline).

``frontend_bridge._fapi_get`` is monkeypatched everywhere: no network.
Field names come from origin/master BinanceService / BinanceMetadataRegistry.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import sigforge.api.frontend_bridge as bridge
from sigforge.api import binance_market_contracts as mc

CONTRACT_SPEC_FIELDS = {
    "symbol", "status", "pricePrecision", "quantityPrecision", "tickSize", "minPrice",
    "maxPrice", "stepSize", "minQty", "maxQty", "minNotional",
}
ENRICHED_FIELDS = CONTRACT_SPEC_FIELDS | {
    "baseAsset", "quoteAsset", "marginAsset", "contractType", "onboardDate", "tier",
    "tierLevel", "price24h", "volume24hUsdt", "priceChangePercent24h", "fundingRate8h",
    "isDelistedOrSuspended", "qualificationReason",
}
TICKER_FIELDS = {
    "symbol", "lastPrice", "high24h", "low24h", "volume24h", "volume24hUsdt",
    "change24hPct", "markPrice", "indexPrice", "fundingRate8h", "nextFundingTime",
}
FUNDING_FIELDS = {
    "symbol", "markPrice", "indexPrice", "fundingRate8h", "fundingRateAnnualizedPct",
    "nextFundingTime", "countdownMs", "interestRate",
}


def _filters(tick="0.10", step="0.001", min_qty="0.001", notional="100"):
    return [
        {"filterType": "PRICE_FILTER", "tickSize": tick, "minPrice": "261.10", "maxPrice": "809484"},
        {"filterType": "LOT_SIZE", "stepSize": step, "minQty": min_qty, "maxQty": "1000"},
        {"filterType": "MIN_NOTIONAL", "notional": notional},
    ]


def _perp(symbol, base, *, status="TRADING", contract="PERPETUAL", quote="USDT", filters=None):
    return {
        "symbol": symbol,
        "baseAsset": base,
        "quoteAsset": quote,
        "marginAsset": quote,
        "contractType": contract,
        "status": status,
        "pricePrecision": 2,
        "quantityPrecision": 3,
        "onboardDate": 1569398400000,
        "filters": _filters() if filters is None else filters,
    }


EXCHANGE_INFO = {
    "symbols": [
        _perp("BTCUSDT", "BTC"),
        _perp("DOTUSDT", "DOT"),
        _perp("BIGUSDT", "BIG"),
        _perp("MIDUSDT", "MID"),
        _perp("FOOUSDT", "FOO"),
        _perp("ZEROUSDT", "ZERO", filters=[{"filterType": "LOT_SIZE", "stepSize": "1", "minQty": "1", "maxQty": "9"}]),
        _perp("BARUSDT", "BAR", status="SETTLING"),
        _perp("BTCUSDT_261225", "BTC", contract="CURRENT_QUARTER"),
        _perp("ETHBTC", "ETH", quote="BTC"),
    ]
}


def _ticker(symbol, last, quote_volume, change="1.5"):
    return {
        "symbol": symbol,
        "lastPrice": str(last),
        "highPrice": str(last * 1.1),
        "lowPrice": str(last * 0.9),
        "volume": "1234.5",
        "quoteVolume": str(quote_volume),
        "priceChangePercent": change,
        "closeTime": 1760000000000,
    }


TICKERS_24H = [
    _ticker("BTCUSDT", 100000.0, 9e9, "2.0"),
    _ticker("DOTUSDT", 4.0, 2e7, "-7.5"),
    _ticker("BIGUSDT", 1.0, 6e7, "0.1"),
    _ticker("MIDUSDT", 1.0, 1.5e7, "3.0"),
    _ticker("FOOUSDT", 1.0, 5e6, "0.5"),
    _ticker("BARUSDT", 1.0, 9e7),
    _ticker("ETHUSDT", 4000.0, 5e9, "1.0"),
]

PREMIUM_INDEX = [
    {
        "symbol": "BTCUSDT",
        "markPrice": "100010.5",
        "indexPrice": "100005.1",
        "lastFundingRate": "0.00010000",
        "interestRate": "0.00010000",
        "nextFundingTime": 4102444800000,
    },
    {
        "symbol": "DOTUSDT",
        "markPrice": "4.001",
        "indexPrice": "4.002",
        "lastFundingRate": "-0.00020000",
        "interestRate": "0.00010000",
        "nextFundingTime": 4102444800000,
    },
]

FUNDING_INFO = [{"symbol": "DOTUSDT", "fundingIntervalHours": 4}]


def _index_fixture(monkeypatch, directory):
    """Crypto 20 index contract for the current month: core BTC / ETH / OP, member DOT (CHG-2026-11-013)."""
    from datetime import datetime, timezone

    from sigforge.layer0_universe.crypto_index import IndexMonth, IndexRule, write_index_contract

    core = ("BTCUSDT", "ETHUSDT", "OPUSDT")
    month = IndexMonth(month=datetime.now(timezone.utc).strftime("%Y-%m"), members=core + ("DOTUSDT",), core=core,
                       watch=(), collection=tuple(sorted(core + ("DOTUSDT",))), ranks={})
    path = directory / "binance_index20_v1.json"
    write_index_contract(path, [month], IndexRule(), generated_at="fixture", sources={})
    monkeypatch.setattr(mc, "INDEX_CONTRACT_PATH", path)
    return path


@pytest.fixture
def calls(monkeypatch, tmp_path_factory):
    _index_fixture(monkeypatch, tmp_path_factory.mktemp("index"))
    seen: list[tuple[str, dict | None]] = []
    payloads = {
        "/fapi/v1/exchangeInfo": EXCHANGE_INFO,
        "/fapi/v1/ticker/24hr": TICKERS_24H,
        "/fapi/v1/premiumIndex": PREMIUM_INDEX,
        "/fapi/v1/fundingInfo": FUNDING_INFO,
        "/fapi/v1/ping": {},
    }

    klines: dict[str, list] = {"rows": []}

    async def fake_fapi_get(path, params=None):
        seen.append((path, params))
        if path == "/fapi/v1/klines":
            return klines["rows"]
        if path == "/fapi/v1/premiumIndex" and params and params.get("symbol"):
            return next(p for p in PREMIUM_INDEX if p["symbol"] == params["symbol"])
        if path not in payloads:
            raise AssertionError(f"unexpected fapi path {path}")
        return payloads[path]

    monkeypatch.setattr(bridge, "_fapi_get", fake_fapi_get)
    for cache in (bridge._EXCHANGE_INFO_CACHE, bridge._FUNDING_INFO_CACHE):
        monkeypatch.setitem(cache, "payload", None)
        monkeypatch.setitem(cache, "at", 0.0)
    monkeypatch.setitem(bridge._SYMBOL_REGISTRY_CACHE, "rows", None)
    monkeypatch.setitem(bridge._SYMBOL_REGISTRY_CACHE, "at", 0.0)
    return seen, klines


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(bridge.router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    return TestClient(app)


# --- symbols / stats ---------------------------------------------------------


def test_symbols_return_master_enriched_meta_and_tiers(client, calls):
    body = client.get("/api/binance/symbols").json()
    assert body["success"] is True
    assert body["source"] == "binance-fapi-public"
    symbols = {row["symbol"]: row for row in body["symbols"]}
    assert "ETHBTC" not in symbols  # master registry keeps USDT-quoted symbols only
    assert body["total"] == body["count"] == len(symbols) == 8
    for row in symbols.values():
        assert ENRICHED_FIELDS <= set(row)
    tiers = {sym: (row["tier"], row["tierLevel"]) for sym, row in symbols.items()}
    assert tiers["BTCUSDT"] == ("QUALIFIED_TRADING", 6)  # curated tier-6 + liquidity
    assert tiers["DOTUSDT"] == ("STRATEGY_MONITORED", 5)  # curated tier-5 list
    assert tiers["BIGUSDT"] == ("STRATEGY_MONITORED", 5)  # >= 50M volume
    assert tiers["MIDUSDT"] == ("LIQUIDITY_SCREENED", 4)
    assert tiers["FOOUSDT"] == ("DATA_COVERED", 3)
    assert tiers["ZEROUSDT"] == ("TRADABLE", 2)  # no 24h ticker
    assert tiers["BARUSDT"] == ("ALL_ACTIVE", 1)
    assert tiers["BTCUSDT_261225"] == ("ALL_ACTIVE", 1)
    assert symbols["BARUSDT"]["isDelistedOrSuspended"] is True
    btc = symbols["BTCUSDT"]
    assert (btc["tickSize"], btc["stepSize"], btc["minQty"], btc["minNotional"]) == ("0.10", "0.001", "0.001", "100")
    assert btc["price24h"] == 100000.0 and btc["volume24hUsdt"] == 9e9
    assert "not certification" in btc["qualificationReason"]
    # Missing filters / ticker stay null - never master's seeded defaults.
    zero = symbols["ZEROUSDT"]
    assert zero["tickSize"] is None and zero["minNotional"] is None
    assert zero["price24h"] is None and zero["volume24hUsdt"] is None
    assert btc["fundingRate8h"] is None
    # Default sort: tier level desc, then volume desc.
    assert [r["symbol"] for r in body["symbols"][:3]] == ["BTCUSDT", "BIGUSDT", "DOTUSDT"]


def test_symbols_query_params(client, calls):
    body = client.get("/api/binance/symbols?minTier=STRATEGY_MONITORED").json()
    assert {r["symbol"] for r in body["symbols"]} == {"BTCUSDT", "DOTUSDT", "BIGUSDT"}
    assert client.get("/api/binance/symbols?search=dot").json()["symbols"][0]["symbol"] == "DOTUSDT"
    limited = client.get("/api/binance/symbols?limit=2&sortBy=symbol").json()
    assert limited["total"] == 8 and limited["count"] == 2
    assert [r["symbol"] for r in limited["symbols"]] == ["BARUSDT", "BIGUSDT"]
    change = client.get("/api/binance/symbols?sortBy=change").json()
    assert change["symbols"][0]["symbol"] == "DOTUSDT"  # |-7.5| is the largest move
    assert client.get("/api/binance/symbols?minTier=BOGUS").status_code == 422


def test_symbols_stats_master_shape(client, calls):
    body = client.get("/api/binance/symbols/stats").json()
    assert body["success"] is True
    stats = body["stats"]
    assert set(stats) == {"totalSymbols", "tierCounts", "lastUpdatedUtc"}
    assert stats["totalSymbols"] == 8
    assert set(stats["tierCounts"]) == set(mc.TIER_ORDER)
    assert stats["tierCounts"]["QUALIFIED_TRADING"] == 1
    assert stats["tierCounts"]["ALL_ACTIVE"] == 2
    assert sum(stats["tierCounts"].values()) == 8
    assert stats["lastUpdatedUtc"]


def test_symbols_upstream_failure_is_explicit(client, monkeypatch):
    async def boom(path, params=None):
        raise RuntimeError("offline")

    monkeypatch.setattr(bridge, "_fapi_get", boom)
    monkeypatch.setitem(bridge._EXCHANGE_INFO_CACHE, "payload", None)
    monkeypatch.setitem(bridge._SYMBOL_REGISTRY_CACHE, "rows", None)
    body = client.get("/api/binance/symbols").json()
    assert body["success"] is False and body["symbols"] == [] and "offline" in body["error"]
    stats = client.get("/api/binance/symbols/stats").json()
    assert stats["success"] is False and stats["stats"] is None


def test_universe_tiers_config_is_loaded_and_fails_closed(tmp_path, monkeypatch):
    _index_fixture(monkeypatch, tmp_path)
    cfg = mc.load_universe_tiers()
    assert "BTCUSDT" in cfg.tier6_symbols and cfg.tier6_symbols <= cfg.tier5_symbols
    assert "DOTUSDT" in cfg.tier5_symbols and "DOTUSDT" not in cfg.tier6_symbols
    assert cfg.liquidity_min_quote_volume == 10_000_000
    assert cfg.monitored_min_quote_volume == 50_000_000
    assert cfg.default_ticker_symbols[0] == "BTCUSDT"
    monkeypatch.setattr(mc, "INDEX_CONTRACT_PATH", tmp_path / "absent-index.json")
    missing = mc.load_universe_tiers(tmp_path / "absent.yaml")
    assert missing.tier6_symbols == frozenset() and missing.source.startswith("unavailable:index")
    assert "unavailable:missing" in missing.source  # thresholds fell back as well
    entry = _perp("BTCUSDT", "BTC")
    assert mc.classify_tier(entry, 9e9, missing)[0] == "STRATEGY_MONITORED"


# --- tickers -------------------------------------------------------------------


def test_tickers_master_dict_shape(client, calls):
    body = client.get("/api/binance/tickers?symbols=BTCUSDT,DOT/USDT,ETHUSDT,NOPEUSDT").json()
    tickers = body["tickers"]
    assert isinstance(tickers, dict)
    assert set(tickers) == {"BTCUSDT", "DOTUSDT", "ETHUSDT"}
    assert body["missingSymbols"] == ["NOPEUSDT"]
    for row in tickers.values():
        assert TICKER_FIELDS <= set(row)
    btc = tickers["BTCUSDT"]
    assert btc["lastPrice"] == 100000.0 and btc["markPrice"] == 100010.5
    assert btc["fundingRate8h"] == 0.0001 and btc["change24hPct"] == 2.0
    # No premiumIndex row: null, not master's lastPrice / 0.0001 fallbacks.
    eth = tickers["ETHUSDT"]
    assert eth["markPrice"] is None and eth["indexPrice"] is None and eth["fundingRate8h"] is None
    assert body["source"] == "binance-fapi-public"


def test_tickers_default_symbols_come_from_config(client, calls):
    body = client.get("/api/binance/tickers").json()
    defaults = set(mc.load_universe_tiers().default_ticker_symbols)
    assert set(body["tickers"]) == {t["symbol"] for t in TICKERS_24H} & defaults == {"BTCUSDT", "ETHUSDT"}
    assert "OPUSDT" in body["missingSymbols"]


def test_tickers_upstream_failure(client, monkeypatch):
    async def boom(path, params=None):
        raise RuntimeError("offline")

    monkeypatch.setattr(bridge, "_fapi_get", boom)
    body = client.get("/api/binance/tickers").json()
    assert body["tickers"] == {} and body["source"] == "binance-fapi:error"


# --- klines --------------------------------------------------------------------


def _bars(closes, *, start_ms=1_700_000_000_000, step_ms=3_600_000):
    return [
        [start_ms + i * step_ms, str(c), str(c + 1), str(c - 1), str(c), "10", 0, "0", 0, "0", "0", "0"]
        for i, c in enumerate(closes)
    ]


def test_klines_master_fields_and_honest_indicators(client, calls):
    seen, klines = calls
    closes = [100 + (i % 7) - (i % 3) for i in range(60)]
    klines["rows"] = _bars(closes)
    body = client.get("/api/binance/klines?symbol=BTC/USDT&interval=1h&limit=60").json()
    rows = body["klines"]
    assert body["symbol"] == "BTCUSDT" and body["interval"] == "1h"
    assert seen[-1] == ("/fapi/v1/klines", {"symbol": "BTCUSDT", "interval": "1h", "limit": 60})
    assert len(rows) == 60
    assert rows[0]["time"] == rows[0]["timestamp"] == 1_700_000_000_000
    assert {"open", "high", "low", "close", "volume"} <= set(rows[0])
    assert "ma20" not in rows[18] and rows[19]["ma20"] == pytest.approx(sum(closes[:20]) / 20)
    assert "ma50" not in rows[48] and rows[49]["ma50"] == pytest.approx(sum(closes[:50]) / 50)
    assert "rsi" not in rows[13] and 0 <= rows[14]["rsi"] <= 100

    # Reference Wilder RSI(14) at the last bar.
    diffs = [closes[i] - closes[i - 1] for i in range(1, 60)]
    gain = sum(max(d, 0) for d in diffs[:14]) / 14
    loss = sum(max(-d, 0) for d in diffs[:14]) / 14
    for d in diffs[14:]:
        gain = (gain * 13 + max(d, 0)) / 14
        loss = (loss * 13 + max(-d, 0)) / 14
    assert rows[-1]["rsi"] == pytest.approx(100 - 100 / (1 + gain / loss), abs=0.01)


def test_klines_rsi_all_gains_is_100(client, calls):
    _, klines = calls
    klines["rows"] = _bars([float(i) for i in range(1, 21)])
    rows = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1m&limit=20").json()["klines"]
    assert rows[14]["rsi"] == 100.0


def test_klines_aggregate_6m_from_real_monthly_bars(client, calls):
    seen, klines = calls
    months = [datetime(2024, m, 1, tzinfo=timezone.utc) for m in range(3, 13)] + [
        datetime(2025, m, 1, tzinfo=timezone.utc) for m in range(1, 3)
    ]
    klines["rows"] = [
        [int(dt.timestamp() * 1000), "10", str(20 + i), str(5 - i * 0.1), str(11 + i), "1"]
        for i, dt in enumerate(months)
    ]
    body = client.get("/api/binance/klines?symbol=BTCUSDT&interval=6M&limit=10").json()
    assert seen[-1][1]["interval"] == "1M"
    assert body["interval"] == "6M" and body["aggregatedFrom"] == "1M"
    rows = body["klines"]
    assert len(rows) == 3  # 2024H1 (Mar-Jun, partial), 2024H2, 2025H1 (partial)
    assert [r["partial"] for r in rows] == [True, False, True]
    assert rows[1]["timestamp"] == int(datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp() * 1000)
    assert rows[1]["volume"] == 6.0


def test_klines_1s_is_refused_not_faked(client, calls):
    seen, _ = calls
    resp = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1s")
    assert resp.status_code == 422
    body = resp.json()
    assert body["klines"] == [] and body["error"].startswith("INTERVAL_UNSUPPORTED")
    assert "1M" in body["supportedIntervals"] and "12M" in body["supportedIntervals"]
    assert seen == []


def test_klines_end_time_pages_back_through_the_history(client, calls):
    seen, klines = calls
    klines["rows"] = _bars([1.0, 2.0])
    client.get("/api/binance/klines?symbol=BTCUSDT&interval=1h&limit=1500&endTime=1700000000000")
    assert seen[-1] == (
        "/fapi/v1/klines",
        {"symbol": "BTCUSDT", "interval": "1h", "limit": 1500, "endTime": 1_700_000_000_000},
    )


def test_klines_error_without_a_message_names_the_exception(client, calls, monkeypatch):
    import httpx

    async def dropped(path, params=None):
        raise httpx.ConnectError("")

    monkeypatch.setattr(bridge, "_fapi_get", dropped)
    body = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1h").json()
    assert body["klines"] == [] and body["source"] == "binance-fapi:error"
    assert body["error"] == "ConnectError" and body["detail"] == "ConnectError"


def test_klines_1month_alias(client, calls):
    seen, klines = calls
    klines["rows"] = _bars([1.0, 2.0])
    body = client.get("/api/binance/klines?symbol=BTCUSDT&interval=1month").json()
    assert body["interval"] == "1M" and seen[-1][1]["interval"] == "1M"


# --- funding -------------------------------------------------------------------


def test_funding_rates_master_items_plus_legacy_rates(client, calls):
    body = client.get("/api/binance/funding-rates?symbols=BTCUSDT,DOTUSDT,NOPEUSDT").json()
    items = {row["symbol"]: row for row in body["fundingRates"]}
    assert set(items) == {"BTCUSDT", "DOTUSDT"}
    assert body["missingSymbols"] == ["NOPEUSDT"]
    for row in items.values():
        assert FUNDING_FIELDS <= set(row)
    btc, dot = items["BTCUSDT"], items["DOTUSDT"]
    assert btc["fundingRate8h"] == 0.0001
    assert btc["fundingRateAnnualizedPct"] == pytest.approx(0.0001 * 3 * 365 * 100)
    assert btc["fundingIntervalHours"] == 8 and btc["fundingIntervalSource"] == "default-8h"
    assert dot["fundingIntervalHours"] == 4  # from public fundingInfo
    assert dot["fundingRateAnnualizedPct"] == pytest.approx(-0.0002 * 6 * 365 * 100)
    assert btc["nextFundingTime"] == 4102444800000 and btc["countdownMs"] > 0
    assert btc["interestRate"] == 0.0001
    # Legacy pre-master rows are still served.
    legacy = {row["symbol"]: row for row in body["rates"]}
    assert legacy["BTCUSDT"]["fundingRate"] == 0.0001
    assert {"symbol", "markPrice", "indexPrice", "fundingRate", "nextFundingTime"} == set(legacy["BTCUSDT"])


def test_funding_rates_legacy_single_symbol_param(client, calls):
    seen, _ = calls
    body = client.get("/api/binance/funding-rates?symbol=DOTUSDT").json()
    assert ("/fapi/v1/premiumIndex", {"symbol": "DOTUSDT"}) in seen
    assert [r["symbol"] for r in body["fundingRates"]] == ["DOTUSDT"]
    assert [r["symbol"] for r in body["rates"]] == ["DOTUSDT"]


# --- exchange info / spec ------------------------------------------------------


def test_exchange_info_master_specs(client, calls):
    body = client.get("/api/binance/exchange-info").json()
    assert body["success"] is True
    assert body["count"] == len(body["specs"]) == 7  # USDT perpetuals only
    for spec in body["specs"]:
        assert set(spec) == CONTRACT_SPEC_FIELDS
    assert "exchangeInfo" in body  # legacy raw payload kept


def test_spec_master_shape_with_legacy_fields(client, calls):
    body = client.get("/api/binance/spec/BTCUSDT").json()
    assert body["success"] is True
    assert set(body["spec"]) == CONTRACT_SPEC_FIELDS
    assert body["spec"]["tickSize"] == "0.10"
    assert body["symbol"] == "BTCUSDT" and body["filters"] and body["status"] == "TRADING"
    assert client.get("/api/binance/spec/NOPEUSDT").status_code == 404


# --- leverage brackets ---------------------------------------------------------


def test_leverage_brackets_static_table_no_network(client, monkeypatch):
    async def forbidden(path, params=None):
        raise AssertionError("leverage brackets must not call Binance")

    monkeypatch.setattr(bridge, "_fapi_get", forbidden)
    # No read-only pair: the static table, never a signed call (the real environment is not read).
    monkeypatch.setattr(bridge, "_resolve_account_credentials", lambda: None)
    btc = client.get("/api/binance/leverage-brackets?symbol=BTC/USDT").json()
    assert btc["symbol"] == "BTCUSDT" and btc["maxLeverage"] == 125 and btc["listed"] is True
    default = client.get("/api/binance/leverage-brackets").json()
    assert default["symbol"] == "SOLUSDT" and default["maxLeverage"] == 100
    unknown = client.get("/api/binance/leverage-brackets?symbol=NOPEUSDT").json()
    assert unknown["maxLeverage"] == 50 and unknown["listed"] is False
    assert btc["table"] == mc.BINANCE_OFFICIAL_MAX_LEVERAGE
    assert btc["source"] == "static-official-table"
    assert btc["synced"] is False and btc["brackets"] is None and btc["syncError"].startswith("NO_CREDENTIALS")


def test_open_interest_returns_usd_and_delta_with_fallback(client, monkeypatch):
    async def hist_fetch(path, params=None):
        if path == "/futures/data/openInterestHist":
            return [
                {"symbol": "BTCUSDT", "sumOpenInterest": "90000", "sumOpenInterestValue": "8000000000", "timestamp": 1000},
                {"symbol": "BTCUSDT", "sumOpenInterest": "95000", "sumOpenInterestValue": "8800000000", "timestamp": 2000},
            ]
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(bridge, "_fapi_get", hist_fetch)
    body = client.get("/api/binance/open-interest?symbol=BTC/USDT").json()
    assert body["symbol"] == "BTCUSDT"
    assert body["openInterestUsd"] == pytest.approx(8800000000.0)
    assert body["openInterestContracts"] == pytest.approx(95000.0)
    assert body["openInterestDelta24h"] == pytest.approx(0.10)
    assert body["source"] == "binance-fapi-public"

    async def fallback_fetch(path, params=None):
        if path == "/futures/data/openInterestHist":
            raise RuntimeError("hist disabled")
        if path == "/fapi/v1/openInterest":
            return {"symbol": "ETHUSDT", "openInterest": "1200000"}
        if path == "/fapi/v1/premiumIndex":
            return {"symbol": "ETHUSDT", "markPrice": "3000"}
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(bridge, "_fapi_get", fallback_fetch)
    fb = client.get("/api/binance/open-interest?symbol=ETHUSDT").json()
    assert fb["symbol"] == "ETHUSDT"
    assert fb["openInterestUsd"] == pytest.approx(3_600_000_000.0)
    assert fb["openInterestDelta24h"] is None
    assert fb["source"] == "binance-fapi-public"
