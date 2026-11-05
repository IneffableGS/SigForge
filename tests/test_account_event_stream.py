"""Account event stream (成交事件流; HG-EXEC-INFRA-1105 step 1a): read-only user data stream, a journal
that keeps every raw event and one row per fill, REST backfill of gaps and reconciliation."""
from __future__ import annotations

import asyncio
import json
import urllib.parse

import pytest

from sigforge.application import account_event_stream as aes
from sigforge.application.binance_funding_income import BinanceCredentials, BinanceIncomeError

DEMO = "https://demo-fapi.binance.com"
RECEIVED = "2026-11-09T00:45:10+00:00"


def _trade_update(trade_id=7001, *, order_id=555, symbol="SOLUSDT", maker=False, x="TRADE", commission="0.0200",
                  drop=()):
    order = {"s": symbol, "c": "sfx-202611090045-0", "S": "BUY", "o": "MARKET", "f": "GTC", "q": "0.4", "p": "0",
             "ap": "100.0", "sp": "0", "x": x, "X": "FILLED" if x == "TRADE" else "NEW", "i": order_id, "l": "0.4",
             "z": "0.4", "L": "100.0", "N": "USDT", "n": commission, "T": 1794012310123, "t": trade_id,
             "b": "0", "a": "0", "m": maker, "R": False, "wt": "CONTRACT_PRICE", "ot": "MARKET", "ps": "BOTH",
             "cp": False, "rp": "0", "pP": False, "si": 0, "ss": 0, "V": "EXPIRE_MAKER", "pm": "NONE", "gtd": 0}
    for key in drop:
        order.pop(key)
    return json.dumps({"e": "ORDER_TRADE_UPDATE", "E": 1794012310130, "T": 1794012310123, "o": order})


def _user_trade(trade_id, *, symbol="SOLUSDT", time_ms=1794012310123, maker=False):
    return {"buyer": True, "commission": "0.0200", "commissionAsset": "USDT", "id": trade_id, "maker": maker,
            "orderId": 555, "price": "100.0", "qty": "0.4", "quoteQty": "40.0", "realizedPnl": "0",
            "side": "BUY", "positionSide": "BOTH", "symbol": symbol, "time": time_ms, "marginAsset": "USDT"}


# ---------------------------------------------------------------- journal


def test_a_trade_update_becomes_one_fill_with_trade_id_fee_and_maker_flag(tmp_path):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    fill = journal.record_message(_trade_update(maker=True), received_at=RECEIVED)
    assert (fill.symbol, fill.trade_id, fill.order_id, fill.client_order_id) == (
        "SOLUSDT", "7001", "555", "sfx-202611090045-0")
    assert (fill.commission, fill.commission_asset, fill.maker, fill.source) == ("0.0200", "USDT", True, "stream")
    assert [f.trade_id for f in journal.fills()] == ["7001"]
    assert journal.event_count() == 1


def test_order_updates_that_are_not_trades_are_kept_but_are_not_fills(tmp_path):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    assert journal.record_message(_trade_update(x="NEW"), received_at=RECEIVED) is None
    assert journal.record_message(json.dumps({"e": "ACCOUNT_UPDATE", "E": 1, "T": 1, "a": {}}),
                                  received_at=RECEIVED) is None
    assert journal.fills() == [] and journal.event_count() == 2


def test_a_trade_update_without_its_fee_is_flagged_and_never_becomes_a_fill(tmp_path):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    assert journal.record_message(_trade_update(drop=("n",)), received_at=RECEIVED) is None
    assert journal.fills() == []
    assert journal.parse_errors() == 1  # the raw event is kept so it can be parsed again


def test_the_same_trade_from_the_stream_and_from_rest_is_counted_once(tmp_path):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    journal.record_message(_trade_update(trade_id=7001), received_at=RECEIVED)
    rest = [aes.fill_from_user_trade(_user_trade(7001)), aes.fill_from_user_trade(_user_trade(7002))]
    assert journal.add_fills(rest, received_at=RECEIVED) == 1
    assert {(f.trade_id, f.source) for f in journal.fills()} == {("7001", "stream"), ("7002", "rest_backfill")}


