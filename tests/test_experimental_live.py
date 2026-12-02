"""Experimental live trader of the H-LOWVOL-1W book (owner exception EXPERIMENTAL-LIVE-2026-11-04, option A):
bounded by the signed scope, isolated margin at leverage 3, own positions only, differences only."""
from __future__ import annotations

import json
import sqlite3
import urllib.parse
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application import experimental_live as xl

NOW = datetime(2026, 11, 9, 1, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]
_LOAD_SCOPE = xl.load_scope  # the signed scope as written (the autouse fixture below trims it for most tests)


@pytest.fixture(autouse=True)
def _single_book_unless_a_test_declares_strategies(monkeypatch):
    """The signed scope declares S1 and S2 for demo (CHG-2026-11-032); the tests of the single book keep it single.
    It names the trading runtime's Kill Switch store too (CHG-2026-11-064) and target_council_30 + dynamic_leverage
    (CHG-2026-11-070): tests that exercise those read ``_LOAD_SCOPE`` or override explicitly."""
    real = xl.load_scope
    monkeypatch.setattr(
        xl,
        "load_scope",
        lambda *a, **kw: replace(
            real(*a, **kw),
            sleeves=(),
            kill_switch=None,
            universe_source="crypto_index_20",
            dynamic_leverage=False,
            max_symbol_leverage=None,
        ),
    )


def _scope(**over):
    return xl.ExperimentalScope(**{**xl.load_scope(now=NOW, environment="demo").__dict__, **over})


class FakeVenue:
    """Minimal USD-M venue: positions, filters, marks; records every signed POST."""

    def __init__(self, *, hedge=False, positions=None, balance=1000.0, prev_close=None):
        self.hedge = hedge
        self.pos = dict(positions or {})  # symbol -> (amount, side) ; side BOTH/LONG/SHORT
        self.posts: list[tuple[str, dict]] = []
        self.marks = {"ETHUSDT": 2000.0, "SOLUSDT": 100.0, "UNIUSDT": 5.0, "WLDUSDT": 1.0, "TRXUSDT": 0.2}
        self.balance = balance
        self.prev_close = dict(prev_close or {})  # symbol -> yesterday's close (default: the mark)
        self.status: dict[str, str] = {}  # symbol -> venue status (default TRADING)
        self.onboard: dict[str, int] = {}  # symbol -> onboardDate ms
        self.income: list[dict] = []
        self.orders: dict[str, dict] = {}  # client order id -> ack
        self.algo: list[dict] = []  # open conditional (algo) orders
        self.deletes: list[str] = []  # symbols whose algo open orders were cancelled
        self.server_ms: int | None = None  # set: signed calls outside 5 s of it are refused (-1021)

    def __call__(self, method, url, headers):
        parsed = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parsed.query))
        path = parsed.path
        if method == "GET" and path == "/fapi/v2/balance":
            return 200, json.dumps([{"asset": "BNB", "availableBalance": "1", "balance": "1"},
                                    {"asset": "USDT", "availableBalance": str(self.balance),
                                     "balance": str(self.balance + 30.0)}])
        if method == "GET" and path == "/fapi/v1/klines":
            close = self.prev_close.get(q["symbol"], self.marks.get(q["symbol"], 1.0))
            return 200, json.dumps([[0, "1", "1", "1", str(close), "1", 86399999],
                                    [86400000, "1", "1", "1", "1", "1", 172799999]])
        if method == "GET" and path == "/fapi/v1/positionSide/dual":
            return 200, json.dumps({"dualSidePosition": self.hedge})
        if method == "GET" and path == "/fapi/v1/exchangeInfo":
            syms = [{"symbol": s, "filters": [{"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"},
                                              {"filterType": "MIN_NOTIONAL", "notional": "20" if s == "ETHUSDT" else "5"},
                                              {"filterType": "PRICE_FILTER", "tickSize": "0.001"}],
                     "status": self.status.get(s, "TRADING"), "quoteAsset": "USDT",
                     "contractType": "PERPETUAL", "underlyingType": "INDEX" if s == "ALLUSDT" else "COIN",
                     "onboardDate": self.onboard.get(s, 1_600_000_000_000)}
                    for s in self.marks]
            return 200, json.dumps({"symbols": syms})
        if method == "GET" and path == "/fapi/v1/premiumIndex":
            return 200, json.dumps([{"symbol": s, "markPrice": str(p)} for s, p in self.marks.items()])
        if method == "GET" and path == "/fapi/v2/positionRisk":
            rows = [{"symbol": s, "positionAmt": str(a), "positionSide": side, "entryPrice": str(self.marks.get(s, 1)),
                     "markPrice": str(self.marks.get(s, 1)), "unRealizedProfit": "0", "marginType": "isolated",
                     "leverage": "3"} for s, (a, side) in self.pos.items()]
            return 200, json.dumps(rows)
        if method == "GET" and path == "/fapi/v1/income":
            return 200, json.dumps(self.income)
        if method == "GET" and path == "/fapi/v1/time":
            return 200, json.dumps({"serverTime": self.server_ms})
        if self.server_ms is not None and "timestamp" in q and abs(int(q["timestamp"]) - self.server_ms) > 5000:
            return 400, json.dumps({"code": -1021, "msg": "Timestamp for this request is outside of the recvWindow."})
        if method == "GET" and path == "/fapi/v1/order":
            known = self.orders.get(q["origClientOrderId"])
            return (200, json.dumps(known)) if known else (400, json.dumps({"code": -2013, "msg": "Order does not exist."}))
        if method == "DELETE" and path == "/fapi/v1/algoOpenOrders":
            self.deletes.append(q["symbol"])
            self.algo = [a for a in self.algo if a["symbol"] != q["symbol"]]
            return 200, json.dumps({"code": 200, "msg": "The operation of cancel all open order is done."})
        if method == "POST" and path == "/fapi/v1/algoOrder":
            self.algo.append(dict(q))
            return 200, json.dumps({"algoId": len(self.algo), "clientAlgoId": q["clientAlgoId"], "algoStatus": "NEW"})
        if method == "POST":
            self.posts.append((path, q))
            if path == "/fapi/v1/marginType":
                return 400, json.dumps({"code": -4046, "msg": "No need to change margin type."})
            if path == "/fapi/v1/order":
                qty = float(q["quantity"]) * (1 if q["side"] == "BUY" else -1)
                sym = q["symbol"]
                amount, side = self.pos.get(sym, (0.0, "BOTH"))
                self.pos[sym] = (amount + qty, side)
                ack = {"orderId": len(self.posts), "status": "FILLED", "executedQty": q["quantity"],
                       "avgPrice": str(self.marks[sym]), "clientOrderId": q["newClientOrderId"]}
                self.orders[q["newClientOrderId"]] = ack
                return 200, json.dumps(ack)
            return 200, json.dumps({"ok": True})
        return 404, "{}"


def _client(venue):
    return xl.ExperimentalFuturesClient(api_key="k", api_secret="s", base_url="https://demo-fapi.binance.com",
                                        request=venue, clock_ms=lambda: 1_790_000_000_000)


def test_scope_is_the_signed_exception():
    scope = xl.load_scope(now=NOW, environment="demo")
    assert scope.exception_id == "EXPERIMENTAL-LIVE-2026-11-05-UNATTENDED"  # HG-UNATTENDED-1105
    # gross 240 -> 110 on 2026-11-06 (owner: target-volatility sizing, CHG-2026-11-030)
    assert (scope.equity_usdt, scope.gross_cap_usdt, scope.symbol_leverage, scope.margin_type) == (120.0, 110.0, 3, "ISOLATED")
    assert scope.approved_by == "IneffableGS" and "BTCUSDT" in scope.excluded_symbols
    assert scope.mainnet_unattended and scope.unattended_requires_prior_attended_rebalance
    assert (scope.warning_loss_usdt, scope.max_run_notional_usdt, scope.max_run_orders, scope.max_price_deviation,
            scope.consecutive_failure_limit, scope.monitor_max_age_minutes) == (20.0, 240.0, 40, 0.15, 2, 30)
    xl.load_scope(now=datetime(2026, 12, 5, tzinfo=timezone.utc), environment="mainnet")  # the 11-04 scope ended 12-04
    with pytest.raises(xl.ExperimentalLiveError, match="EXPIRED"):
        xl.load_scope(now=datetime(2027, 2, 1, tzinfo=timezone.utc), environment="demo")
    with pytest.raises(xl.ExperimentalLiveError, match="ENVIRONMENT"):
        xl.load_scope(now=NOW, environment="testnet")


def test_plan_trades_differences_reduces_first_and_respects_minimums():
    venue = FakeVenue(positions={"ETHUSDT": (0.01, "BOTH"), "UNIUSDT": (-2.0, "BOTH")})
    client = _client(venue)
    plan = xl.plan_rebalance(client, {"ETHUSDT": 50.0, "SOLUSDT": 40.0, "UNIUSDT": -4.0, "TRXUSDT": -3.0},
                             scope=_scope(), own_symbols={"ETHUSDT", "UNIUSDT"})
    by_symbol = {o.symbol: o for o in plan.orders}
    # 20 -> 50 USDT: buy 0.015 (30 USDT, above ETH's 20 USDT minimum order)
    assert by_symbol["ETHUSDT"].side == "BUY" and Decimal(by_symbol["ETHUSDT"].quantity) == Decimal("0.015")
    assert by_symbol["SOLUSDT"].side == "BUY" and Decimal(by_symbol["SOLUSDT"].quantity) == Decimal("0.4")
    assert by_symbol["UNIUSDT"].side == "BUY" and by_symbol["UNIUSDT"].reduce_only  # short of 10 -> 4 USDT: reduce 1.2
    assert "TRXUSDT" not in by_symbol and any("TRXUSDT" in n for n in plan.notes)  # 3 USDT below the 5 USDT minimum
    reduces = [o.purpose for o in plan.orders]
    assert reduces.index("reduce") < reduces.index("increase")


def test_foreign_positions_and_excluded_symbols_are_never_touched():
    venue = FakeVenue(positions={"SOLUSDT": (1.0, "BOTH")})  # opened by someone else
    plan = xl.plan_rebalance(_client(venue), {"SOLUSDT": -40.0, "BTCUSDT": 50.0, "ETHUSDT": 30.0}, scope=_scope(),
                             own_symbols=set())
    symbols = {o.symbol for o in plan.orders}
    assert symbols == {"ETHUSDT"}
    assert any("SOLUSDT" in n and "foreign" in n for n in plan.notes)
    assert any("BTCUSDT" in n for n in plan.notes)


def test_caps_scale_the_book_down():
    plan = xl.plan_rebalance(_client(FakeVenue()), {"ETHUSDT": 150.0, "SOLUSDT": 150.0}, scope=_scope(),
                             own_symbols=set())
    notional = sum(o.notional_usdt for o in plan.orders)
    assert notional <= 200.0 + 1e-6  # per-symbol cap 100 each, inside the 240 gross cap


def test_hedge_mode_uses_position_side_instead_of_reduce_only():
    venue = FakeVenue(hedge=True, positions={"UNIUSDT": (-2.0, "SHORT")})
    plan = xl.plan_rebalance(_client(venue), {"UNIUSDT": 0.0, "SOLUSDT": -40.0}, scope=_scope(),
                             own_symbols={"UNIUSDT"})
    by_symbol = {o.symbol: o for o in plan.orders}
    assert (by_symbol["UNIUSDT"].side, by_symbol["UNIUSDT"].position_side) == ("BUY", "SHORT")
    assert (by_symbol["SOLUSDT"].side, by_symbol["SOLUSDT"].position_side) == ("SELL", "SHORT")
    assert not by_symbol["UNIUSDT"].reduce_only  # Binance rejects reduceOnly in hedge mode


