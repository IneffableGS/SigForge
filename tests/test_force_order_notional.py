"""USD notional of Binance forceOrder events: USDⓈ-M qty × price, COIN-M contracts × contractSize.

Frames were captured from ``wss://fstream.binance.com/market/ws/!forceOrder@arr`` on 2026-11-10;
the dapi rows are trimmed from ``https://dapi.binance.com/dapi/v1/exchangeInfo`` the same day.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest

from sigforge.layer1_data.sources.liquidation.binance_ws import (
    CoinMContractSizes,
    _consume_binance_force_orders,
    _parse_force_order_message,
    coin_m_contract_sizes,
    is_coin_m_symbol,
)
from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

LINEAR_BTCUSDT = (
    '{"e":"forceOrder","E":1794299499105,"o":{"s":"BTCUSDT","S":"SELL","o":"LIMIT","f":"IOC","q":"0.057",'
    '"p":"74199.70","ap":"74493.80","X":"FILLED","l":"0.057","z":"0.057","T":1794299498101,"ps":"BTCUSDT","st":1}}'
)
# partially filled in several steps: the filled total z (141.776), not the last fill l (55.115)
LINEAR_ETHUSDT_PARTIAL = (
    '{"e":"forceOrder","E":1794299507057,"o":{"s":"ETHUSDT","S":"SELL","o":"LIMIT","f":"IOC","q":"141.776",'
    '"p":"2100.66","ap":"2108.65","X":"FILLED","l":"55.115","z":"141.776","T":1794299506198,"ps":"ETHUSDT","st":1}}'
)
# COIN-M: 52 contracts of 10 USD (z), filled in steps (last fill l = 44) at an average 8.42 USD
COIN_M_AVAXUSD_PERP = (
    '{"e":"forceOrder","E":1794301229091,"o":{"s":"AVAXUSD_PERP","S":"SELL","o":"LIMIT","f":"IOC","q":"52",'
    '"p":"8.23","ap":"8.42","X":"FILLED","l":"44","z":"52","T":1794301228088,"ps":"AVAXUSD","st":2}}'
)

DAPI_EXCHANGE_INFO = {
    "symbols": [
        {"symbol": "BTCUSD_PERP", "pair": "BTCUSD", "contractType": "PERPETUAL", "contractSize": 100,
         "marginAsset": "BTC", "quoteAsset": "USD"},
        {"symbol": "BTCUSD_261225", "pair": "BTCUSD", "contractType": "CURRENT_QUARTER", "contractSize": 100,
         "marginAsset": "BTC", "quoteAsset": "USD"},
        {"symbol": "AVAXUSD_PERP", "pair": "AVAXUSD", "contractType": "PERPETUAL", "contractSize": 10,
         "marginAsset": "AVAX", "quoteAsset": "USD"},
        {"symbol": "BROKENUSD_PERP", "contractSize": None},  # no size: left out, never guessed
    ]
}
SIZES = coin_m_contract_sizes(DAPI_EXCHANGE_INFO)


def _coin_m_frame(symbol: str) -> str:
    """The captured COIN-M frame under another contract's name (derived, not captured)."""
    frame = json.loads(COIN_M_AVAXUSD_PERP)
    frame["o"]["s"] = symbol
    frame["o"]["ps"] = symbol.split("_")[0]
    return json.dumps(frame)


def test_symbol_pattern_separates_coin_m_from_every_linear_contract():
    for symbol in ("BTCUSD_PERP", "ETHUSD_PERP", "BTCUSD_261225", "1000SHIBUSD_PERP"):
        assert is_coin_m_symbol(symbol), symbol
    # USDT and USDC, USDT delivery, USD1- and U-margined, BTC-quoted: all USDⓈ-M, qty is the base asset
    for symbol in ("BTCUSDT", "BTCUSDC", "BTCUSDT_261225", "BTCUSD1", "SPCXUSD1", "BTCU", "ETHBTC"):
        assert not is_coin_m_symbol(symbol), symbol