def test_reconcile_names_trades_missing_from_the_journal_and_trades_the_venue_does_not_know(tmp_path):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    journal.record_message(_trade_update(trade_id=7001), received_at=RECEIVED)
    journal.record_message(_trade_update(trade_id=7003), received_at=RECEIVED)
    venue = [aes.fill_from_user_trade(_user_trade(7001)), aes.fill_from_user_trade(_user_trade(7002))]
    result = aes.reconcile(journal, venue, start_ms=0, end_ms=2**62)
    assert result == {"missing": [("SOLUSDT", "7002")], "unexpected": [("SOLUSDT", "7003")], "matched": 1}


# ---------------------------------------------------------------- client


class FakeRest:
    """Records every request; answers userTrades / commissionRate / listenKey like the venue."""

    def __init__(self, trades=None, page=None):
        self.trades = list(trades or [])
        self.page = page
        self.gets: list[tuple[str, dict]] = []
        self.stream_calls: list[tuple[str, str, dict]] = []

    def get(self, url, headers, timeout_s):
        parsed = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parsed.query))
        self.gets.append((parsed.path, q))
        if parsed.path == aes.USER_TRADES_PATH:
            start, end = int(q["startTime"]), int(q["endTime"])
            rows = [t for t in self.trades if t["symbol"] == q["symbol"] and start <= t["time"] <= end]
            return 200, json.dumps(rows[: int(q["limit"])])
        if parsed.path == aes.COMMISSION_RATE_PATH:
            return 200, json.dumps({"symbol": q["symbol"], "makerCommissionRate": "0.000200",
                                    "takerCommissionRate": "0.000500"})
        return 404, "{}"

    def stream(self, method, url, headers, timeout_s):
        self.stream_calls.append((method, url, dict(headers)))
        return 200, json.dumps({"listenKey": "LK1"} if method in ("POST", "PUT") else {})


def _client(rest: FakeRest) -> aes.AccountEventClient:
    return aes.AccountEventClient(credentials=BinanceCredentials(api_key="k", api_secret="s", environment="demo"),
                                  base_url=DEMO, transport=rest.get, stream_transport=rest.stream,
                                  clock_ms=lambda: 1794012400000, sleep=lambda s: None)


def test_the_client_refuses_every_endpoint_outside_its_read_only_allowlist():
    rest = FakeRest()
    client = _client(rest)
    with pytest.raises(BinanceIncomeError, match="FORBIDDEN"):
        client._signed_get("/fapi/v1/order", {"symbol": "SOLUSDT"})
    with pytest.raises(BinanceIncomeError, match="FORBIDDEN"):
        client._user_stream_request("POST", "/fapi/v1/order")
    with pytest.raises(BinanceIncomeError, match="FORBIDDEN"):
        client._user_stream_request("GET", aes.LISTEN_KEY_PATH)
    assert rest.gets == [] and rest.stream_calls == []


def test_listen_key_calls_carry_the_api_key_and_never_the_secret():
    rest = FakeRest()
    client = _client(rest)
    assert client.start_user_stream() == "LK1"
    client.keepalive_user_stream()
    method, url, headers = rest.stream_calls[0]
    assert (method, url) == ("POST", f"{DEMO}{aes.LISTEN_KEY_PATH}")
    assert headers == {"X-MBX-APIKEY": "k"} and "signature" not in url
    assert [c[0] for c in rest.stream_calls] == ["POST", "PUT"]


def test_user_trades_and_commission_rates_are_signed_reads():
    rest = FakeRest(trades=[_user_trade(7001)])
    client = _client(rest)
    rows = client.fetch_user_trades("SOLUSDT", start_ms=1794000000000, end_ms=1794012400000)
    assert [r["id"] for r in rows] == [7001]
    rate = client.fetch_commission_rate("SOLUSDC")
    assert (rate["symbol"], rate["makerCommissionRate"]) == ("SOLUSDC", "0.000200")
    assert all("signature" in urllib.parse.urlencode(q) for _, q in rest.gets)