def test_execute_sets_isolated_margin_and_leverage_before_opening(tmp_path):
    venue = FakeVenue()
    client = _client(venue)
    plan = xl.plan_rebalance(client, {"SOLUSDT": 40.0}, scope=_scope(), own_symbols=set())
    acks = xl.execute_plan(client, plan, scope=_scope(), state_dir=tmp_path)
    paths = [p for p, _ in venue.posts]
    assert paths == ["/fapi/v1/marginType", "/fapi/v1/leverage", "/fapi/v1/order"]
    assert venue.posts[0][1]["marginType"] == "ISOLATED" and venue.posts[1][1]["leverage"] == "3"
    assert acks[0]["clientOrderId"].startswith("sfx-")
    assert (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").count("\n") == 1


def test_a_strategy_may_open_its_symbols_at_their_own_isolated_leverage(tmp_path):
    # S4 (CHG-2026-11-038): the short of a new perpetual and the hedge at 2x, inside the scope's 1..3
    venue = FakeVenue()
    client = _client(venue)
    plan = xl.plan_rebalance(client, {"SOLUSDT": -40.0, "UNIUSDT": 20.0}, scope=_scope(), own_symbols=set())
    assert xl.required_margin_usdt(plan, _scope(), leverage={"SOLUSDT": 2}) == pytest.approx(40.0 / 2 + 20.0 / 3)
    xl.execute_plan(client, plan, scope=_scope(), state_dir=tmp_path, leverage={"SOLUSDT": 2})
    set_to = {q["symbol"]: q["leverage"] for p, q in venue.posts if p == "/fapi/v1/leverage"}
    assert set_to == {"SOLUSDT": "2", "UNIUSDT": "3"}  # the scope's leverage where none is given
    with pytest.raises(xl.ExperimentalLiveError, match="LEVERAGE"):
        xl.execute_plan(client, plan, scope=_scope(), state_dir=tmp_path, leverage={"SOLUSDT": 5})


def test_the_client_reads_the_wallet_balance_and_the_contract_list():
    venue = FakeVenue(balance=150.0)
    client = _client(venue)
    assert client.wallet_balance_usdt() == pytest.approx(180.0)  # wallet, not just the free part
    rows = client.contracts()
    assert {r["symbol"] for r in rows} >= {"SOLUSDT"} and all("contractType" in r for r in rows)


# ------------------- the direct route to Binance fails at times (8 monitor outages on 2026-11-05/06): a second route


def _eof(*_):
    import ssl
    import urllib.error

    raise urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol"))


def _routed(direct, fallback=None, clock=lambda: 1_790_000_000_000):
    return xl.ExperimentalFuturesClient(api_key="k", api_secret="s", base_url="https://fapi.binance.com",
                                        request=direct, fallback_request=fallback, clock_ms=clock,
                                        sleep=lambda s: None)


def test_a_read_whose_connection_failed_goes_through_the_second_route():
    import urllib.error

    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    routes = []

    def proxied(method, url, headers):
        routes.append("proxy")
        return venue(method, url, headers)

    assert [p.symbol for p in _routed(_eof, proxied).positions()] == ["SOLUSDT"] and routes == ["proxy"]
    with pytest.raises(urllib.error.URLError):
        _routed(_eof).positions()  # without a second route the failure surfaces as before


def test_an_order_whose_connection_failed_is_looked_up_before_it_is_sent_again():
    venue = FakeVenue()
    ack = _routed(_eof, venue).create_order(symbol="SOLUSDT", side="BUY", quantity="0.4", position_side="BOTH",
                                            reduce_only=False, client_order_id="sfx-a-0")
    assert ack["clientOrderId"] == "sfx-a-0" and len(venue.orders) == 1  # not there: sent once on the second route

    def reached_then_dropped(method, url, headers):  # the venue got it, the answer was lost
        venue(method, url, headers)
        _eof()

    venue2 = FakeVenue()
    venue = venue2
    ack = _routed(reached_then_dropped, venue2).create_order(symbol="SOLUSDT", side="BUY", quantity="0.4",
                                                             position_side="BOTH", reduce_only=False,
                                                             client_order_id="sfx-b-0")
    assert ack["clientOrderId"] == "sfx-b-0" and [p for p, _ in venue2.posts] == ["/fapi/v1/order"]  # never twice


def test_reads_alternate_the_routes_up_to_four_attempts_and_count_them():
    # measured 2026-11-06: fapi.binance.com answered 1 of 15 direct and 7 of 15 through the proxy
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    tries = {"proxy": 0}

    def flaky_proxy(method, url, headers):
        tries["proxy"] += 1
        if tries["proxy"] == 1:
            _eof()
        return venue(method, url, headers)

    client = _routed(_eof, flaky_proxy)
    assert [p.symbol for p in client.positions()] == ["SOLUSDT"]  # direct, proxy, direct failed; proxy answered
    assert dict(client.route_stats) == {"direct_fail": 2, "fallback_fail": 1, "fallback_ok": 1}


def test_when_every_attempt_fails_the_error_names_each_route():
    client = _routed(_eof, _eof)
    with pytest.raises(xl.ExperimentalLiveError, match="VENUE_UNREACHABLE") as err:
        client.positions()
    assert "direct" in str(err.value) and "fallback" in str(err.value)


def test_a_timestamp_outside_the_window_resyncs_the_clock_once():
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    venue.server_ms = 1_790_000_012_000  # the local clock is 12 s behind
    client = _routed(venue)
    assert [p.symbol for p in client.positions()] == ["SOLUSDT"]
    assert [p.symbol for p in client.positions()] == ["SOLUSDT"]  # the offset is kept


# ---------------------- exchange-side exits (owner 2026-11-06: "我需要按一定规则、策略自动平仓"; CHG-2026-11-045)


def test_an_exit_order_is_a_conditional_algo_order_closing_the_position_at_the_mark():
    venue = FakeVenue()
    client = _client(venue)
    client.create_exit_order(symbol="UNIUSDT", kind="stop", side="BUY", trigger_price="6.001", client_algo_id="sfx-xs-1")
    client.create_exit_order(symbol="UNIUSDT", kind="take", side="BUY", trigger_price="4.000", client_algo_id="sfx-xt-1")
    stop, take = venue.algo
    assert (stop["algoType"], stop["type"], stop["side"], stop["triggerPrice"]) == ("CONDITIONAL", "STOP_MARKET", "BUY",
                                                                                    "6.001")
    assert take["type"] == "TAKE_PROFIT_MARKET" and take["clientAlgoId"] == "sfx-xt-1"
    assert all((a["workingType"], a["closePosition"], a["priceProtect"]) == ("MARK_PRICE", "true", "true")
               for a in venue.algo) and "quantity" not in stop and "reduceOnly" not in stop
    client.cancel_exit_orders("UNIUSDT")
    assert venue.algo == [] and venue.deletes == ["UNIUSDT"]
    assert client.filters()["UNIUSDT"].tick == Decimal("0.001")


def test_exit_orders_follow_the_levels_rounded_to_the_tick():
    from sigforge.application import leg_exits as lx

    spec = lx.parse_exit_spec({"environments": ["mainnet"], "exchange_environments": ["mainnet"], "legs": "short",
                               "stop_sigma": 2.0, "take_sigma": 2.0})
    state = lx.set_levels({"UNIUSDT": -20.0}, {"UNIUSDT": 5.0}, {"UNIUSDT": 0.1234}, spec,
                          at=datetime(2026, 11, 9, 1, tzinfo=timezone.utc), plan_id="p")
    orders = lx.exit_orders(state, {"UNIUSDT": Decimal("0.001")}, prefix="sfx", tag="x2611090100")
    assert [(o["kind"], o["side"], o["trigger_price"]) for o in orders] == [("stop", "BUY", "6.234"), ("take", "BUY", "3.766")]
    assert all(len(o["client_algo_id"]) <= 36 for o in orders) and spec.exchange_side("mainnet")


# --------------------------------------- the signed scope expires (owner 2026-11-06: "授权到期后没人管仓位的问题要解决")


AFTER = datetime(2027, 2, 1, 1, 0, tzinfo=timezone.utc)  # the 2026-11-05 scope ends 2027-01-31T23:59:59Z


def test_reduce_only_paths_can_read_an_expired_scope_new_risk_cannot():
    with pytest.raises(xl.ExperimentalLiveError, match="EXPIRED"):
        xl.load_scope(now=AFTER, environment="demo")
    scope = xl.load_scope(now=AFTER, environment="demo", allow_expired=True)
    assert scope.is_expired(AFTER) and not scope.is_expired(NOW)


def _owned_demo(tmp_path, monkeypatch, *, now, positions=(("SOLUSDT", 0.4), ("UNIUSDT", -2.0))):
    cli = _cli()
    venue = FakeVenue(positions={s: (a, "BOTH") for s, a in positions})
    sd = tmp_path / "experimental_live" / "demo"
    sd.mkdir(parents=True)
    (sd / "ledger.jsonl").write_text("".join(json.dumps(
        {"at": "2026-11-04T15:16:40+00:00", "order": {"symbol": s}, "ack": {"status": "FILLED"}}) + "\n"
        for s, _ in positions), encoding="utf-8")
    alerts = []
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(venue))
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -1.0)
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body, occurrence=None: alerts.append((env, state)))
    monkeypatch.setattr(cli, "utcnow", lambda: now)
    return cli, venue, sd, alerts


def test_after_the_scope_expires_the_monitor_closes_every_position_once(tmp_path, monkeypatch):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=AFTER)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 3
    sent = {(q["symbol"], q["side"], q.get("reduceOnly")) for p, q in venue.posts if p == "/fapi/v1/order"}
    assert sent == {("SOLUSDT", "SELL", "true"), ("UNIUSDT", "BUY", "true")}
    assert "expired" in (sd / "STOP").read_text(encoding="utf-8") and alerts == [("demo", "scope_expired")]
    venue.posts.clear()
    alerts.clear()
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0  # nothing left, no repeat
    assert [p for p, _ in venue.posts] == [] and alerts == []


def test_the_owner_can_still_flatten_after_the_scope_expires(tmp_path, monkeypatch):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=AFTER)
    assert cli.main(["flatten", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert {q["symbol"] for p, q in venue.posts if p == "/fapi/v1/order"} == {"SOLUSDT", "UNIUSDT"}


def test_the_monitor_reminds_the_owner_before_the_scope_expires(tmp_path, monkeypatch):
    six_days = datetime(2027, 1, 26, 1, 0, tzinfo=timezone.utc)
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=six_days)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert alerts == [("demo", "scope_expiring")] and [p for p, _ in venue.posts] == []
    alerts.clear()
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert alerts == []  # once per threshold (14, 7 and 1 days)
    monkeypatch.setattr(cli, "utcnow", lambda: datetime(2027, 1, 31, 6, 0, tzinfo=timezone.utc))
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert alerts == [("demo", "scope_expiring")]


def test_stop_flattens_everything_the_trader_owns(tmp_path):
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH"), "UNIUSDT": (-2.0, "BOTH"), "TRXUSDT": (10.0, "BOTH")})
    client = _client(venue)
    plan = xl.flatten_plan(client, own_symbols={"SOLUSDT", "UNIUSDT"})
    assert {(o.symbol, o.side, o.reduce_only) for o in plan.orders} == {("SOLUSDT", "SELL", True),
                                                                       ("UNIUSDT", "BUY", True)}
    assert xl.stop_reached(-30.0, _scope()) and not xl.stop_reached(-29.99, _scope())


def test_kill_switch_file_refuses_new_risk(tmp_path):
    (tmp_path / "STOP").write_text("owner", encoding="utf-8")
    venue = FakeVenue()
    client = _client(venue)
    plan = xl.plan_rebalance(client, {"SOLUSDT": 40.0}, scope=_scope(), own_symbols=set())
    with pytest.raises(xl.ExperimentalLiveError, match="KILL_SWITCH"):
        xl.execute_plan(client, plan, scope=_scope(), state_dir=tmp_path)
    assert venue.posts == []


def test_an_increase_below_the_symbol_minimum_is_skipped():
    venue = FakeVenue(positions={"ETHUSDT": (0.01, "BOTH")})
    plan = xl.plan_rebalance(_client(venue), {"ETHUSDT": 30.0}, scope=_scope(), own_symbols={"ETHUSDT"})
    assert plan.orders == () and any("ETHUSDT" in n for n in plan.notes)  # +10 USDT < 20 USDT minimum


def _cli():
    import importlib.util

    spec = importlib.util.spec_from_file_location("experimental_trader", ROOT / "scripts/ops/experimental_trader.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _NoTty:
    def isatty(self):
        return False


def test_mainnet_approval_needs_an_interactive_owner():
    cli = _cli()
    assert cli.owner_confirms("202611090030", env="demo", stdin=_NoTty()) is True
    assert cli.owner_confirms("202611090030", env="mainnet", stdin=_NoTty()) is False


class _ClosedSymbolVenue(FakeVenue):
    """PUMPUSDT on the demo venue, 2026-11-04: listed TRADING but opening is refused (-4140)."""

    def __call__(self, method, url, headers):
        if method == "POST" and "/fapi/v1/order" in url and "symbol=WLDUSDT" in url:
            self.posts.append(("/fapi/v1/order", {"symbol": "WLDUSDT"}))
            return 400, json.dumps({"code": -4140, "msg": "Invalid symbol status for opening position."})
        return super().__call__(method, url, headers)


def test_a_symbol_closed_for_opening_is_skipped_and_the_plan_continues(tmp_path):
    venue = _ClosedSymbolVenue()
    client = _client(venue)
    plan = xl.plan_rebalance(client, {"SOLUSDT": 40.0, "WLDUSDT": -12.0, "UNIUSDT": -10.0}, scope=_scope(),
                             own_symbols=set())
    acks = xl.execute_plan(client, plan, scope=_scope(), state_dir=tmp_path)
    assert {a["symbol"] for a in acks} == {"SOLUSDT", "UNIUSDT"}
    lines = [json.loads(x) for x in (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(r.get("skipped") and r["order"]["symbol"] == "WLDUSDT" for r in lines)


def test_non_trading_symbols_are_skipped_when_planning():
    class Settling(FakeVenue):
        def __call__(self, method, url, headers):
            status, body = super().__call__(method, url, headers)
            if "/fapi/v1/exchangeInfo" in url:
                data = json.loads(body)
                for s in data["symbols"]:
                    s["status"] = "SETTLING" if s["symbol"] == "TRXUSDT" else "TRADING"
                body = json.dumps(data)
            return status, body

    plan = xl.plan_rebalance(_client(Settling()), {"TRXUSDT": -20.0, "SOLUSDT": 40.0}, scope=_scope(),
                             own_symbols=set())
    assert {o.symbol for o in plan.orders} == {"SOLUSDT"} and any("TRXUSDT" in n for n in plan.notes)


def test_own_symbols_come_from_the_order_ledger(tmp_path):
    cli = _cli()
    (tmp_path / "ledger.jsonl").write_text("\n".join(json.dumps(r) for r in (
        {"at": "2026-11-04T15:16:40+00:00", "order": {"symbol": "BNBUSDT"}, "ack": {"status": "FILLED"}},
        {"at": "2026-11-04T15:16:41+00:00", "order": {"symbol": "PUMPUSDT"}, "error": "HTTP_400"},
        {"at": "2026-11-04T15:16:42+00:00", "order": {"symbol": "WLDUSDT"}, "skipped": "-4140"},
    )) + "\n", encoding="utf-8")
    own, start_ms = cli.ledger_ownership(tmp_path)
    assert own == {"BNBUSDT"} and start_ms == 1793805400000


def test_monitor_flattens_and_alerts_when_the_stop_is_reached(tmp_path, monkeypatch):
    cli = _cli()
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH"), "UNIUSDT": (-2.0, "BOTH")})
    client = _client(venue)
    sd = tmp_path / "experimental_live" / "demo"
    sd.mkdir(parents=True)
    (sd / "ledger.jsonl").write_text("\n".join(json.dumps(
        {"at": "2026-11-04T15:16:40+00:00", "order": {"symbol": s}, "ack": {"status": "FILLED"}})
        for s in ("SOLUSDT", "UNIUSDT")) + "\n", encoding="utf-8")
    alerts = []
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: client)
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -31.0)
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body, occurrence=None: alerts.append((env, state)))
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 3
    assert (sd / "STOP").exists() and alerts == [("demo", "stopped")]
    sent = [q for p, q in venue.posts if p == "/fapi/v1/order"]
    assert {(q["symbol"], q["side"], q.get("reduceOnly")) for q in sent} == {("SOLUSDT", "SELL", "true"),
                                                                            ("UNIUSDT", "BUY", "true")}


def test_each_monitor_run_records_how_the_routes_fared(tmp_path, monkeypatch):
    cli = _cli()
    venue = FakeVenue()
    calls = {"n": 0}

    def direct(method, url, headers):
        calls["n"] += 1
        if calls["n"] == 1:
            _eof()
        return venue(method, url, headers)

    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _routed(direct, venue))
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    sd = tmp_path / "experimental_live" / "demo"
    rows = [json.loads(x) for x in (sd / "routes.jsonl").read_text(encoding="utf-8").splitlines()]
    assert (rows[-1]["direct_fail"], rows[-1]["fallback_ok"], rows[-1]["result"]) == (1, 1, "ok")
    assert json.loads((sd / "status.json").read_text(encoding="utf-8"))["routes"]["direct_fail"] == 1


def test_monitor_failure_alerts(tmp_path, monkeypatch):
    cli = _cli()

    def broken(env, confirm_live):
        raise RuntimeError("venue unreachable")

    alerts = []
    monkeypatch.setattr(cli, "make_client", broken)
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body, occurrence=None: alerts.append((env, state)))
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 2
    assert alerts == []  # one failed run is a blip on a flaky route, not yet an outage
    for _ in range(cli.MONITOR_ALERT_AFTER - 1):
        assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 2
    assert alerts == [("demo", "monitor_failed")]


def test_a_monitor_outage_alerts_once_then_again_while_it_lasts_and_on_recovery(tmp_path, monkeypatch):
    # 2026-11-06: the first monitor_failed e-mail (11-05) silenced every later one; 70 mainnet failures, 1 e-mail
    cli = _cli()
    venue = _client(FakeVenue())
    up = {"ok": False}

    def client(env, confirm_live):
        if not up["ok"]:
            raise RuntimeError("VENUE_UNREACHABLE: direct: SSLEOFError")
        return venue

    alerts = []
    monkeypatch.setattr(cli, "make_client", client)
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    monkeypatch.setattr(cli, "send_alert",
                        lambda data, env, state, title, body, occurrence=None: alerts.append((state, occurrence)))
    monkeypatch.setattr(cli, "MONITOR_ALERT_AFTER", 3)
    monkeypatch.setattr(cli, "MONITOR_REALERT_EVERY", 4)

    def run(n):
        for _ in range(n):
            cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)])

    run(3)
    assert [s for s, _ in alerts] == ["monitor_failed"]
    run(3)
    assert [s for s, _ in alerts] == ["monitor_failed"]  # still the same outage
    run(1)
    assert [s for s, _ in alerts] == ["monitor_failed", "monitor_failed"]  # 3 + 4 failures: a reminder
    assert alerts[0][1] != alerts[1][1]  # a reminder is a new occurrence, never deduplicated away
    up["ok"] = True
    run(2)
    assert [s for s, _ in alerts] == ["monitor_failed", "monitor_failed", "monitor_recovered"]
    up["ok"] = False
    run(2)
    assert len(alerts) == 3  # a new outage counts from zero
    health = json.loads((tmp_path / "experimental_live" / "demo" / "monitor_health.json").read_text(encoding="utf-8"))
    assert health["consecutive_failures"] == 2 and "SSLEOFError" in health["last_error"]


