"""Experimental live trader of the H-LOWVOL-1W book (owner exception EXPERIMENTAL-LIVE-2026-11-04, option A):
bounded by the signed scope, isolated margin at leverage 3, own positions only, differences only."""
from __future__ import annotations

import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application import experimental_live as xl

NOW = datetime(2026, 11, 9, 1, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]


def _scope(**over):
    return xl.ExperimentalScope(**{**xl.load_scope(now=NOW, environment="demo").__dict__, **over})


class FakeVenue:
    """Minimal USD-M venue: positions, filters, marks; records every signed POST."""

    def __init__(self, *, hedge=False, positions=None):
        self.hedge = hedge
        self.pos = dict(positions or {})  # symbol -> (amount, side) ; side BOTH/LONG/SHORT
        self.posts: list[tuple[str, dict]] = []
        self.marks = {"ETHUSDT": 2000.0, "SOLUSDT": 100.0, "UNIUSDT": 5.0, "WLDUSDT": 1.0, "TRXUSDT": 0.2}

    def __call__(self, method, url, headers):
        parsed = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parsed.query))
        path = parsed.path
        if method == "GET" and path == "/fapi/v1/positionSide/dual":
            return 200, json.dumps({"dualSidePosition": self.hedge})
        if method == "GET" and path == "/fapi/v1/exchangeInfo":
            syms = [{"symbol": s, "filters": [{"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"},
                                              {"filterType": "MIN_NOTIONAL", "notional": "20" if s == "ETHUSDT" else "5"}]}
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
            return 200, json.dumps([])
        if method == "POST":
            self.posts.append((path, q))
            if path == "/fapi/v1/marginType":
                return 400, json.dumps({"code": -4046, "msg": "No need to change margin type."})
            if path == "/fapi/v1/order":
                qty = float(q["quantity"]) * (1 if q["side"] == "BUY" else -1)
                sym = q["symbol"]
                amount, side = self.pos.get(sym, (0.0, "BOTH"))
                self.pos[sym] = (amount + qty, side)
                return 200, json.dumps({"orderId": len(self.posts), "status": "FILLED", "executedQty": q["quantity"],
                                        "avgPrice": str(self.marks[sym]), "clientOrderId": q["newClientOrderId"]})
            return 200, json.dumps({"ok": True})
        return 404, "{}"


def _client(venue):
    return xl.ExperimentalFuturesClient(api_key="k", api_secret="s", base_url="https://demo-fapi.binance.com",
                                        request=venue, clock_ms=lambda: 1_790_000_000_000)


def test_scope_is_the_signed_exception():
    scope = xl.load_scope(now=NOW, environment="demo")
    assert (scope.equity_usdt, scope.gross_cap_usdt, scope.symbol_leverage, scope.margin_type) == (120.0, 240.0, 3, "ISOLATED")
    assert scope.approved_by == "IneffableGS" and "BTCUSDT" in scope.excluded_symbols
    with pytest.raises(xl.ExperimentalLiveError, match="EXPIRED"):
        xl.load_scope(now=datetime(2026, 12, 5, tzinfo=timezone.utc), environment="demo")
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
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body: alerts.append((env, state)))
    monkeypatch.setattr(cli, "utcnow", lambda: NOW)
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 3
    assert (sd / "STOP").exists() and alerts == [("demo", "stopped")]
    sent = [q for p, q in venue.posts if p == "/fapi/v1/order"]
    assert {(q["symbol"], q["side"], q.get("reduceOnly")) for q in sent} == {("SOLUSDT", "SELL", "true"),
                                                                            ("UNIUSDT", "BUY", "true")}


def test_monitor_failure_alerts(tmp_path, monkeypatch):
    cli = _cli()

    def broken(env, confirm_live):
        raise RuntimeError("venue unreachable")

    alerts = []
    monkeypatch.setattr(cli, "make_client", broken)
    monkeypatch.setattr(cli, "send_alert", lambda data, env, state, title, body: alerts.append((env, state)))
    assert cli.main(["monitor", "--env", "demo", "--data-dir", str(tmp_path)]) == 2
    assert alerts == [("demo", "monitor_failed")]