def test_contract_sizes_come_from_dapi_exchange_info():
    assert SIZES == {"BTCUSD_PERP": 100.0, "BTCUSD_261225": 100.0, "AVAXUSD_PERP": 10.0}
    assert coin_m_contract_sizes({}) == {} and coin_m_contract_sizes(None) == {}


def test_linear_frames_stay_qty_times_average_price():
    assert _parse_force_order_message(LINEAR_BTCUSDT) == (
        "BTCUSDT", "SELL", pytest.approx(0.057 * 74493.80), 1794299498101)
    # the contract sizes are not consulted for USDⓈ-M symbols
    assert _parse_force_order_message(LINEAR_BTCUSDT, SIZES) == _parse_force_order_message(LINEAR_BTCUSDT)
    assert _parse_force_order_message(LINEAR_ETHUSDT_PARTIAL)[2] == pytest.approx(141.776 * 2108.65)


def test_coin_m_frame_is_contracts_times_contract_size():
    # 52 filled contracts × 10 USD; the old qty × price gave 52 × 8.42 = 437.84
    assert _parse_force_order_message(COIN_M_AVAXUSD_PERP, SIZES) == (
        "AVAXUSD_PERP", "SELL", pytest.approx(520.0), 1794301228088)
    # each contract's own size: 52 BTC contracts are 5,200 USD whatever the price
    assert _parse_force_order_message(_coin_m_frame("BTCUSD_PERP"), SIZES)[2] == pytest.approx(5200.0)


def test_coin_m_frame_without_a_contract_size_is_skipped_and_logged(caplog):
    with caplog.at_level("WARNING"):
        assert _parse_force_order_message(COIN_M_AVAXUSD_PERP) is None
        assert _parse_force_order_message(_coin_m_frame("BROKENUSD_PERP"), SIZES) is None
    assert caplog.text.count("no dapi contractSize") == 2
    assert "AVAXUSD_PERP" in caplog.text and "BROKENUSD_PERP" in caplog.text


class _Frames:
    def __init__(self, frames: list[str]) -> None:
        self._frames = list(frames)

    async def recv(self) -> str:
        if not self._frames:
            raise asyncio.CancelledError
        return self._frames.pop(0)


async def _consume(store, frames, sizes):
    async def connect(_url):
        return _Frames(frames)

    with pytest.raises(asyncio.CancelledError):
        await _consume_binance_force_orders(store, connect=connect, contract_sizes=sizes)