def test_a_short_blip_never_alerts_and_never_sends_a_recovery(tmp_path, monkeypatch):
    cli = _cli()
    venue = _client(FakeVenue())
    calls = {"n": 0}

    def client(env, confirm_live):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("blip")
        return venue

    alerts = []
    monkeypatch.setattr(cli, "make_client", client)
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    monkeypatch.setattr(cli, "send_alert", lambda *a, **k: alerts.append(a[2]))
    for _ in range(3):
        cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)])
    assert alerts == []


# ---------------------------------------------------------------- unattended weekly rebalance (demo only;
# HG-EXEC-INFRA-1105 decision 4)


def _daily_bars(data: Path, newest: date, *, lagging: dict[str, date] | None = None) -> None:
    """SOLUSDT's bars up to ``newest``; ``lagging``: further members of the month whose newest bar is older (the
    index refresh writes the bars one symbol at a time). The month's members are SOLUSDT and the lagging ones."""
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, IndexMonth, IndexRule, write_index_contract

    lagging = dict(lagging or {})
    db = data / "research" / "crypto_index" / "daily_bars.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL, "
                     "PRIMARY KEY (symbol, day))")
        conn.execute("INSERT INTO daily_bars VALUES ('SOLUSDT', ?, 100.0, 1.0)", (newest.isoformat(),))
        conn.execute("INSERT INTO daily_bars VALUES ('WAVESUSDT', '2024-06-17', 1.0, 1.0)")  # delisted long ago
        conn.executemany("INSERT INTO daily_bars VALUES (?, ?, 1.0, 1.0)",
                         [(s, d.isoformat()) for s, d in lagging.items()])
    members = ("SOLUSDT", *lagging)
    month = IndexMonth(month=NOW.strftime("%Y-%m"), members=members, core=members, watch=(),
                       collection=tuple(sorted(members)), ranks={s: i + 1 for i, s in enumerate(members)})
    write_index_contract(data / CONTRACT_RELPATH, [month], IndexRule(), generated_at="fixture", sources={})


def _add_bar(data: Path, symbol: str, day: date) -> None:
    with sqlite3.connect(data / "research" / "crypto_index" / "daily_bars.db") as conn:
        conn.execute("INSERT OR REPLACE INTO daily_bars VALUES (?, ?, 1.0, 1.0)", (symbol, day.isoformat()))


def _unattended(tmp_path, monkeypatch, *, venue, targets, newest, now=NOW, env="demo", monitor_age_min=5,
                summaries=None, lagging=None):
    cli = _cli()
    data = tmp_path / "data"
    if newest is not None:
        _daily_bars(data, newest, lagging=lagging)
    if monitor_age_min is not None:  # the stop-loss monitor's last status (a precondition of new risk)
        sd = data / "experimental_live" / env
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "status.json").write_text(json.dumps({"at": (now - timedelta(minutes=monitor_age_min)).isoformat()}),
                                        encoding="utf-8")
    alerts = []
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(venue))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: dict(targets))
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body, occurrence=None: alerts.append((env, state)))
    sink = summaries if summaries is not None else []
    monkeypatch.setattr(cli, "send_summary", lambda data, env, title, body: sink.append((env, title, body)))
    monkeypatch.setattr(cli, "utcnow", lambda: now)
    return cli, data, alerts


def _runs(data: Path, env: str = "demo") -> list[dict]:
    path = data / "experimental_live" / env / "unattended_runs.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def _own(data: Path, symbol: str, env: str = "demo") -> Path:
    sd = data / "experimental_live" / env
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "ledger.jsonl").write_text(json.dumps({"at": "2026-11-04T15:16:40+00:00", "order": {"symbol": symbol},
                                                 "ack": {"status": "FILLED"}}) + "\n", encoding="utf-8")
    return sd


def _orders(venue) -> list[dict]:
    return [q for p, q in venue.posts if p == "/fapi/v1/order"]


def test_unattended_rebalance_trades_the_book_differences_on_demo(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8))
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert [(q["symbol"], q["side"], Decimal(q["quantity"])) for q in _orders(venue)] == [
        ("SOLUSDT", "BUY", Decimal("0.4"))]
    run = _runs(data)[-1]
    assert (run["result"], run["executed"], run["plan_id"]) == ("OK", 1, "202611090100")
    state = json.loads((data / "experimental_live" / "demo" / "state.json").read_text(encoding="utf-8"))
    assert state["last_plan_id"] == "202611090100" and state["own_symbols"] == ["SOLUSDT"]
    assert alerts == []


def test_unattended_mainnet_is_refused_when_the_scope_does_not_allow_it(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8), env="mainnet")
    _own(data, "SOLUSDT", env="mainnet")
    real = xl.load_scope
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "mainnet_unattended": False}))
    code = cli.main(["unattended-rebalance", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)])
    assert code == 2 and venue.posts == []


# ---------------------------------------------------------------- mainnet without the owner (HG-UNATTENDED-1105)


def _mainnet(tmp_path, monkeypatch, *, venue, targets, summaries=None, **kw):
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets=targets, newest=date(2026, 11, 8),
                                    env="mainnet", summaries=summaries, **kw)
    return cli, data, alerts


def _run_mainnet(cli, data):
    return cli.main(["unattended-rebalance", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)])


def test_the_first_mainnet_rebalance_needs_the_owner(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    assert _run_mainnet(cli, data) == 2  # decision 1 (乙): no attended mainnet rebalance yet
    assert _orders(venue) == [] and alerts == [("mainnet", "rebalance_failed")]
    assert "FIRST_MAINNET_REBALANCE_NEEDS_OWNER" in _runs(data, "mainnet")[-1]["error"]


def test_after_an_attended_rebalance_mainnet_runs_alone_and_sends_a_summary(tmp_path, monkeypatch):
    venue = FakeVenue()
    summaries = []
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0}, summaries=summaries)
    _own(data, "ETHUSDT", env="mainnet")  # the owner's first rebalance is in the ledger
    assert _run_mainnet(cli, data) == 0
    assert [(q["symbol"], q["side"]) for q in _orders(venue)] == [("SOLUSDT", "BUY")]
    assert alerts == [] and len(summaries) == 1 and summaries[0][0] == "mainnet"


def test_a_silent_stop_loss_monitor_blocks_new_risk(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0}, monitor_age_min=45)
    _own(data, "ETHUSDT", env="mainnet")
    assert _run_mainnet(cli, data) == 2
    assert _orders(venue) == [] and "MONITOR_NOT_RUNNING" in _runs(data, "mainnet")[-1]["error"]


def test_too_little_free_margin_blocks_the_run(tmp_path, monkeypatch):
    venue = FakeVenue(balance=10.0)  # 40 USDT at 3x needs 13.3 x 1.2 = 16 USDT
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    assert _run_mainnet(cli, data) == 2
    assert _orders(venue) == [] and "BALANCE_INSUFFICIENT" in _runs(data, "mainnet")[-1]["error"]


def test_a_price_far_from_yesterdays_close_blocks_the_run(tmp_path, monkeypatch):
    venue = FakeVenue(prev_close={"SOLUSDT": 80.0})  # mark 100 is 25% above yesterday's close
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    assert _run_mainnet(cli, data) == 2
    assert _orders(venue) == [] and "PRICE_DEVIATION" in _runs(data, "mainnet")[-1]["error"]


def test_a_plan_trading_more_than_the_run_cap_is_blocked(tmp_path, monkeypatch):
    # flipping two full longs into two full shorts would trade 400 USDT in one run (cap 240)
    venue = FakeVenue(positions={"SOLUSDT": (1.0, "BOTH"), "ETHUSDT": (0.05, "BOTH")})
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": -100.0, "ETHUSDT": -100.0})
    sd = _own(data, "SOLUSDT", env="mainnet")
    with (sd / "ledger.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": "2026-11-04T15:16:41+00:00", "order": {"symbol": "ETHUSDT"},
                            "ack": {"status": "FILLED"}}) + "\n")
    assert _run_mainnet(cli, data) == 2
    assert _orders(venue) == [] and "RUN_NOTIONAL_CAP" in _runs(data, "mainnet")[-1]["error"]


def test_the_warning_line_lets_the_run_only_reduce(tmp_path, monkeypatch):
    venue = FakeVenue(positions={"UNIUSDT": (-4.0, "BOTH")})
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"UNIUSDT": -10.0, "SOLUSDT": 40.0})
    _own(data, "UNIUSDT", env="mainnet")
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -21.0)
    assert _run_mainnet(cli, data) == 0
    assert [(q["symbol"], q["side"]) for q in _orders(venue)] == [("UNIUSDT", "BUY")]  # 20 -> 10 USDT short only
    assert ("mainnet", "warning_line") in alerts


def test_two_failures_in_a_row_switch_unattended_mainnet_off(tmp_path, monkeypatch):
    venue = FakeVenue(balance=1.0)
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    assert _run_mainnet(cli, data) == 2 and _run_mainnet(cli, data) == 2
    assert (data / "experimental_live" / "mainnet" / "STOP_UNATTENDED").exists()
    assert ("mainnet", "unattended_disabled") in alerts
    venue.balance = 1000.0
    assert _run_mainnet(cli, data) == 3  # stays off until the owner removes STOP_UNATTENDED
    assert _orders(venue) == [] and _runs(data, "mainnet")[-1]["result"] == "DISABLED"


def test_a_second_monitor_does_nothing_while_one_is_running(tmp_path, monkeypatch):
    from sigforge.runtime.single_instance import SingleInstanceLock

    cli = _cli()
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    sd = tmp_path / "experimental_live" / "mainnet"
    _own(tmp_path, "SOLUSDT", env="mainnet")
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(venue))
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -31.0)
    monkeypatch.setattr(cli, "send_alert", lambda *a: None)
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    lock = SingleInstanceLock(sd, runtime="experimental_monitor")
    assert lock.acquire()
    try:
        assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(tmp_path)]) == 0
        assert _orders(venue) == []  # the running instance owns the flatten
    finally:
        lock.release()


@pytest.mark.parametrize("newest", [date(2026, 11, 7), None])  # two days old on 11-09 is already stale
def test_unattended_rebalance_refuses_stale_or_missing_book_data(tmp_path, monkeypatch, newest):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0}, newest=newest)
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    assert venue.posts == [] and alerts == [("demo", "rebalance_failed")]
    run = _runs(data)[-1]
    assert run["result"] == "FAILED" and "BOOK_DATA_STALE" in run["error"]


def test_unattended_rebalance_refuses_a_store_still_being_written(tmp_path, monkeypatch):
    """2026-11-09: the run started while the index refresh was writing the bars one symbol at a time; the store's
    newest day was fresh, most members still lacked it, and the book came out empty (or, a minute later, would have
    been ranked on a subset of the month's members)."""
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8), lagging={"ETHUSDT": date(2026, 11, 7)})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    assert venue.posts == [] and alerts == [("demo", "rebalance_failed")]
    error = _runs(data)[-1]["error"]
    assert "BOOK_DATA_STALE" in error and "ETHUSDT" in error and "SOLUSDT" not in error


def test_an_attended_plan_on_a_store_still_being_written_is_refused(tmp_path, monkeypatch, capsys):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8), lagging={"ETHUSDT": date(2026, 11, 7)})
    assert cli.main(["plan", "--env", "demo", "--data-dir", str(data)]) == 2
    assert "BOOK_DATA_STALE" in capsys.readouterr().err
    assert not (data / "experimental_live" / "demo" / "plans").exists() and venue.posts == []


def test_unattended_rebalance_waits_for_the_index_refresh_before_trading(tmp_path, monkeypatch):
    """A machine waking from sleep runs every missed task at once: the rebalance waits (placing nothing) until the
    month's members have yesterday's bar, then plans on the complete store."""
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8), lagging={"ETHUSDT": date(2026, 11, 7)})
    waits = []

    def sleep(seconds):
        assert venue.posts == []  # nothing is sent while waiting
        waits.append(seconds)
        _add_bar(data, "ETHUSDT", date(2026, 11, 8))  # the refresh reaches ETHUSDT

    monkeypatch.setattr(cli.time, "sleep", sleep)
    argv = ["unattended-rebalance", "--env", "demo", "--data-dir", str(data), "--wait-for-data-minutes", "30"]
    assert cli.main(argv) == 0
    assert len(waits) == 1 and _runs(data)[-1]["result"] == "OK" and alerts == []


def test_the_wait_for_book_data_gives_up_at_its_limit(tmp_path):
    cli = _cli()
    data = tmp_path / "data"
    _daily_bars(data, date(2026, 11, 8), lagging={"ETHUSDT": date(2026, 11, 7)})
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds

    assert cli.wait_for_book_data(data, 2, now=lambda: NOW, sleep=sleep, monotonic=lambda: clock[0]) is False
    assert clock[0] == pytest.approx(120.0)
    _add_bar(data, "ETHUSDT", date(2026, 11, 8))
    assert cli.wait_for_book_data(data, 2, now=lambda: NOW, sleep=sleep, monotonic=lambda: clock[0]) is True


def test_unattended_rebalance_refuses_an_empty_book_instead_of_closing_it(tmp_path, monkeypatch):
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _own(data, "SOLUSDT")
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    assert venue.posts == [] and alerts == [("demo", "rebalance_failed")]
    assert "BOOK_EMPTY" in _runs(data)[-1]["error"]


def test_an_attended_plan_with_an_empty_book_is_refused_and_saves_nothing(tmp_path, monkeypatch):
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _own(data, "SOLUSDT")
    assert cli.main(["plan", "--env", "demo", "--data-dir", str(data)]) == 2
    assert not (data / "experimental_live" / "demo" / "plans").exists() and venue.posts == []


def test_unattended_rebalance_stands_still_while_stopped(tmp_path, monkeypatch):
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH")})
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 10.0},
                                    newest=date(2026, 11, 8))
    (_own(data, "SOLUSDT") / "STOP").write_text("owner", encoding="utf-8")
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 3
    assert venue.posts == [] and alerts == []  # the stop itself was already alerted
    assert _runs(data)[-1]["result"] == "STOPPED"


def test_unattended_order_failure_alerts_once_and_is_not_retried(tmp_path, monkeypatch):
    class Rejecting(FakeVenue):
        def __call__(self, method, url, headers):
            if method == "POST" and "/fapi/v1/order" in url:
                self.posts.append(("/fapi/v1/order", {}))
                return 400, json.dumps({"code": -2019, "msg": "Margin is insufficient."})
            return super().__call__(method, url, headers)

    venue = Rejecting()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0, "UNIUSDT": -10.0},
                                    newest=date(2026, 11, 8))
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    assert len(_orders(venue)) == 1  # the first order failed and the plan stopped there
    assert alerts == [("demo", "rebalance_failed")] and _runs(data)[-1]["result"] == "FAILED"


def test_a_half_done_unattended_plan_records_the_orders_that_filled(tmp_path, monkeypatch):
    class SecondRejected(FakeVenue):
        def __call__(self, method, url, headers):
            if method == "POST" and "/fapi/v1/order" in url and "symbol=UNIUSDT" in url:
                self.posts.append(("/fapi/v1/order", {"symbol": "UNIUSDT"}))
                return 400, json.dumps({"code": -2019, "msg": "Margin is insufficient."})
            return super().__call__(method, url, headers)

    venue = SecondRejected()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0, "UNIUSDT": -10.0},
                                    newest=date(2026, 11, 8))
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    run = _runs(data)[-1]
    assert (run["result"], run["executed"]) == ("FAILED", 1)  # SOLUSDT filled before UNIUSDT was rejected