def test_user_stream_urls_use_the_private_route_of_each_environment():
    assert aes.user_stream_url("mainnet", "LK1") == "wss://fstream.binance.com/private/ws/LK1"
    assert aes.user_stream_url("demo", "LK1") == "wss://demo-fstream.binance.com/private/ws/LK1"
    with pytest.raises(ValueError):
        aes.user_stream_url("testnet", "LK1")


# ---------------------------------------------------------------- backfill


DAY_MS = 24 * 3600 * 1000


def test_backfill_splits_long_gaps_into_windows_of_at_most_seven_days(tmp_path):
    end = 1794012400000
    rest = FakeRest(trades=[_user_trade(1, time_ms=end - 9 * DAY_MS), _user_trade(2, time_ms=end - DAY_MS)])
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    result = aes.backfill(_client(rest), journal, ["SOLUSDT"], start_ms=end - 10 * DAY_MS, end_ms=end,
                          received_at=RECEIVED)
    windows = [(int(q["startTime"]), int(q["endTime"])) for p, q in rest.gets if p == aes.USER_TRADES_PATH]
    assert len(windows) == 2 and all(b - a <= 7 * DAY_MS for a, b in windows)
    assert windows[0][0] == end - 10 * DAY_MS and windows[-1][1] == end
    assert (result["inserted"], {f.trade_id for f in journal.fills()}) == (2, {"1", "2"})


def test_backfill_pages_through_a_full_window(tmp_path):
    end = 1794012400000
    rest = FakeRest(trades=[_user_trade(i, time_ms=end - 1000 + i) for i in range(1, 6)])
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    aes.backfill(_client(rest), journal, ["SOLUSDT"], start_ms=end - DAY_MS, end_ms=end, received_at=RECEIVED,
                 limit=2)
    assert {f.trade_id for f in journal.fills()} == {"1", "2", "3", "4", "5"}


# ---------------------------------------------------------------- stream sessions


class FakeConnection:
    def __init__(self, messages):
        self.messages = list(messages)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def recv(self):
        if not self.messages:
            raise ConnectionError("closed by venue")
        item = self.messages.pop(0)
        if isinstance(item, BaseException):
            raise item
        if callable(item):  # a probe: look at the state, then behave like an idle second
            item()
            raise TimeoutError()
        return item


def _stream(tmp_path, rest, sessions, *, monotonic=None, on_first_connect=None):
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    urls = []

    def connect(url):
        urls.append(url)
        if len(urls) == 1 and on_first_connect:
            on_first_connect()
        return FakeConnection(sessions.pop(0))

    stream = aes.AccountEventStream(client=_client(rest), journal=journal, environment="demo",
                                    symbols=lambda: ["SOLUSDT"], state_dir=tmp_path, connect=connect,
                                    start_ms=1794012000000, clock_ms=lambda: 1794012400000,
                                    monotonic=monotonic or (lambda: 0.0), sleep=lambda s: asyncio.sleep(0))
    return stream, journal, urls


def test_a_dropped_connection_is_reopened_and_the_gap_is_filled_from_rest(tmp_path):
    rest = FakeRest()  # no fills yet when the first session backfills

    def trades_happen():  # 7001 arrives on the stream; 7002 fills while the connection is down
        rest.trades.extend([_user_trade(7001), _user_trade(7002, time_ms=1794012350000)])

    stream, journal, urls = _stream(tmp_path, rest, [[_trade_update(7001)], []], on_first_connect=trades_happen)
    asyncio.run(stream.run(max_sessions=2))
    assert {(f.trade_id, f.source) for f in journal.fills()} == {("7001", "stream"), ("7002", "rest_backfill")}
    assert urls == ["wss://demo-fstream.binance.com/private/ws/LK1"] * 2
    status = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert (status["sessions"], status["reconnects"], status["last_backfill"]["inserted"]) == (2, 1, 1)
    assert status["fills_by_source"] == {"rest_backfill": 1, "stream": 1}