def _rows(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT symbol, side, notional_usd, event_ts_ms FROM liquidation_events ORDER BY id").fetchall()


async def test_listener_stores_coin_m_in_usd_and_fetches_the_listing_once(tmp_path, caplog):
    fetches = []

    async def fetch():
        fetches.append(1)
        return dict(SIZES)

    clock = [0.0]
    sizes = CoinMContractSizes(fetch, clock=lambda: clock[0])
    store = LiquidationRollupStore(tmp_path / "liq.db", retention_ms=None)
    frames = [LINEAR_BTCUSDT, COIN_M_AVAXUSD_PERP, _coin_m_frame("BTCUSD_PERP"), COIN_M_AVAXUSD_PERP,
              _coin_m_frame("NEWUSD_PERP"), _coin_m_frame("NEWUSD_PERP"), LINEAR_ETHUSDT_PARTIAL]
    with caplog.at_level("WARNING"):
        await _consume(store, frames, sizes)

    got = [(s, n) for s, _side, n, _ts in _rows(tmp_path / "liq.db")]
    assert got == [("BTCUSDT", pytest.approx(0.057 * 74493.80)), ("AVAXUSD_PERP", pytest.approx(520.0)),
                   ("BTCUSD_PERP", pytest.approx(5200.0)), ("AVAXUSD_PERP", pytest.approx(520.0)),
                   ("ETHUSDT", pytest.approx(141.776 * 2108.65))]
    # one load on the first COIN-M event; the unknown NEWUSD_PERP inside the retry window does not refetch
    assert len(fetches) == 1
    assert caplog.text.count("no dapi contractSize for NEWUSD_PERP") == 2


async def test_listener_keeps_linear_events_while_dapi_is_unreachable(tmp_path, caplog):
    clock = [0.0]
    outcomes = [OSError("dapi down"), dict(SIZES)]

    async def fetch():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    sizes = CoinMContractSizes(fetch, retry_s=300.0, clock=lambda: clock[0])
    store = LiquidationRollupStore(tmp_path / "liq.db", retention_ms=None)
    with caplog.at_level("WARNING"):
        await _consume(store, [COIN_M_AVAXUSD_PERP, LINEAR_BTCUSDT, COIN_M_AVAXUSD_PERP], sizes)
    assert [r[0] for r in _rows(tmp_path / "liq.db")] == ["BTCUSDT"]  # COIN-M skipped, never estimated
    assert "dapi exchangeInfo unavailable: OSError: dapi down" in caplog.text
    assert caplog.text.count("no dapi contractSize for AVAXUSD_PERP") == 2  # second one inside the retry window

    clock[0] = 301.0
    assert await sizes.lookup("AVAXUSD_PERP") == 10.0
    assert outcomes == []


async def test_warm_retries_a_failed_load_until_it_succeeds(caplog):
    outcomes = [OSError("reset"), {}, OSError("reset"), dict(SIZES)]
    delays = []

    async def fetch():
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def sleep(s):
        delays.append(s)

    sizes = CoinMContractSizes(fetch, retry_s=300.0, clock=lambda: 0.0)
    with caplog.at_level("WARNING"):
        await sizes.warm(first_retry_s=30.0, sleep=sleep)
    assert delays == [30.0, 60.0, 120.0] and outcomes == []
    assert "listed no contract sizes" in caplog.text  # an empty listing is a failure too, never "no COIN-M"
    assert await sizes.lookup("AVAXUSD_PERP") == 10.0  # cached: no further fetch (outcomes would be exhausted)


async def test_listener_loads_the_sizes_before_the_first_coin_m_event(tmp_path):
    store = LiquidationRollupStore(tmp_path / "liq.db", retention_ms=None)
    rows_at_fetch = []

    async def fetch():
        rows_at_fetch.append(len(_rows(tmp_path / "liq.db")))
        return dict(SIZES)

    async def connect(_url):
        await asyncio.sleep(0)  # the network yields; the start-up load runs meanwhile
        return _Frames([LINEAR_BTCUSDT, COIN_M_AVAXUSD_PERP])

    with pytest.raises(asyncio.CancelledError):
        await _consume_binance_force_orders(store, connect=connect, contract_sizes=CoinMContractSizes(fetch),
                                            warm_contract_sizes=True)
    assert rows_at_fetch == [0]  # loaded before any event, not on the first COIN-M one
    assert [(s, n) for s, _side, n, _ts in _rows(tmp_path / "liq.db")] == [
        ("BTCUSDT", pytest.approx(0.057 * 74493.80)), ("AVAXUSD_PERP", pytest.approx(520.0))]


async def test_stopping_the_listener_stops_the_start_up_load(tmp_path):
    from sigforge.layer1_data.sources.liquidation.binance_ws import WARM_TASK_NAME

    async def fetch():
        raise OSError("dapi down")

    async def connect(_url):
        await asyncio.sleep(0)
        return _Frames([])

    store = LiquidationRollupStore(tmp_path / "liq.db", retention_ms=None)
    with pytest.raises(asyncio.CancelledError):
        await _consume_binance_force_orders(store, connect=connect, contract_sizes=CoinMContractSizes(fetch),
                                            warm_contract_sizes=True)
    await asyncio.sleep(0)
    assert not [t for t in asyncio.all_tasks() if t.get_name() == WARM_TASK_NAME and not t.done()]


async def test_listener_task_turns_on_the_start_up_load(tmp_path, monkeypatch):
    import sigforge.layer1_data.sources.liquidation.binance_ws as ws

    seen = {}

    async def fake_consume(store, **kwargs):
        seen.update(kwargs)

    monkeypatch.setattr(ws, "_consume_binance_force_orders", fake_consume)
    monkeypatch.setattr(ws, "_listener_task", None)
    await ws.ensure_binance_liquidation_listener(db_path=str(tmp_path / "l.db"), retention_ms=None)
    assert seen == {"warm_contract_sizes": True}