def test_unattended_rebalance_after_the_scope_expires_alerts_and_trades_nothing(tmp_path, monkeypatch):
    venue = FakeVenue()
    later = datetime(2027, 2, 2, 0, 45, tzinfo=timezone.utc)  # the 2026-11-05 scope ends 2027-01-31
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2027, 2, 1), now=later)
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 2
    assert venue.posts == [] and alerts == [("demo", "rebalance_failed")]
    assert "SCOPE_EXPIRED" in _runs(data)[-1]["error"]


def test_status_carries_the_last_unattended_run(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8))
    cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)])
    assert cli.main(["status", "--env", "demo", "--data-dir", str(data)]) == 0
    status = json.loads((data / "experimental_live" / "demo" / "status.json").read_text(encoding="utf-8"))
    assert (status["last_unattended_run"]["result"], status["last_unattended_run"]["executed"]) == ("OK", 1)


# ------------------------------------------------- the attended path runs the same checks (owner 2026-11-05 "需要补上")


def _attended_plan(cli, data, env="demo"):
    argv = ["plan", "--env", env, "--data-dir", str(data)] + (["--confirm-live"] if env == "mainnet" else [])
    return cli.main(argv)


@pytest.mark.parametrize("setup, code", [
    ({"newest": date(2026, 11, 6)}, "BOOK_DATA_STALE"),
    ({"monitor_age_min": 45}, "MONITOR_NOT_RUNNING"),
    ({"venue": {"balance": 10.0}}, "BALANCE_INSUFFICIENT"),
    ({"venue": {"prev_close": {"SOLUSDT": 80.0}}}, "PRICE_DEVIATION"),
])
def test_an_attended_plan_outside_the_envelope_is_refused_and_saves_nothing(tmp_path, monkeypatch, capsys, setup,
                                                                             code):
    venue = FakeVenue(**setup.get("venue", {}))
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0}, env="mainnet",
                                    newest=setup.get("newest", date(2026, 11, 8)),
                                    monitor_age_min=setup.get("monitor_age_min", 5))
    assert _attended_plan(cli, data, "mainnet") == 2
    assert code in capsys.readouterr().err
    assert not (data / "experimental_live" / "mainnet" / "plans").exists() and venue.posts == []


def test_an_attended_plan_over_the_run_cap_is_refused(tmp_path, monkeypatch, capsys):
    venue = FakeVenue(positions={"SOLUSDT": (1.0, "BOTH"), "ETHUSDT": (0.05, "BOTH")})
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": -100.0, "ETHUSDT": -100.0})
    sd = _own(data, "SOLUSDT", env="mainnet")
    with (sd / "ledger.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": "2026-11-04T15:16:41+00:00", "order": {"symbol": "ETHUSDT"},
                            "ack": {"status": "FILLED"}}) + "\n")
    assert _attended_plan(cli, data, "mainnet") == 2
    assert "RUN_NOTIONAL_CAP" in capsys.readouterr().err and _orders(venue) == []


def test_approval_rechecks_the_envelope_before_any_order(tmp_path, monkeypatch, capsys):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8))
    assert _attended_plan(cli, data) == 0  # inside the envelope: saved
    [plan] = (data / "experimental_live" / "demo" / "plans").glob("*.json")
    venue.balance = 10.0  # the free margin fell between the plan and the approval
    assert cli.main(["approve", plan.stem, "--env", "demo", "--data-dir", str(data)]) == 2
    assert "BALANCE_INSUFFICIENT" in capsys.readouterr().err and _orders(venue) == []
    venue.balance = 1000.0
    assert cli.main(["approve", plan.stem, "--env", "demo", "--data-dir", str(data)]) == 0
    assert [q["symbol"] for q in _orders(venue)] == ["SOLUSDT"]


def test_approval_refuses_a_plan_made_in_another_position_mode(tmp_path, monkeypatch, capsys):
    venue = FakeVenue(hedge=False)
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8))
    assert _attended_plan(cli, data) == 0
    [plan] = (data / "experimental_live" / "demo" / "plans").glob("*.json")
    venue.hedge = True  # the owner switched the account to hedge mode after planning
    assert cli.main(["approve", plan.stem, "--env", "demo", "--data-dir", str(data)]) == 2
    assert "POSITION_MODE_CHANGED" in capsys.readouterr().err and _orders(venue) == []


# ----------------------------------------- volatility-targeted sizing (owner 2026-11-06: "可以改为按目标波动率配仓")


def _stamped_closes(daily, *, days=70, end=date(2026, 11, 8)):
    import math as _m

    out, price = {}, 100.0
    for k in range(days):
        d = end - timedelta(days=days - 1 - k)
        price = price * _m.exp(daily(k)) if k else price
        out[f"{d.isoformat()}T00:00:00+00:00"] = price
    return out


def test_s1_is_sized_by_a_constant_gross_calibrated_to_a_quarter_of_equity_in_annual_volatility():
    # owner 2026-11-06: target-volatility sizing. For S1 the long-run realized volatility (54% of equity at 240 USDT)
    # sets a constant gross of 110 USDT; scaling with the ex-ante volatility week by week cut its Sharpe (it earns
    # most in volatile weeks), so the dynamic target is off for S1 (CHG-2026-11-030)
    scope = xl.load_scope(now=NOW, environment="mainnet")
    assert scope.gross_cap_usdt == pytest.approx(110.0) and scope.target_annual_vol is None
    assert scope.max_run_notional_usdt == pytest.approx(240.0)  # the first smaller rebalance can still reduce


def test_a_volatile_book_is_scaled_down_to_the_target_and_a_calm_one_keeps_the_gross_cap():
    cli = _cli()
    legs = ({"AAAUSDT": 0.5, "BBBUSDT": 0.5}, {"CCCUSDT": 0.5, "DDDUSDT": 0.5})
    import numpy as np

    rng = np.random.default_rng(8)
    syms = ["AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"]
    wild = {s: _stamped_closes(lambda k, r=rng.normal(0, 0.06, 70): r[k]) for s in syms}  # independent, 6% a day
    calm = {s: _stamped_closes(lambda k, r=rng.normal(0, 0.001, 70): r[k]) for s in syms}
    spec = cli.BookSpec(equity_usdt=120.0, gross_leverage=2.0, symbol_leverage=3, excluded=())
    scope = _scope(target_annual_vol=0.25, risk_multiplier=1.0)
    day = date(2026, 11, 9)
    full = sum(abs(v) for v in cli.book_notionals(legs, spec, min_notional={}).values())
    scaled = cli.vol_targeted_notionals(legs, spec, {}, wild, day, scope)
    assert 0 < sum(abs(v) for v in scaled.values()) < full
    from sigforge.layer2_factor.portfolio_risk import ex_ante_annual_vol
    key = lambda d: f"{d.isoformat()}T00:00:00+00:00"  # noqa: E731
    # the ex-ante estimate times the calibrated multiplier meets the target
    assert ex_ante_annual_vol(scaled, wild, day, key=key) * scope.risk_multiplier == pytest.approx(0.25 * 120.0, rel=1e-6)
    assert sum(abs(v) for v in cli.vol_targeted_notionals(legs, spec, {}, calm, day, scope).values()) == pytest.approx(full)


def test_a_book_without_the_volatility_history_is_refused_not_guessed():
    cli = _cli()
    legs = ({"AAAUSDT": 1.0}, {"CCCUSDT": 1.0})
    short = {s: _stamped_closes(lambda k: 0.01, days=10) for s in ("AAAUSDT", "CCCUSDT")}
    spec = cli.BookSpec(equity_usdt=120.0, gross_leverage=2.0, symbol_leverage=3, excluded=())
    with pytest.raises(xl.ExperimentalLiveError, match="BOOK_VOL_UNKNOWN"):
        cli.vol_targeted_notionals(legs, spec, {}, short, date(2026, 11, 9), _scope(target_annual_vol=0.25))


def test_a_risk_multiplier_in_a_scope_scales_the_estimate():
    cli = _cli()
    import numpy as np

    rng = np.random.default_rng(9)
    closes = {s: _stamped_closes(lambda k, r=rng.normal(0, 0.05, 70): r[k]) for s in ("AAAUSDT", "CCCUSDT")}
    legs = ({"AAAUSDT": 1.0}, {"CCCUSDT": 1.0})
    spec = cli.BookSpec(equity_usdt=120.0, gross_leverage=2.0, symbol_leverage=3, excluded=())
    day = date(2026, 11, 9)
    plain = cli.vol_targeted_notionals(legs, spec, {}, closes, day, _scope(target_annual_vol=0.25, risk_multiplier=1.0))
    damped = cli.vol_targeted_notionals(legs, spec, {}, closes, day, _scope(target_annual_vol=0.25, risk_multiplier=1.8))
    assert sum(abs(v) for v in damped.values()) == pytest.approx(sum(abs(v) for v in plain.values()) / 1.8)



# ------------------------------------------------------- event-risk guard (owner 2026-11-06; CHG-2026-11-031)


def _announce(data: Path, title: str, *, days_ago: float = 1.0, body_symbols=None, article_id: int = 7):
    from sigforge.layer1_data.sources.binance_announcements import AnnouncementStore

    store = AnnouncementStore(data / "announcements" / "binance.db")
    store.add([{"id": article_id, "code": f"c{article_id}", "catalog_id": 161, "catalog_name": "Delisting", "title": title,
                "release_ms": int((NOW - timedelta(days=days_ago)).timestamp() * 1000)}], bases=[])
    if body_symbols is not None:
        store.set_body_symbols(article_id, body_symbols)


def test_the_monitor_closes_only_the_contract_an_exit_event_names(tmp_path, monkeypatch):
    cli = _cli()
    venue = FakeVenue(positions={"SOLUSDT": (0.4, "BOTH"), "UNIUSDT": (-2.0, "BOTH")})
    client = _client(venue)
    sd = tmp_path / "experimental_live" / "demo"
    sd.mkdir(parents=True)
    (sd / "ledger.jsonl").write_text("\n".join(json.dumps(
        {"at": "2026-11-04T15:16:40+00:00", "order": {"symbol": s}, "ack": {"status": "FILLED"}})
        for s in ("SOLUSDT", "UNIUSDT")) + "\n", encoding="utf-8")
    _announce(tmp_path, "Binance Futures Will Delist UNIUSDT USDⓈ-M Perpetual Contract (2026-11-12)")
    alerts = []
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: client)
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -1.0)
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body, occurrence=None: alerts.append((env, state)))
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    sent = [q for p, q in venue.posts if p == "/fapi/v1/order"]
    assert {(q["symbol"], q["side"], q.get("reduceOnly")) for q in sent} == {("UNIUSDT", "BUY", "true")}
    assert alerts == [("demo", "event_exit")] and not (sd / "STOP").exists()
    assert "UNIUSDT" in json.loads((sd / "event_exclusions.json").read_text(encoding="utf-8"))
    venue.posts.clear()
    alerts.clear()
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0  # already handled
    assert [q for p, q in venue.posts if p == "/fapi/v1/order"] == [] and alerts == []


def test_a_rebalance_never_opens_an_excluded_or_newly_hit_contract(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue,
                                    targets={"SOLUSDT": 40.0, "ETHUSDT": 40.0, "UNIUSDT": -20.0},
                                    newest=date(2026, 11, 8))
    sd = data / "experimental_live" / "demo"
    (sd / "event_exclusions.json").write_text(json.dumps({"ETHUSDT": {"kind": "MONITORING_TAG"}}), encoding="utf-8")
    _announce(data, "Binance Will Delist UNI, QUICK on 2026-11-20")
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert {q["symbol"] for q in _orders(venue)} == {"SOLUSDT"}
    assert set(json.loads((sd / "event_exclusions.json").read_text(encoding="utf-8"))) == {"ETHUSDT", "UNIUSDT"}



# ------------------------------------------- several strategies in one account (staged capital, CHG-2026-11-032)


def _with_sleeves(cli, monkeypatch, s1_targets, s2_targets):
    from sigforge.application import sleeves as sl

    real = xl.load_scope
    raw = [{"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
            "gross_cap_usdt": 110.0, "stop_usdt": 30.0},
           {"id": "S2", "rule": "S2-TSMOM-VT-1W", "environments": ["demo"], "tier": 0, "equity_usdt": 120.0,
            "target_annual_vol": 0.25, "risk_multiplier": 1.3, "max_gross_usdt": 240.0, "stop_usdt": 30.0}]
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "sleeves": sl.parse_sleeves(raw)}))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: dict(s1_targets))
    monkeypatch.setattr(cli, "trend_targets", lambda data, now, spec, min_notional: dict(s2_targets))