def test_an_idle_connection_keeps_its_listen_key_alive(tmp_path):
    rest = FakeRest()
    ticks = iter([0.0, 0.0, 1900.0, 1900.0, 1900.0, 1900.0])
    stream, journal, urls = _stream(tmp_path, rest, [[TimeoutError(), TimeoutError()]],
                                    monotonic=lambda: next(ticks, 1900.0))
    asyncio.run(stream.run(max_sessions=1))
    assert [c[0] for c in rest.stream_calls] == ["POST", "PUT"]  # one keepalive after 30 idle minutes


def _cli():
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("account_event_stream_cli",
                                                  root / "scripts/ops/account_event_stream.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_lists_venue_fills_the_journal_lacks_and_exits_1(tmp_path, monkeypatch, capsys):
    from datetime import datetime, timezone

    cli = _cli()
    data = tmp_path / "data"
    journal = aes.AccountEventJournal(data / "account_events" / "demo" / "account_events.db")
    journal.record_message(_trade_update(7001), received_at=RECEIVED)
    rest = FakeRest(trades=[_user_trade(7001), _user_trade(7002, time_ms=1794012350000)])
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(rest))
    monkeypatch.setattr(cli, "utcnow", lambda: datetime(2026, 11, 8, tzinfo=timezone.utc))
    assert cli.main(["check", "--env", "demo", "--since", "2026-11-06", "--data-dir", str(data)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert (report["missing"], report["unexpected"], report["matched"]) == ([["SOLUSDT", "7002"]], [], 1)


def test_fees_writes_the_account_rates_and_never_the_key(tmp_path, monkeypatch):
    cli = _cli()
    data = tmp_path / "data"
    rest = FakeRest()
    client = aes.AccountEventClient(credentials=BinanceCredentials(api_key="APIKEY-SECRET-XYZ", api_secret="S3CR3T",
                                                                   environment="mainnet"),
                                    base_url="https://fapi.binance.com", transport=rest.get,
                                    clock_ms=lambda: 1794012400000, sleep=lambda s: None)
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: client)
    code = cli.main(["fees", "--env", "mainnet", "--confirm-live", "--symbols", "SOLUSDT", "SOLUSDC",
                     "--data-dir", str(data)])
    assert code == 0
    text = (data / "account_events" / "mainnet" / "commission_rates.json").read_text(encoding="utf-8")
    rates = {r["symbol"]: r["makerCommissionRate"] for r in json.loads(text)["rates"]}
    assert rates == {"SOLUSDT": "0.000200", "SOLUSDC": "0.000200"}
    assert "APIKEY-SECRET-XYZ" not in text and "S3CR3T" not in text


def test_an_idle_connection_keeps_its_status_fresh(tmp_path):
    # the daily report treats a status older than an hour as a stopped stream, so idle seconds must refresh it
    rest = FakeRest()
    journal = aes.AccountEventJournal(tmp_path / "events.db")
    ticks = iter(range(1794012400000, 1794012400000 + 10**9, 60_000))
    seen = []

    def probe():
        seen.append(json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))["updated_at"])

    stream = aes.AccountEventStream(client=_client(rest), journal=journal, environment="demo",
                                    symbols=lambda: ["SOLUSDT"], state_dir=tmp_path,
                                    connect=lambda url: FakeConnection([TimeoutError(), probe, TimeoutError(), probe]),
                                    start_ms=1794012000000, clock_ms=lambda: next(ticks),
                                    monotonic=lambda: 0.0, sleep=lambda s: asyncio.sleep(0))
    asyncio.run(stream.run(max_sessions=1))
    assert len(seen) == 2 and seen[0] < seen[1]  # refreshed while nothing arrived


def test_a_listen_key_expiry_ends_the_session_and_a_new_key_is_requested(tmp_path):
    rest = FakeRest()
    expired = json.dumps({"e": "listenKeyExpired", "E": 1794012310130, "listenKey": "LK1"})
    stream, journal, urls = _stream(tmp_path, rest, [[expired, _trade_update(9)], []])
    asyncio.run(stream.run(max_sessions=2))
    assert [c[0] for c in rest.stream_calls].count("POST") == 2
    assert journal.fills() == []  # nothing is read after the expiry on that connection