def test_two_strategies_trade_the_net_target_and_each_is_attributed(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_sleeves(cli, monkeypatch, {"SOLUSDT": 40.0, "ETHUSDT": 30.0}, {"SOLUSDT": -10.0, "UNIUSDT": 20.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    sent = {q["symbol"]: (q["side"], Decimal(q["quantity"])) for q in _orders(venue)}
    assert sent["SOLUSDT"] == ("BUY", Decimal("0.3"))  # 40 - 10 = 30 USDT at 100
    assert set(sent) == {"SOLUSDT", "ETHUSDT", "UNIUSDT"}
    sd = data / "experimental_live" / "demo"
    [plan] = (sd / "plans").glob("*.json")
    body = json.loads(plan.read_text(encoding="utf-8"))
    assert body["sleeve_targets"] == {"S1": {"SOLUSDT": 40.0, "ETHUSDT": 30.0}, "S2": {"SOLUSDT": -10.0, "UNIUSDT": 20.0}}
    state = json.loads((sd / "sleeves.json").read_text(encoding="utf-8"))
    assert state["S2"]["targets"] == {"SOLUSDT": -10.0, "UNIUSDT": 20.0} and state["S2"]["marks"]["UNIUSDT"] == 5.0


def test_a_strategy_at_its_stop_is_zeroed_and_the_other_goes_on(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_sleeves(cli, monkeypatch, {"ETHUSDT": 30.0}, {"UNIUSDT": 100.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 3.4  # S2's virtual loss: 100 x (3.4 / 5 - 1) = -32 USDT, beyond its 30 USDT stop
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert ("demo", "sleeve_stopped") in alerts
    sent = {q["symbol"]: q["side"] for q in _orders(venue)}
    assert sent == {"UNIUSDT": "SELL"}  # S2 closed, S1 unchanged
    state = json.loads((data / "experimental_live" / "demo" / "sleeves.json").read_text(encoding="utf-8"))
    assert state["S2"]["stopped"] is True and state["S2"]["cum_pnl_usdt"] == pytest.approx(-32.0)
    assert state["S1"]["stopped"] is False


def _with_short_exits(cli, monkeypatch, s1_targets, s2_targets):
    from sigforge.application import sleeves as sl

    real = xl.load_scope
    raw = [{"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
            "gross_cap_usdt": 110.0, "stop_usdt": 30.0,
            "exits": {"environments": ["demo"], "legs": "short", "stop_sigma": 2.0, "take_sigma": 2.0}},
           {"id": "S2", "rule": "S2-TSMOM-VT-1W", "environments": ["demo"], "tier": 0, "equity_usdt": 120.0,
            "target_annual_vol": 0.25, "risk_multiplier": 1.3, "max_gross_usdt": 240.0, "stop_usdt": 30.0}]
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "sleeves": sl.parse_sleeves(raw)}))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: dict(s1_targets))
    monkeypatch.setattr(cli, "trend_targets", lambda data, now, spec, min_notional: dict(s2_targets))
    monkeypatch.setattr(cli, "leg_sigmas", lambda data, now, symbols: {s: 0.1 for s in symbols})


def test_a_demo_rebalance_sets_the_s1_short_leg_levels(tmp_path, monkeypatch):
    # owner 2026-11-06 "可以开始做①" (CHG-2026-11-042): the forward test of the short-leg stop and take-profit
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_short_exits(cli, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0}, {"UNIUSDT": 10.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    state = json.loads((data / "experimental_live" / "demo" / "s1_exits.json").read_text(encoding="utf-8"))
    assert set(state["levels"]) == {"UNIUSDT"}  # the short leg only
    lv = state["levels"]["UNIUSDT"]
    assert (lv["entry"], lv["stop"], lv["take"], lv["qty"]) == pytest.approx((5.0, 6.0, 4.0, -4.0))


def test_the_monitor_closes_only_s1s_share_of_a_short_through_its_stop(tmp_path, monkeypatch):
    venue = FakeVenue()
    summaries = []
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8),
                                    summaries=summaries)
    _with_short_exits(cli, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0}, {"UNIUSDT": 10.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert venue.pos["UNIUSDT"][0] == pytest.approx(-2.0)  # S1 -4 and S2 +2 on one net position
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 6.1  # through the stop at 6.0
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    bought = sum(float(q["quantity"]) for p, q in venue.posts if p == "/fapi/v1/order" and q["symbol"] == "UNIUSDT"
                 and q["side"] == "BUY")
    assert bought == pytest.approx(4.0) and venue.pos["UNIUSDT"][0] == pytest.approx(2.0)  # S2's long stays
    assert {q["symbol"] for p, q in venue.posts if p == "/fapi/v1/order"} == {"UNIUSDT"}  # SOLUSDT untouched
    sd = data / "experimental_live" / "demo"
    assert json.loads((sd / "s1_exits.json").read_text(encoding="utf-8"))["done"]["UNIUSDT"]["kind"] == "stop"
    sleeves_state = json.loads((sd / "sleeves.json").read_text(encoding="utf-8"))
    assert "UNIUSDT" not in sleeves_state["S1"]["targets"] and sleeves_state["S2"]["targets"] == {"UNIUSDT": 10.0}
    assert any("S1" in title for _, title, _ in summaries)
    venue.posts.clear()
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    assert [p for p, _ in venue.posts] == []  # once per level


def test_a_short_through_its_take_profit_closes_and_nothing_opens_without_another_strategy(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_short_exits(cli, monkeypatch, {"SOLUSDT": 40.0, "WLDUSDT": -10.0}, {"SOLUSDT": 10.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    venue.posts.clear()
    venue.marks["WLDUSDT"] = 0.79  # through the take-profit at 0.8
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    sent = [(q["symbol"], q["side"], q.get("reduceOnly")) for p, q in venue.posts if p == "/fapi/v1/order"]
    assert sent == [("WLDUSDT", "BUY", "true")] and venue.pos["WLDUSDT"][0] == pytest.approx(0.0)


def test_mainnet_s1_sets_no_levels_until_the_owner_extends_the_exits(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_short_exits(cli, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0}, {})
    _own(data, "ETHUSDT", env="mainnet")
    assert _run_mainnet(cli, data) == 0
    assert not (data / "experimental_live" / "mainnet" / "s1_exits.json").exists()


def _with_mainnet_exits(cli, monkeypatch, s1_targets):
    from sigforge.application import sleeves as sl

    real = xl.load_scope
    raw = [{"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
            "gross_cap_usdt": 110.0, "stop_usdt": 30.0,
            "exits": {"environments": ["demo", "mainnet"], "exchange_environments": ["mainnet"], "legs": "short",
                      "stop_sigma": 2.0, "take_sigma": 2.0}}]
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "sleeves": sl.parse_sleeves(raw)}))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: dict(s1_targets))
    monkeypatch.setattr(cli, "leg_sigmas", lambda data, now, symbols: {s: 0.1 for s in symbols})


def _mainnet_with_exits(tmp_path, monkeypatch, targets, summaries=None):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={}, summaries=summaries)
    _with_mainnet_exits(cli, monkeypatch, targets)
    _own(data, "ETHUSDT", env="mainnet")  # the owner's first rebalance is in the ledger
    return cli, data, alerts, venue


def test_a_mainnet_rebalance_replaces_the_exchange_side_exits_of_the_short_leg(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    venue.algo.append({"symbol": "UNIUSDT", "type": "STOP_MARKET", "clientAlgoId": "old"})  # last week's
    assert _run_mainnet(cli, data) == 0
    assert {"UNIUSDT", "SOLUSDT", "ETHUSDT"} <= set(venue.deletes)  # every S1 symbol cleared before the orders
    assert [(a["symbol"], a["type"], a["side"], a["triggerPrice"]) for a in venue.algo] == [
        ("UNIUSDT", "STOP_MARKET", "BUY", "6"), ("UNIUSDT", "TAKE_PROFIT_MARKET", "BUY", "4")]
    state = json.loads((data / "experimental_live" / "mainnet" / "s1_exits.json").read_text(encoding="utf-8"))
    assert set(state["orders"]["UNIUSDT"]) == {"stop", "take"} and alerts == []


def test_when_an_exchange_exit_closed_a_short_the_monitor_cancels_its_sibling_and_books_it(tmp_path, monkeypatch):
    summaries = []
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0},
                                                   summaries=summaries)
    assert _run_mainnet(cli, data) == 0
    venue.posts.clear()
    venue.deletes.clear()
    venue.marks["UNIUSDT"] = 6.05
    venue.pos["UNIUSDT"] = (0.0, "BOTH")  # the venue's stop fired
    venue.algo = [a for a in venue.algo if a["type"] != "STOP_MARKET"]
    assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    assert venue.deletes == ["UNIUSDT"] and venue.algo == [] and _orders(venue) == []  # nothing sent at the market
    sd = data / "experimental_live" / "mainnet"
    assert json.loads((sd / "s1_exits.json").read_text(encoding="utf-8"))["done"]["UNIUSDT"]["kind"] == "stop"
    assert "UNIUSDT" not in json.loads((sd / "sleeves.json").read_text(encoding="utf-8"))["S1"]["targets"]
    assert any("S1" in title for _, title, _ in summaries)


def test_set_exits_places_the_exchange_side_exits_now_for_the_current_shorts(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {})
    sd = data / "experimental_live" / "mainnet"
    _ledger_rows(sd, [("UNIUSDT", "sfx-202611050900-0"), ("SOLUSDT", "sfx-202611050900-1")])
    venue.pos.update({"UNIUSDT": (-4.0, "BOTH"), "SOLUSDT": (0.4, "BOTH")})
    assert cli.main(["set-exits", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    assert [(a["symbol"], a["type"], a["triggerPrice"]) for a in venue.algo] == [
        ("UNIUSDT", "STOP_MARKET", "6"), ("UNIUSDT", "TAKE_PROFIT_MARKET", "4")]  # the long leg gets none
    assert _orders(venue) == []
    venue.algo.clear()
    venue.deletes.clear()
    assert cli.main(["set-exits", "--env", "mainnet", "--confirm-live", "--data-dir", str(data), "--dry-run"]) == 0
    assert venue.algo == [] and venue.deletes == []  # a dry run sends and cancels nothing


def test_a_failed_exit_order_alerts_and_the_monitor_closes_that_short_at_the_mark(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    real = venue.__call__

    def refuse_algo(method, url, headers):
        if method == "POST" and "/fapi/v1/algoOrder" in url:
            return 400, json.dumps({"code": -4120, "msg": "refused"})
        return real(method, url, headers)

    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(refuse_algo))
    assert _run_mainnet(cli, data) == 0  # the rebalance itself is done
    assert ("mainnet", "exit_orders_failed") in alerts and venue.algo == []
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 6.1
    assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    assert [(q["symbol"], q["side"]) for q in _orders(venue)] == [("UNIUSDT", "BUY")]


def test_closing_by_the_monitor_also_cancels_the_exit_orders(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    assert _run_mainnet(cli, data) == 0
    venue.deletes.clear()
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -31.0)
    assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 3
    assert {"UNIUSDT", "SOLUSDT"} <= set(venue.deletes) and venue.algo == []


MONDAY_16 = datetime(2026, 11, 16, 0, 50, tzinfo=timezone.utc)


def _with_s2_on_mainnet(cli, monkeypatch, s1_targets, s2_targets, *, exits=False):
    from sigforge.application import sleeves as sl

    real = xl.load_scope
    s1 = {"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
          "gross_cap_usdt": 110.0, "stop_usdt": 30.0}
    if exits:
        s1["exits"] = {"environments": ["demo", "mainnet"], "exchange_environments": ["mainnet"], "legs": "short",
                       "stop_sigma": 2.0, "take_sigma": 2.0}
    raw = [s1, {"id": "S2", "rule": "S2-TSMOM-VT-1W", "environments": ["demo", "mainnet"], "tier": 0,
                "tiers": {"mainnet": 1}, "active_from": {"mainnet": "2026-11-16"},
                "requires_demo_promotable": ["mainnet"], "equity_usdt": 120.0, "target_annual_vol": 0.25,
                "risk_multiplier": 1.3, "max_gross_usdt": 240.0, "stop_usdt": 30.0}]
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "sleeves": sl.parse_sleeves(raw)}))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: dict(s1_targets))
    monkeypatch.setattr(cli, "trend_targets", lambda data, now, spec, min_notional: dict(s2_targets))
    monkeypatch.setattr(cli, "leg_sigmas", lambda data, now, symbols: {s: 0.1 for s in symbols})


def _demo_s2(data: Path, *, executions: int, failed: bool = False) -> None:
    sd = data / "experimental_live" / "demo"
    sd.mkdir(parents=True, exist_ok=True)
    days = ["2026-11-05T17:01:05+00:00", "2026-11-09T00:45:00+00:00", "2026-11-16T00:45:00+00:00"][:executions]
    hist = [{"at": d, "pnl_usdt": 0.1, "cum_pnl_usdt": 0.1, "gross_usdt": 40.0} for d in days[1:]]
    (sd / "sleeves.json").write_text(json.dumps({"S2": {"history": hist, "last_at": days[-1], "targets": {},
                                                        "marks": {}, "cum_pnl_usdt": 0.1, "stopped": False}}),
                                     encoding="utf-8")
    runs = [{"at": d, "result": "OK"} for d in days] + ([{"at": days[-1], "result": "FAILED"}] if failed else [])
    (sd / "unattended_runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs), encoding="utf-8")


def _mainnet_on(tmp_path, monkeypatch, now, *, alerts_sink=None):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=(now - timedelta(days=1)).date(),
                                    env="mainnet", now=now)
    _own(data, "ETHUSDT", env="mainnet")
    return cli, data, alerts, venue


def test_s2_trend_joins_mainnet_only_from_11_16(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_on(tmp_path, monkeypatch, NOW)  # Monday 11-09
    _with_s2_on_mainnet(cli, monkeypatch, {"SOLUSDT": 40.0}, {"UNIUSDT": 10.0})
    _demo_s2(data, executions=2)
    assert _run_mainnet(cli, data) == 0
    assert {q["symbol"] for q in _orders(venue)} == {"SOLUSDT"}  # S2 not yet on mainnet
    [plan] = (data / "experimental_live" / "mainnet" / "plans").glob("*.json")
    assert "sleeve_targets" not in json.loads(plan.read_text(encoding="utf-8"))


def test_from_11_16_s2_trades_on_mainnet_at_tier_one_once_its_demo_tier_passed(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_on(tmp_path, monkeypatch, MONDAY_16)
    _with_s2_on_mainnet(cli, monkeypatch, {"SOLUSDT": 40.0}, {"UNIUSDT": 10.0})
    _demo_s2(data, executions=2)
    assert _run_mainnet(cli, data) == 0
    assert {q["symbol"] for q in _orders(venue)} == {"SOLUSDT", "UNIUSDT"} and alerts == []
    [plan] = (data / "experimental_live" / "mainnet" / "plans").glob("*.json")
    assert json.loads(plan.read_text(encoding="utf-8"))["sleeve_targets"]["S2"] == {"UNIUSDT": 10.0}


def test_s2_stays_off_mainnet_while_its_demo_tier_has_not_passed(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_on(tmp_path, monkeypatch, MONDAY_16)
    _with_s2_on_mainnet(cli, monkeypatch, {"SOLUSDT": 40.0}, {"UNIUSDT": 10.0})
    _demo_s2(data, executions=2, failed=True)  # a demo run failed: tier 0 not passed
    assert _run_mainnet(cli, data) == 0
    assert {q["symbol"] for q in _orders(venue)} == {"SOLUSDT"} and ("mainnet", "sleeve_gated") in alerts


def test_exchange_side_exits_skip_a_short_another_strategy_also_holds(tmp_path, monkeypatch):
    # closePosition would close S2's share too: such a short is left to the monitor (S1's share only)
    cli, data, alerts, venue = _mainnet_on(tmp_path, monkeypatch, MONDAY_16)
    _with_s2_on_mainnet(cli, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0, "WLDUSDT": -10.0}, {"UNIUSDT": 10.0},
                        exits=True)
    _demo_s2(data, executions=2)
    assert _run_mainnet(cli, data) == 0
    assert {a["symbol"] for a in venue.algo} == {"WLDUSDT"}
    state = json.loads((data / "experimental_live" / "mainnet" / "s1_exits.json").read_text(encoding="utf-8"))
    assert state["monitor_only"] == ["UNIUSDT"] and set(state["levels"]) == {"UNIUSDT", "WLDUSDT"} and alerts == []


def test_the_monitor_stops_one_strategy_at_its_own_stop_between_rebalances(tmp_path, monkeypatch):
    # with several strategies each stop is watched every few minutes too, not only at the Monday rebalance
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_sleeves(cli, monkeypatch, {"ETHUSDT": 30.0, "UNIUSDT": -10.0}, {"UNIUSDT": 100.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 3.4  # S2: 100 x (3.4 / 5 - 1) = -32 USDT; S1's short gains 3.2
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    assert ("demo", "sleeve_stopped") in alerts
    # the net target of UNIUSDT becomes S1's share alone: -10 x 3.4 / 5 = -6.8 USDT = -2 UNI
    assert venue.pos["UNIUSDT"][0] == pytest.approx(-2.0) and {q["symbol"] for q in _orders(venue)} == {"UNIUSDT"}
    state = json.loads((data / "experimental_live" / "demo" / "sleeves.json").read_text(encoding="utf-8"))
    assert state["S2"]["stopped"] is True and state["S2"]["targets"] == {} and state["S1"]["stopped"] is False
    venue.posts.clear()
    alerts.clear()
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    assert _orders(venue) == [] and alerts == []  # once


def test_an_environment_with_one_strategy_keeps_the_single_book(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0},
                                    newest=date(2026, 11, 8), env="mainnet")
    _own(data, "ETHUSDT", env="mainnet")
    real = cli.xl.load_scope
    from sigforge.application import sleeves as sl

    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(**{**real(**kw).__dict__, "sleeves": sl.parse_sleeves([
        {"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
         "gross_cap_usdt": 110.0, "stop_usdt": 30.0}])}))
    assert cli.main(["unattended-rebalance", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    sd = data / "experimental_live" / "mainnet"
    [plan] = (sd / "plans").glob("*.json")
    body = json.loads(plan.read_text(encoding="utf-8"))
    assert "sleeve_targets" not in body  # the single book trades exactly as before
    state = json.loads((sd / "sleeves.json").read_text(encoding="utf-8"))  # and S1 is attributed for the ladder report
    assert list(state) == ["S1"] and state["S1"]["targets"] == {"SOLUSDT": 40.0}
    assert (sd / "ladder_report.json").exists()



def test_the_signed_scope_declares_s1_everywhere_s2_on_demo_and_s4_on_mainnet():
    from sigforge.application import event_sleeve as es
    from sigforge.application import sleeves as sl

    raw = json.loads((ROOT / "docs/governance/2026-11-05-experimental-live-unattended-scope.json").read_text(encoding="utf-8"))
    specs = sl.parse_sleeves(raw["sleeves"])
    assert [s.id for s in sl.for_environment(specs, "mainnet")] == ["S1", "S2", "S4"]
    # owner 2026-11-06 "同意 S2-VT 11-16 上主网" (CHG-2026-11-047): tier 1 there from 11-16, after its demo tier
    assert [s.id for s in sl.active(specs, "mainnet", datetime(2026, 11, 15, tzinfo=timezone.utc))] == ["S1", "S4"]
    s2_main = {s.id: s for s in sl.active(specs, "mainnet", datetime(2026, 11, 16, 1, tzinfo=timezone.utc))}["S2"]
    assert s2_main.tier == 1 and s2_main.needs_demo_promotion("mainnet")
    s4 = next(s for s in specs if s.id == "S4")
    ev = es.parse_event_spec(s4.event)
    assert (s4.rule, s4.tier, s4.equity_usdt, s4.stop_usdt) == ("S4-NEWPERP-FADE", 1, 120.0, 30.0)
    assert (ev.notional_usdt, ev.max_concurrent, ev.short_leverage, ev.hedge_symbol, ev.hedge_leverage) == (
        10.0, 6, 2, "ALLUSDT", 2)
    # owner 2026-11-06 "1、选乙，不转账。" (the shared account; CHG-2026-11-039)
    assert ev.can_enter and ev.active_from == date(2026, 11, 7) and ev.min_wallet_usdt == 100.0
    # owner 2026-11-06 "2、可以开始做① 。" (CHG-2026-11-042): S1's short-leg exits, demo forward test only
    from sigforge.application import leg_exits as lx

    exits = lx.parse_exit_spec(next(s for s in specs if s.id == "S1").exits)
    assert (exits.legs, exits.stop_sigma, exits.take_sigma) == ("short", 2.0, 2.0)
    # owner 2026-11-06 "我需要按一定规则、策略自动平仓" (CHG-2026-11-045): mainnet too, exchange-side there
    assert exits.applies("demo") and exits.applies("mainnet")
    assert exits.exchange_side("mainnet") and not exits.exchange_side("demo")
    demo = {s.id: s for s in sl.for_environment(specs, "demo")}
    assert (demo["S1"].tier, demo["S1"].gross_cap_usdt, demo["S1"].stop_usdt) == (1, 110.0, 30.0)
    assert (demo["S2"].tier, demo["S2"].rule, demo["S2"].target_annual_vol, demo["S2"].risk_multiplier) == (
        0, "S2-TSMOM-VT-1W", 0.25, 1.3)


# ------------------------- S4 event strategy on mainnet (owner 2026-11-06 "S4 的第二阶段选乙"; CHG-2026-11-038)

S4_EVENT = {"notional_usdt": 10.0, "max_concurrent": 6, "hold_days": 21, "short_leverage": 2,
            "hedge_symbol": "ALLUSDT", "hedge_leverage": 2, "entry_late_days": 1, "min_wallet_usdt": 200.0,
            "warning_loss_usdt": 20.0, "active_from": "2026-11-08", "funded": {"at": "2026-11-08", "amount_usdt": 120.0}}
LAUNCH = "Binance Futures Will Launch USDⓈ-Margined NEWUSDT Perpetual Contract (2026-11-07)"


def _with_s4(cli, monkeypatch, **event):
    from sigforge.application import sleeves as sl

    real = xl.load_scope
    raw = [{"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
            "gross_cap_usdt": 110.0, "stop_usdt": 30.0},
           {"id": "S4", "rule": "S4-NEWPERP-FADE", "environments": ["mainnet"], "tier": 1, "equity_usdt": 120.0,
            "gross_cap_usdt": 120.0, "stop_usdt": 30.0, "event": {**S4_EVENT, **event}}]
    monkeypatch.setattr(cli.xl, "load_scope", lambda **kw: xl.ExperimentalScope(
        **{**real(**kw).__dict__, "sleeves": sl.parse_sleeves(raw)}))


def _listing(data: Path, title: str = LAUNCH, *, at: datetime = datetime(2026, 11, 7, 10, tzinfo=timezone.utc),
             fresh: datetime = NOW - timedelta(minutes=10)) -> None:
    from sigforge.layer1_data.sources.binance_announcements import AnnouncementStore

    store = AnnouncementStore(data / "announcements" / "binance.db")
    store.add([{"id": 4801, "code": "c4801", "catalog_id": 48, "catalog_name": "New Cryptocurrency Listing",
                "title": title, "release_ms": int(at.timestamp() * 1000)}], bases=[])
    (data / "announcements" / "status.json").write_text(json.dumps({"finished_utc": fresh.isoformat()}),
                                                        encoding="utf-8")


def _s4_venue(**kw) -> FakeVenue:
    venue = FakeVenue(**kw)
    venue.marks.update({"NEWUSDT": 1.0, "ALLUSDT": 0.5})
    venue.onboard["NEWUSDT"] = int(datetime(2026, 11, 7, 8, tzinfo=timezone.utc).timestamp() * 1000)
    return venue


def _s4_run(cli, data, *extra):
    return cli.main(["event-sleeve", "--env", "mainnet", "--confirm-live", "--data-dir", str(data), *extra])


def _s4_state(data: Path) -> dict:
    return json.loads((data / "experimental_live" / "mainnet" / "s4_events.json").read_text(encoding="utf-8"))


def _s4_runs(data: Path) -> list[dict]:
    path = data / "experimental_live" / "mainnet" / "s4_runs.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def _ledger_rows(sd: Path, rows) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "ledger.jsonl").write_text("".join(json.dumps(
        {"at": "2026-11-05T15:00:00+00:00", "client_order_id": cid, "order": {"symbol": s}, "ack": {"status": "FILLED"}})
        + "\n" for s, cid in rows), encoding="utf-8")


def test_the_event_strategy_shorts_a_new_perpetual_and_hedges_with_the_market_index(tmp_path, monkeypatch):
    venue = _s4_venue()
    summaries = []
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={}, summaries=summaries)
    _with_s4(cli, monkeypatch)
    _listing(data)
    assert _s4_run(cli, data) == 0
    sent = {q["symbol"]: (q["side"], Decimal(q["quantity"]), q.get("reduceOnly")) for q in _orders(venue)}
    assert sent == {"NEWUSDT": ("SELL", Decimal("10"), None), "ALLUSDT": ("BUY", Decimal("20"), None)}
    assert {q["symbol"]: q["leverage"] for p, q in venue.posts if p == "/fapi/v1/leverage"} == {"NEWUSDT": "2",
                                                                                                 "ALLUSDT": "2"}
    event = _s4_state(data)["events"]["NEWUSDT"]
    assert (event["status"], event["entry_day"], event["exit_day"], event["entry_qty"]) == (
        "OPEN", "2026-11-08", "2026-11-29", -10.0)
    assert alerts == [] and len(summaries) == 1
    cids = [json.loads(x)["client_order_id"] for x in
            (data / "experimental_live" / "mainnet" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    assert cids and all(c.startswith("sfx-s4") for c in cids)
    venue.posts.clear()
    assert _s4_run(cli, data) == 0 and _orders(venue) == []  # the same day again: nothing twice


def test_before_the_owner_confirms_the_funding_nothing_is_entered(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch, active_from=None, funded=None)
    _listing(data)
    assert _s4_run(cli, data) == 0
    assert _orders(venue) == [] and alerts == []
    assert any("S4_NOT_ACTIVATED" in b for b in _s4_runs(data)[-1]["blockers"])


def test_a_wallet_below_the_funded_level_enters_nothing_and_the_event_waits(tmp_path, monkeypatch):
    venue = _s4_venue(balance=100.0)  # wallet 130 < 200: the owner's transfer has not arrived
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)
    assert _s4_run(cli, data) == 0
    assert _orders(venue) == [] and _s4_state(data)["events"]["NEWUSDT"]["status"] == "PENDING"
    assert any("S4_NOT_FUNDED" in b for b in _s4_runs(data)[-1]["blockers"])


def test_stale_announcements_or_a_silent_monitor_block_new_entries(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={}, monitor_age_min=45)
    _with_s4(cli, monkeypatch)
    _listing(data, fresh=NOW - timedelta(hours=3))
    assert _s4_run(cli, data) == 0
    assert _orders(venue) == []
    blockers = _s4_runs(data)[-1]["blockers"]
    assert any("ANNOUNCEMENTS_STALE" in b for b in blockers) and any("MONITOR_NOT_RUNNING" in b for b in blockers)


def test_a_price_far_from_the_close_holds_back_that_entry_only(tmp_path, monkeypatch):
    venue = _s4_venue(prev_close={"NEWUSDT": 0.5})  # +100% since the close it should enter at
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)
    assert _s4_run(cli, data) == 0
    assert _orders(venue) == [] and _s4_state(data)["events"]["NEWUSDT"]["status"] == "PENDING"


def test_a_dry_run_shows_the_plan_and_changes_nothing(tmp_path, monkeypatch, capsys):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)
    assert _s4_run(cli, data, "--dry-run") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] and {o["symbol"] for o in out["orders"]} == {"NEWUSDT", "ALLUSDT"}
    assert venue.posts == [] and not (data / "experimental_live" / "mainnet" / "s4_events.json").exists()


def test_a_failing_dry_run_records_nothing_and_alerts_nobody(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)

    def broken(env, confirm_live):
        raise RuntimeError("venue unreachable")

    monkeypatch.setattr(cli, "make_client", broken)
    assert _s4_run(cli, data, "--dry-run") == 2
    assert alerts == [] and not (data / "experimental_live" / "mainnet" / "s4_runs.jsonl").exists()
    assert _s4_run(cli, data) == 2  # a real run that fails is recorded and alerted
    assert alerts == [("mainnet", "s4_failed")] and _s4_runs(data)[-1]["result"] == "FAILED"


def _held_s4(data: Path, venue: FakeVenue, *, entry_day: str = "2026-11-08") -> Path:
    sd = data / "experimental_live" / "mainnet"
    _ledger_rows(sd, [("ETHUSDT", "sfx-202611050900-0"), ("NEWUSDT", "sfx-s4202611090005-0"),
                      ("ALLUSDT", "sfx-s4202611090005-1")])
    venue.pos.update({"ETHUSDT": (0.01, "BOTH"), "NEWUSDT": (-10.0, "BOTH"), "ALLUSDT": (20.0, "BOTH")})
    exit_day = (date.fromisoformat(entry_day) + timedelta(days=21)).isoformat()
    (sd / "s4_events.json").write_text(json.dumps({"events": {"NEWUSDT": {
        "symbol": "NEWUSDT", "kind": "futures_launch", "title": LAUNCH, "announced": "2026-11-07T10:00:00+00:00",
        "entry_day": entry_day, "exit_day": exit_day, "status": "OPEN", "entry_qty": -10.0}}}), encoding="utf-8")
    return sd


def test_the_weekly_s1_rebalance_never_touches_the_event_strategy_contracts(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _with_s4(cli, monkeypatch)
    _held_s4(data, venue)
    assert _run_mainnet(cli, data) == 0
    assert {q["symbol"]: q["side"] for q in _orders(venue)} == {"SOLUSDT": "BUY", "ETHUSDT": "SELL"}


def test_exits_run_without_new_risk_and_the_hedge_closes_with_the_last_event(tmp_path, monkeypatch):
    venue = _s4_venue()
    later = datetime(2026, 11, 30, 0, 10, tzinfo=timezone.utc)
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={}, now=later)
    _with_s4(cli, monkeypatch)
    sd = _held_s4(data, venue)
    (sd / "STOP").write_text("S1 stop", encoding="utf-8")  # no new risk anywhere; exits still run
    _listing(data, fresh=later - timedelta(minutes=5))
    assert _s4_run(cli, data) == 0
    sent = {q["symbol"]: (q["side"], q.get("reduceOnly")) for q in _orders(venue)}
    assert sent == {"NEWUSDT": ("BUY", "true"), "ALLUSDT": ("SELL", "true")}
    assert _s4_state(data)["events"]["NEWUSDT"]["status"] == "CLOSED"


def test_the_monitor_stops_the_event_strategy_alone_at_its_own_stop(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    sd = _held_s4(data, venue)
    monkeypatch.setattr(cli.xl, "experiment_pnl",
                        lambda c, start_ms, own_symbols: -31.0 if "NEWUSDT" in own_symbols else -1.0)
    assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    sent = {q["symbol"]: (q["side"], q.get("reduceOnly")) for q in _orders(venue)}
    assert sent == {"NEWUSDT": ("BUY", "true"), "ALLUSDT": ("SELL", "true")}  # S1's ETHUSDT untouched
    assert (sd / "STOP_S4").exists() and not (sd / "STOP").exists() and ("mainnet", "s4_stopped") in alerts
    status = json.loads((sd / "status.json").read_text(encoding="utf-8"))
    assert status["pnl_usdt"] == -1.0 and status["strategies"]["S4"]["pnl_usdt"] == -31.0


def test_the_s1_stop_flattens_s1_only_while_the_event_strategy_holds(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    sd = _held_s4(data, venue)
    monkeypatch.setattr(cli.xl, "experiment_pnl",
                        lambda c, start_ms, own_symbols: -1.0 if "NEWUSDT" in own_symbols else -31.0)
    assert cli.main(["monitor", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 3
    assert {q["symbol"] for q in _orders(venue)} == {"ETHUSDT"} and (sd / "STOP").exists()


# --- owner close from the OMS page (owner 2026-11-10: "OMS 这页实现前端点击平仓功能"; CHG-2026-11-062) ---


def _close(cli, tmp_path, symbol, *extra):
    return cli.main(["close", "--symbol", symbol, "--operator", "IneffableGS", "--env", "demo",
                     "--data-dir", str(tmp_path), "--lock-wait-seconds", "0", *extra])


def test_close_takes_one_position_off_reduce_only_and_keeps_it_out_of_later_rebalances(tmp_path, monkeypatch, capsys):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    assert _close(cli, tmp_path, "SOLUSDT") == 0
    sent = [(q["symbol"], q["side"], q.get("reduceOnly")) for p, q in venue.posts if p == "/fapi/v1/order"]
    assert sent == [("SOLUSDT", "SELL", "true")]  # UNIUSDT untouched
    assert venue.pos["SOLUSDT"][0] == 0 and venue.pos["UNIUSDT"][0] == -2.0
    excluded = json.loads((sd / "event_exclusions.json").read_text(encoding="utf-8"))
    assert excluded["SOLUSDT"]["kind"] == "MANUAL_CLOSE" and excluded["SOLUSDT"]["operator"] == "IneffableGS"
    assert "UNIUSDT" not in excluded and not (sd / "STOP").exists()  # one contract, not the whole book
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["symbol"] == "SOLUSDT" and out["orders"] == 1 and out["acknowledged"] == 1 and out["excluded"] is True
    rows = [json.loads(line) for line in (sd / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["order"]["symbol"] == "SOLUSDT" and "-close" in rows[-1]["client_order_id"]
    # the next rebalance keeps it out: the exclusion list is the one the event-risk guard reads
    assert cli.without_event_risk(tmp_path, sd, NOW, {"SOLUSDT": 40.0, "UNIUSDT": -20.0}) == {"UNIUSDT": -20.0}
    # the page reads the positions from status.json: rewritten at once, the closed contract gone
    status = json.loads((sd / "status.json").read_text(encoding="utf-8"))
    assert {p["symbol"] for p in status["positions"] if p["amount"]} == {"UNIUSDT"}


def test_close_refuses_a_contract_the_trader_never_opened(tmp_path, monkeypatch, capsys):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    venue.pos["TRXUSDT"] = (10.0, "BOTH")
    assert _close(cli, tmp_path, "TRXUSDT") == 2
    assert [p for p, _ in venue.posts] == [] and not (sd / "event_exclusions.json").exists()
    assert "NOT_OWNED" in capsys.readouterr().out


def test_close_needs_an_operator_and_mainnet_needs_confirm_live(tmp_path, monkeypatch, capsys):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    assert cli.main(["close", "--symbol", "SOLUSDT", "--env", "demo", "--data-dir", str(tmp_path)]) == 2
    assert cli.main(["close", "--symbol", "SOLUSDT", "--operator", "x", "--env", "mainnet",
                     "--data-dir", str(tmp_path)]) == 2
    assert [p for p, _ in venue.posts] == [] and not (sd / "event_exclusions.json").exists()
    out = capsys.readouterr().out
    assert "OPERATOR_REQUIRED" in out and "CONFIRM_LIVE_REQUIRED" in out


def test_close_with_a_busy_trade_lock_leaves_the_contract_to_the_monitor(tmp_path, monkeypatch, capsys):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    monkeypatch.setattr(cli, "trade_lock", lambda sd, wait_seconds: None)
    assert _close(cli, tmp_path, "SOLUSDT") == 4
    assert [p for p, _ in venue.posts] == []
    assert "SOLUSDT" in json.loads((sd / "event_exclusions.json").read_text(encoding="utf-8"))
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["error"].startswith("TRADE_LOCK_BUSY") and out["excluded"] is True and out["orders"] == 0
    # the monitor closes what the exclusion list holds (reduce only), as it does for an exit event
    assert cli.event_guard(tmp_path, sd, "demo", NOW, _client(venue), ["SOLUSDT", "UNIUSDT"]) == ["SOLUSDT"]
    assert venue.pos["SOLUSDT"][0] == 0


def test_flatten_records_who_asked_in_the_stop_file(tmp_path, monkeypatch):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    assert cli.main(["flatten", "--env", "demo", "--data-dir", str(tmp_path), "--operator", "IneffableGS",
                     "--reason", "OMS 全部平仓"]) == 0
    assert {q["symbol"] for p, q in venue.posts if p == "/fapi/v1/order"} == {"SOLUSDT", "UNIUSDT"}
    stop = (sd / "STOP").read_text(encoding="utf-8")
    assert "IneffableGS" in stop and "OMS 全部平仓" in stop


# ------------- the backend Kill Switch stops new risk, closing goes on (HG-EXP-KILL-1110; owner 2026-11-11
# "按建议批准", CHG-2026-11-064). The store is always a temporary copy: no test reads the runtime's real one.


def _ks_store(path: Path, *, state: str = "normal", kill_switch: bool = False, flatten_active: bool = False,
              raw: str | None = None) -> Path:
    """A Kill Switch store as the trading runtime writes it (``app_state.safety_state``, a SafetySnapshot)."""
    from sigforge.layer5_execution.safety.state import SafetySnapshot, SafetyState

    path.parent.mkdir(parents=True, exist_ok=True)
    body = raw if raw is not None else json.dumps(SafetySnapshot(
        state=SafetyState(state), kill_switch=kill_switch, flatten_active=flatten_active).to_dict())
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS app_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT OR REPLACE INTO app_state (key, value) VALUES ('safety_state', ?)", (body,))
    return path


def _ks(path: Path) -> xl.KillSwitchSpec:
    return xl.KillSwitchSpec(store=str(path))


def _kill_switch(cli, monkeypatch, where: Path, *, missing: bool = False, **snapshot) -> Path:
    """Point the scope's Kill Switch at a temporary store (call it after the helpers that set the strategies)."""
    store = where / "soak_demo" / "sigforge.db"
    if not missing:
        _ks_store(store, **snapshot)
    real = cli.xl.load_scope
    monkeypatch.setattr(cli.xl, "load_scope", lambda *a, **kw: replace(real(*a, **kw), kill_switch=_ks(store)))
    return store


def test_a_normal_kill_switch_lets_new_risk_through(tmp_path):
    reading = xl.read_kill_switch(_ks(_ks_store(tmp_path / "sigforge.db")), now=NOW)
    assert (reading.state, reading.blocks_new_risk) == ("normal", False)
    assert reading.to_dict()["store"] == str(tmp_path / "sigforge.db") and reading.to_dict()["read_at"] == NOW.isoformat()


@pytest.mark.parametrize("snapshot", [{"state": "halted"}, {"state": "reducing"}, {"state": "recovery"},
                                      {"state": "emergency"}, {"kill_switch": True}, {"flatten_active": True}])
def test_any_kill_switch_state_but_normal_stops_new_risk(tmp_path, snapshot):
    reading = xl.read_kill_switch(_ks(_ks_store(tmp_path / "sigforge.db", **snapshot)), now=NOW)
    assert (reading.state, reading.blocks_new_risk) == ("stopped", True)


def test_a_missing_store_is_unreadable_and_is_never_created(tmp_path):
    store = tmp_path / "soak_demo" / "sigforge.db"
    reading = xl.read_kill_switch(_ks(store), now=NOW)
    assert (reading.state, reading.blocks_new_risk) == ("unreadable", True)
    assert not store.exists() and not store.parent.exists()


@pytest.mark.parametrize("damage", ["no_table", "no_row", "bad_json", "unknown_schema", "not_a_database"])
def test_a_damaged_store_is_unreadable(tmp_path, damage):
    store = tmp_path / "sigforge.db"
    if damage == "no_table":
        with closing(sqlite3.connect(store)) as conn, conn:
            conn.execute("CREATE TABLE other (x)")
    elif damage == "no_row":
        _ks_store(store)
        with closing(sqlite3.connect(store)) as conn, conn:
            conn.execute("DELETE FROM app_state")
    elif damage == "bad_json":
        _ks_store(store, raw="{not json")
    elif damage == "unknown_schema":
        _ks_store(store, raw=json.dumps({"schema_version": "2", "state": "normal", "kill_switch": False}))
    else:
        store.write_bytes(b"this is not a sqlite database")
    reading = xl.read_kill_switch(_ks(store), now=NOW)
    assert (reading.state, reading.blocks_new_risk) == ("unreadable", True) and reading.detail


def test_a_locked_store_is_unreadable_after_the_timeout(tmp_path):
    store = _ks_store(tmp_path / "sigforge.db")
    holder = sqlite3.connect(store, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        reading = xl.read_kill_switch(_ks(store), now=NOW, timeout_s=0.2)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert reading.state == "unreadable" and "locked" in reading.detail


def test_the_signed_scope_names_the_trading_runtimes_kill_switch_and_fails_closed():
    raw = json.loads((ROOT / xl.SCOPE_PATH).read_text(encoding="utf-8"))
    assert raw["kill_switch"]["store"] == "data/soak_demo/sigforge.db"
    assert raw["kill_switch"]["on_unreadable"] == "no_new_risk"
    assert any(a["decision"] == "CHG-2026-11-064" for a in raw["amendments"])
    assert "Kill Switch" in raw["bypasses"]
    scope = _LOAD_SCOPE(now=NOW, environment="mainnet")
    assert scope.kill_switch == xl.KillSwitchSpec(store="data/soak_demo/sigforge.db")
    assert xl.kill_switch_path(scope.kill_switch) == ROOT / "data" / "soak_demo" / "sigforge.db"


def _scope_file(tmp_path, **kill_switch) -> Path:
    raw = json.loads((ROOT / xl.SCOPE_PATH).read_text(encoding="utf-8"))
    if kill_switch.pop("absent", False):
        raw.pop("kill_switch", None)
    else:
        raw["kill_switch"] = kill_switch
    path = tmp_path / "scope.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def test_a_scope_without_the_kill_switch_keeps_todays_behaviour_and_a_malformed_one_is_refused(tmp_path):
    assert _LOAD_SCOPE(_scope_file(tmp_path, absent=True), now=NOW, environment="demo").kill_switch is None
    for bad in ({"on_unreadable": "no_new_risk"}, {"store": "", "on_unreadable": "no_new_risk"},
                {"store": "data/soak_demo/sigforge.db", "on_unreadable": "keep_trading"}):
        with pytest.raises(xl.ExperimentalLiveError, match="SCOPE_MALFORMED"):
            _LOAD_SCOPE(_scope_file(tmp_path, **bad), now=NOW, environment="demo")


def test_execute_plan_refuses_new_risk_under_a_stopped_kill_switch_and_still_reduces(tmp_path):
    scope = _scope(kill_switch=_ks(_ks_store(tmp_path / "ks" / "sigforge.db", state="halted")))
    venue = FakeVenue(positions={"UNIUSDT": (-2.0, "BOTH")})
    client = _client(venue)
    up = xl.plan_rebalance(client, {"SOLUSDT": 40.0}, scope=scope, own_symbols=set())
    with pytest.raises(xl.ExperimentalLiveError, match="KILL_SWITCH"):
        xl.execute_plan(client, up, scope=scope, state_dir=tmp_path / "sd")
    assert _orders(venue) == []
    down = xl.flatten_plan(client, own_symbols={"UNIUSDT"})
    assert len(xl.execute_plan(client, down, scope=scope, state_dir=tmp_path / "sd")) == 1  # closing never reads it


def test_a_stopped_kill_switch_keeps_the_unattended_rebalance_still_before_any_lock_or_cancel(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    venue.algo.append({"symbol": "UNIUSDT", "type": "STOP_MARKET", "clientAlgoId": "old"})  # last week's exit
    assert _run_mainnet(cli, data) == 3
    assert _orders(venue) == [] and venue.deletes == [] and len(venue.algo) == 1  # the exit order stays on
    sd = data / "experimental_live" / "mainnet"
    assert not (sd / "locks").exists() and not (sd / "plans").exists()
    run = _runs(data, "mainnet")[-1]
    assert run["result"] == "KILL_SWITCH" and "halted" in run["detail"]
    assert alerts == [("mainnet", "kill_switch_blocked")]
    assert _run_mainnet(cli, data) == 3  # once alerted; never towards the circuit breaker
    assert alerts == [("mainnet", "kill_switch_blocked")] and not (sd / "STOP_UNATTENDED").exists()


def test_an_unreadable_kill_switch_counts_as_stopped(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    store = _kill_switch(cli, monkeypatch, tmp_path, missing=True)
    assert _run_mainnet(cli, data) == 3
    assert _orders(venue) == [] and alerts == [("mainnet", "kill_switch_unknown")]
    assert _runs(data, "mainnet")[-1]["result"] == "KILL_SWITCH" and not store.parent.exists()


def test_a_normal_kill_switch_changes_nothing(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    _kill_switch(cli, monkeypatch, tmp_path)
    assert _run_mainnet(cli, data) == 0
    assert [(q["symbol"], q["side"]) for q in _orders(venue)] == [("SOLUSDT", "BUY")] and alerts == []


def test_when_the_kill_switch_is_resumed_trading_goes_on_and_the_owner_hears_it_once(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={"SOLUSDT": 40.0})
    _own(data, "ETHUSDT", env="mainnet")
    store = _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    assert _run_mainnet(cli, data) == 3
    _ks_store(store)  # resumed through the Kill Switch (RESUME_TRADING): normal again
    assert _run_mainnet(cli, data) == 0
    assert [(q["symbol"], q["side"]) for q in _orders(venue)] == [("SOLUSDT", "BUY")]
    assert alerts == [("mainnet", "kill_switch_blocked"), ("mainnet", "kill_switch_cleared")]


def test_plan_is_refused_and_approve_refuses_before_cancelling_the_exits(tmp_path, monkeypatch, capsys):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    sd = data / "experimental_live" / "mainnet"
    assert cli.main(["plan", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    [saved] = (sd / "plans").glob("*.json")
    body = saved.read_text(encoding="utf-8")
    _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    venue.algo.append({"symbol": "UNIUSDT", "type": "STOP_MARKET", "clientAlgoId": "old"})
    monkeypatch.setattr(cli, "owner_confirms", lambda plan_id, env: True)
    assert cli.main(["approve", saved.stem, "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 2
    assert venue.deletes == [] and _orders(venue) == [] and len(venue.algo) == 1
    assert "KILL_SWITCH" in capsys.readouterr().err
    assert cli.main(["plan", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 2
    assert "KILL_SWITCH" in capsys.readouterr().err
    assert [p.name for p in (sd / "plans").glob("*.json")] == [saved.name] and saved.read_text(encoding="utf-8") == body


def test_approve_with_a_stop_file_refuses_before_cancelling_the_exits(tmp_path, monkeypatch, capsys):
    # the gap reproduced 2026-11-10 (proposal §4.2 ②): the exits were cancelled, then the plan was refused
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    sd = data / "experimental_live" / "mainnet"
    assert cli.main(["plan", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    [saved] = (sd / "plans").glob("*.json")
    (sd / "STOP").write_text("owner", encoding="utf-8")
    venue.algo.append({"symbol": "UNIUSDT", "type": "STOP_MARKET", "clientAlgoId": "old"})
    monkeypatch.setattr(cli, "owner_confirms", lambda plan_id, env: True)
    assert cli.main(["approve", saved.stem, "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 2
    assert venue.deletes == [] and _orders(venue) == [] and len(venue.algo) == 1
    assert "STOP" in capsys.readouterr().err


def test_an_order_failure_after_the_exits_were_cancelled_places_them_again(tmp_path, monkeypatch):
    # proposal §4.2 ② (the failure half): without this the S1 short had neither exchange exits nor the monitor
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0})
    assert _run_mainnet(cli, data) == 0
    week = [(a["symbol"], a["type"], a["triggerPrice"]) for a in venue.algo]
    assert week == [("UNIUSDT", "STOP_MARKET", "6"), ("UNIUSDT", "TAKE_PROFIT_MARKET", "4")]
    real = venue.__call__

    def refuse_orders(method, url, headers):
        if method == "POST" and urllib.parse.urlparse(url).path == "/fapi/v1/order":
            return 400, json.dumps({"code": -2019, "msg": "Margin is insufficient."})
        return real(method, url, headers)

    later = NOW + timedelta(hours=1)
    sd = data / "experimental_live" / "mainnet"
    (sd / "status.json").write_text(json.dumps({"at": later.isoformat()}), encoding="utf-8")
    monkeypatch.setattr(cli, "utcnow", lambda: later)
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: _client(refuse_orders))
    monkeypatch.setattr(cli, "book_targets", lambda data, now, scope, min_notional: {"SOLUSDT": 60.0, "UNIUSDT": -20.0})
    assert _run_mainnet(cli, data) == 2  # the SOLUSDT order is refused after the exits were cancelled
    assert "UNIUSDT" in venue.deletes and ("mainnet", "rebalance_failed") in alerts
    assert [(a["symbol"], a["type"], a["triggerPrice"]) for a in venue.algo] == week  # placed again
    state = json.loads((sd / "s1_exits.json").read_text(encoding="utf-8"))
    assert set(state["orders"]["UNIUSDT"]) == {"stop", "take"}


@pytest.mark.parametrize("stopped_by", ["STOP", "kill_switch"])
def test_while_new_risk_is_stopped_an_s1_exit_executes_its_reduction_and_the_stop_check_still_runs(
        tmp_path, monkeypatch, stopped_by):
    # proposal §4.2 ①: the re-netted exit was refused whole and the monitor ended before the cumulative stop
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_short_exits(cli, monkeypatch, {"SOLUSDT": 40.0, "UNIUSDT": -20.0}, {"UNIUSDT": 10.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert venue.pos["UNIUSDT"][0] == pytest.approx(-2.0)  # S1 -4 and S2 +2 on one net position
    if stopped_by == "STOP":
        (data / "experimental_live" / "demo" / "STOP").write_text("owner", encoding="utf-8")
    else:
        _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 6.1  # S1's short through its stop: the net target flips to S2's long
    # beyond the account stop, the sum of the two strategies' stops (60 USDT)
    monkeypatch.setattr(cli.xl, "experiment_pnl", lambda c, start_ms, own_symbols: -61.0)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 3  # the stop check still ran
    uni = [(q["side"], Decimal(q["quantity"]), q.get("reduceOnly")) for p, q in venue.posts
           if p == "/fapi/v1/order" and q["symbol"] == "UNIUSDT"]
    assert uni == [("BUY", Decimal("2"), "true")]  # S1's share closed; S2's long is not opened
    assert venue.pos["UNIUSDT"][0] == pytest.approx(0.0) and venue.pos["SOLUSDT"][0] == pytest.approx(0.0)


def test_under_a_stopped_kill_switch_a_strategy_stop_executes_its_reduction_only(tmp_path, monkeypatch):
    venue = FakeVenue()
    cli, data, alerts = _unattended(tmp_path, monkeypatch, venue=venue, targets={}, newest=date(2026, 11, 8))
    _with_sleeves(cli, monkeypatch, {"ETHUSDT": 30.0, "UNIUSDT": -10.0}, {"UNIUSDT": 100.0})
    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    assert venue.pos["UNIUSDT"][0] == pytest.approx(18.0)
    _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    venue.posts.clear()
    venue.marks["UNIUSDT"] = 3.4  # S2 at its stop: the net target becomes S1's short alone
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(data)]) == 0
    uni = [(q["side"], q.get("reduceOnly")) for p, q in venue.posts if p == "/fapi/v1/order" and q["symbol"] == "UNIUSDT"]
    assert uni == [("SELL", "true")] and venue.pos["UNIUSDT"][0] == pytest.approx(0.0)  # no new short
    state = json.loads((data / "experimental_live" / "demo" / "sleeves.json").read_text(encoding="utf-8"))
    assert state["S2"]["stopped"] is True and ("demo", "sleeve_stopped") in alerts


def test_a_stopped_kill_switch_blocks_new_event_entries(tmp_path, monkeypatch):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)
    _kill_switch(cli, monkeypatch, tmp_path, kill_switch=True)
    assert _s4_run(cli, data) == 0
    assert _orders(venue) == [] and _s4_state(data)["events"]["NEWUSDT"]["status"] == "PENDING"
    assert any(b.startswith("KILL_SWITCH") for b in _s4_runs(data)[-1]["blockers"])
    assert alerts == [("mainnet", "kill_switch_blocked")]


def test_event_exits_and_the_hedge_close_run_under_a_stopped_kill_switch(tmp_path, monkeypatch):
    venue = _s4_venue()
    later = datetime(2026, 11, 30, 0, 10, tzinfo=timezone.utc)
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={}, now=later)
    _with_s4(cli, monkeypatch)
    _held_s4(data, venue)
    _listing(data, fresh=later - timedelta(minutes=5))
    _kill_switch(cli, monkeypatch, tmp_path, state="emergency")
    assert _s4_run(cli, data) == 0
    sent = {q["symbol"]: (q["side"], q.get("reduceOnly")) for q in _orders(venue)}
    assert sent == {"NEWUSDT": ("BUY", "true"), "ALLUSDT": ("SELL", "true")}
    assert _s4_state(data)["events"]["NEWUSDT"]["status"] == "CLOSED"


def test_an_event_dry_run_reads_the_kill_switch_but_records_and_alerts_nothing(tmp_path, monkeypatch, capsys):
    venue = _s4_venue()
    cli, data, alerts = _mainnet(tmp_path, monkeypatch, venue=venue, targets={})
    _with_s4(cli, monkeypatch)
    _listing(data)
    _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    assert _s4_run(cli, data, "--dry-run") == 0
    out = json.loads(capsys.readouterr().out)
    assert any(b.startswith("KILL_SWITCH") for b in out["blockers"]) and out["orders"] == []
    assert alerts == [] and not (data / "experimental_live" / "mainnet" / "kill_switch.json").exists()


def test_flatten_and_set_exits_ignore_a_stopped_kill_switch(tmp_path, monkeypatch):
    cli, data, alerts, venue = _mainnet_with_exits(tmp_path, monkeypatch, {})
    sd = data / "experimental_live" / "mainnet"
    _ledger_rows(sd, [("UNIUSDT", "sfx-202611050900-0"), ("SOLUSDT", "sfx-202611050900-1")])
    venue.pos.update({"UNIUSDT": (-4.0, "BOTH"), "SOLUSDT": (0.4, "BOTH")})
    _kill_switch(cli, monkeypatch, tmp_path, state="halted")
    assert cli.main(["set-exits", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    assert {a["symbol"] for a in venue.algo} == {"UNIUSDT"}
    assert cli.main(["flatten", "--env", "mainnet", "--confirm-live", "--data-dir", str(data)]) == 0
    assert {(q["symbol"], q.get("reduceOnly")) for q in _orders(venue)} == {("UNIUSDT", "true"), ("SOLUSDT", "true")}


def test_the_monitor_status_carries_the_kill_switch_and_closes_nothing_because_of_it(tmp_path, monkeypatch):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    store = _kill_switch(cli, monkeypatch, tmp_path / "ks", kill_switch=True)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    status = json.loads((sd / "status.json").read_text(encoding="utf-8"))
    assert status["kill_switch"]["state"] == "stopped" and status["kill_switch"]["store"] == str(store)
    assert status["kill_switch"]["read_at"] == NOW.isoformat()
    assert alerts == [("demo", "kill_switch_blocked")] and [p for p, _ in venue.posts] == []
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert alerts == [("demo", "kill_switch_blocked")]  # a state change is alerted, not every run


def test_without_a_kill_switch_in_the_scope_the_status_says_so(tmp_path, monkeypatch):
    cli, venue, sd, alerts = _owned_demo(tmp_path, monkeypatch, now=NOW)
    monkeypatch.setattr(cli.xl, "load_scope", lambda *a, **kw: replace(_LOAD_SCOPE(*a, **kw), sleeves=(),
                                                                       kill_switch=None))
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 0
    assert json.loads((sd / "status.json").read_text(encoding="utf-8"))["kill_switch"] is None


def test_sleeves_drift_leg_exits_both_and_twap_slicer(tmp_path):
    """Verify threshold rebalance drift, dual-leg exits, and quantity-conserving TWAP child slicing."""
    from decimal import Decimal
    from sigforge.application import leg_exits as lx
    from sigforge.application import sleeves as sl

    drift = sl.evaluate_rebalance_drift(
        {"BTCUSDT": 60.0, "ETHUSDT": 20.0},
        {"BTCUSDT": 40.0, "ETHUSDT": 40.0},
        gross_cap_usdt=100.0,
        threshold_pct=0.15,
    )
    assert drift["threshold_breached"] is True
    assert drift["total_abs_diff_usdt"] == pytest.approx(40.0)
    assert drift["top_drifts"][0]["diff_usdt"] == pytest.approx(20.0)

    both_spec = lx.parse_exit_spec({"environments": ["demo"], "legs": "both", "stop_sigma": 2.0, "take_sigma": 2.0})
    assert both_spec.holds(50.0) and both_spec.holds(-50.0) and not both_spec.holds(0.0)

    parent = xl.OrderPlan("BTCUSDT", "BUY", "0.010", "BOTH", False, 900.0, "increase")
    children = xl.plan_twap_slices(
        parent,
        slices=3,
        step=Decimal("0.001"),
        min_qty=Decimal("0.001"),
        min_notional=5.0,
        mark=90000.0,
    )
    assert len(children) == 3
    assert [Decimal(c.quantity) for c in children] == [Decimal("0.004"), Decimal("0.003"), Decimal("0.003")]
    assert sum(Decimal(c.quantity) for c in children) == Decimal("0.010")


def test_signed_scope_target_council_universe_and_dynamic_leverage(tmp_path, monkeypatch):
    """Owner 2026-11-29 (CHG-2026-11-070): target_council_30 universe + per-symbol dynamic leverage up to 37x."""
    raw_scope = _LOAD_SCOPE(now=NOW, environment="demo")
    assert raw_scope.universe_source == "target_council_30"
    assert raw_scope.dynamic_leverage is True
    assert raw_scope.max_symbol_leverage == 37
    assert raw_scope.universe_quality.min_quote_volume_usdt == 50_000_000
    assert raw_scope.intraday_range_trigger == pytest.approx(0.10)
    assert raw_scope.intraday_range_max_leverage == 10

    cli = _cli()
    data = tmp_path / "data"
    # Write a 30-symbol Target Council run (6 finalists + 24 rejected)
    symbols = [f"COIN{i}USDT" for i in range(1, 31)]
    runs_path = data / "research" / "target_selections" / "runs.json"
    runs_path.parent.mkdir(parents=True, exist_ok=True)
    runs_path.write_text(
        json.dumps(
            {
                "runs": [
                    {
                        "selection_id": "CD-20261129-01",
                        "created_at_utc": "2026-11-29T00:00:00+00:00",
                        "parameters": {"scan_limit": 30},
                        "finalists": [{"symbol": s} for s in symbols[:6]],
                        "rejected": [{"symbol": s} for s in symbols[6:]],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    loaded_syms, sel_id = cli.target_council_symbols(data)
    assert sel_id == "CD-20261129-01" and len(loaded_syms) == 30 and loaded_syms[0] == "COIN1USDT"
    assert cli.stale_book_data(data, NOW, scope=raw_scope) is None

    # Build a synthetic venue supporting leverageBracket and daily klines with varying volatilities
    class DynamicVenue(FakeVenue):
        def __init__(self):
            super().__init__(balance=500.0)
            self.marks = {s: 10.0 for s in symbols}
            self.brackets = {
                s: [
                    {
                        "bracket": 1,
                        "initialLeverage": 50 if i <= 10 else (20 if i <= 20 else 10),
                        "notionalFloor": 0,
                        "notionalCap": 50000,
                        "maintMarginRatio": 0.005,
                        "cum": 0,
                    }
                ]
                for i, s in enumerate(symbols, start=1)
            }

        def __call__(self, method, url, headers):
            parsed = urllib.parse.urlparse(url)
            q = dict(urllib.parse.parse_qsl(parsed.query))
            if method == "GET" and parsed.path == "/fapi/v1/leverageBracket":
                return 200, json.dumps([{"symbol": s, "brackets": b} for s, b in self.brackets.items()])
            if method == "GET" and parsed.path == "/fapi/v1/klines":
                sym = q["symbol"]
                idx = int(sym.replace("COIN", "").replace("USDT", ""))
                # Lower idx = calmer daily moves (~0.5%), higher idx = wilder moves (~6%)
                step = 0.005 + (idx - 1) * 0.002
                quote = 80_000_000 if idx <= 12 else 1_000_000  # only the first 12 clear the 50M liquidity gate
                rows = []
                price = 10.0
                for d_back in range(100, 0, -1):
                    day_dt = NOW - timedelta(days=d_back)
                    open_ms = int(datetime(day_dt.year, day_dt.month, day_dt.day, tzinfo=timezone.utc).timestamp() * 1000)
                    close_ms = open_ms + 86_400_000 - 1
                    price = price * (1.0 + step if d_back % 2 == 0 else 1.0 - step * 0.9)
                    high = low = price
                    if idx == 1 and d_back == 1:  # last completed day: 12% range, closes unchanged
                        high, low = price * 1.06, price * 0.94
                    px = str(round(price, 6))
                    rows.append([open_ms, px, str(high), str(low), px, "100", close_ms, str(quote)])
                return 200, json.dumps(rows)
            return super().__call__(method, url, headers)

    venue = DynamicVenue()
    sd = data / "experimental_live" / "demo"
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "status.json").write_text(json.dumps({"at": (NOW - timedelta(minutes=5)).isoformat()}), encoding="utf-8")

    monkeypatch.setattr(
        cli.xl,
        "load_scope",
        lambda *a, **kw: replace(_LOAD_SCOPE(*a, **kw), sleeves=(), kill_switch=None),
    )
    monkeypatch.setattr(cli, "make_client", lambda env, confirm_live: xl.ExperimentalFuturesClient(
        api_key="k", api_secret="s", base_url="https://demo-fapi.binance.com",
        request=venue, clock_ms=lambda: int(NOW.timestamp() * 1000),
    ))
    monkeypatch.setattr(cli, "send_alert", lambda *a, **kw: None)
    monkeypatch.setattr(cli, "send_summary", lambda *a, **kw: None)
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)

    assert cli.main(["unattended-rebalance", "--env", "demo", "--data-dir", str(data)]) == 0
    lev_posts = {q["symbol"]: int(q["leverage"]) for p, q in venue.posts if p == "/fapi/v1/leverage"}
    assert len(lev_posts) >= 2
    # Calmer symbols get higher leverage (up to 37x), wilder symbols get lower leverage (<= bracket & vol cap)
    assert max(lev_posts.values()) > 3
    assert all(1 <= v <= 37 for v in lev_posts.values())
    assert len(set(lev_posts.values())) >= 2  # per-symbol differentiated leverage, not flat 3x
    assert lev_posts["COIN1USDT"] <= 10  # last completed day ranged 12%, so the 10x cap binds
    plan_file = sd / "plans" / "202611090100.json"
    plan_doc = json.loads(plan_file.read_text(encoding="utf-8"))
    assert plan_doc["universe_source"] == "target_council_30"
    assert plan_doc["council_selection_id"] == "CD-20261129-01"
    assert plan_doc["symbol_leverages"] == lev_posts


def test_s1_decoupled_from_h_lowvol_1w_and_ladder_stays_observing_without_expectation(tmp_path, monkeypatch):
    from sigforge.application import ladder as ld
    from sigforge.application import sleeves as sl

    cli = _cli()
    raw = json.loads((ROOT / "docs/governance/2026-11-05-experimental-live-unattended-scope.json").read_text(encoding="utf-8"))
    assert raw["rule"] == "S1-COUNCIL-LOWVOL-1W"
    s1_raw = next(s for s in raw["sleeves"] if s["id"] == "S1")
    assert s1_raw["rule"] == "S1-COUNCIL-LOWVOL-1W"
    assert s1_raw["expectation"] is None

    scope = _LOAD_SCOPE(now=NOW, environment="mainnet")
    assert scope.rule == "S1-COUNCIL-LOWVOL-1W"
    s1_spec = next(s for s in sl.for_environment(scope.sleeves, "mainnet") if s.id == "S1")
    assert s1_spec.rule == "S1-COUNCIL-LOWVOL-1W"

    called = {}

    def fake_book_targets(data, now, s, min_notional, **kw):
        called["rule"] = s.rule
        called["gross_cap_usdt"] = s.gross_cap_usdt
        return {"ETHUSDT": -55.0}

    monkeypatch.setattr(cli, "book_targets", fake_book_targets)
    monkeypatch.setattr(cli, "without_event_risk", lambda data, sd, now, target_map: dict(target_map))
    one_s1 = replace(scope, sleeves=(s1_spec,))
    books = cli.strategy_books(tmp_path, NOW, one_s1, "demo", {"ETHUSDT": 5.0}, tmp_path, inputs=(["ETHUSDT"], {}, {}))
    assert books == {"S1": {"ETHUSDT": -55.0}}
    assert called["gross_cap_usdt"] == s1_spec.gross_cap_usdt

    rep = ld.verdict(
        tier=1,
        history=[{"pnl_usdt": 1.0}] * 5,
        equity=120.0,
        expectation=s1_raw["expectation"],
        runs_failed=0,
        cost={"fee_bps_per_side": 5.0, "slippage_bps_per_side": 0.0, "notional_usdt": 100.0, "orders": 2},
        assumed_round_trip_bps=17.0,
    )
    assert rep["criteria"]["returns"] is False
    assert rep["verdict"] == ld.OBSERVING
