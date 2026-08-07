"""WP-08F F-2A: demo lifecycle script dry-run / fail-closed unit tests."""

from __future__ import annotations

from decimal import Decimal

import pytest


def _load_script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "f2a_demo_order_lifecycle.py"
    spec = importlib.util.spec_from_file_location("f2a_demo_order_lifecycle", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


script = _load_script()


class _MockExchange:
    def __init__(self):
        self.markets = {
            "BTC/USDT:USDT": {
                "id": "BTCUSDT",
                "precision": {"amount": 0.0001, "price": 0.1},
                "limits": {
                    "amount": {"min": 0.0001, "max": 1000.0},
                    "cost": {"min": 50.0, "max": None},
                },
            }
        }

    def market(self, symbol):
        return self.markets[symbol]

    def load_markets(self):
        return self.markets


def test_build_limit_order_plan_buy_stays_below_market():
    plan = script.build_limit_order_plan(
        _MockExchange(), "BTC/USDT:USDT", Decimal("65000"), "buy"
    )
    assert plan["order_type"] == "limit"
    assert plan["limit_price"] < Decimal("65000")
    assert plan["amount"] >= plan["min_amount"]
    assert plan["estimated_notional"] >= plan["min_cost"]


def test_build_limit_order_plan_sell_stays_above_market():
    plan = script.build_limit_order_plan(
        _MockExchange(), "BTC/USDT:USDT", Decimal("65000"), "sell"
    )
    assert plan["limit_price"] > Decimal("65000")
    assert plan["estimated_notional"] >= plan["min_cost"]


def test_dry_run_print_never_contains_secret(capsys):
    plan = {
        "symbol": "BTC/USDT:USDT",
        "side": "buy",
        "order_type": "limit",
        "limit_price": Decimal("58500"),
        "amount": Decimal("0.0009"),
        "min_amount": Decimal("0.0001"),
        "min_cost": Decimal("50.0"),
        "estimated_notional": Decimal("52.65"),
    }
    ctx = {
        "profile": type("P", (), {"endpoint": "https://demo-fapi.binance.com"})(),
    }
    creds = type(
        "C",
        (),
        {"source": "BINANCE_DEMO_API_KEY", "fingerprint": "0123456789abcdef"},
    )()
    script._print_dry_run(ctx, plan, creds)
    out = capsys.readouterr().out
    assert "DRY_RUN=true" in out
    assert "NO ORDER SUBMITTED" in out
    assert "secret" not in out.lower()
    assert "api_key=" not in out.lower()


def test_real_requires_confirm_flag():
    class _NeverCalledExchange:
        def __getattr__(self, name):
            raise AssertionError(f"exchange.{name} must not be called without confirm")

    ctx = {
        "environment": "demo",
        "profile": type("P", (), {"endpoint": "https://demo-fapi.binance.com"})(),
        "creds": type("C", (), {"source": "BINANCE_DEMO_API_KEY"})(),
        "exchange": _NeverCalledExchange(),
    }
    args = type("A", (), {"confirm": ""})()
    plan = {"symbol": "BTC/USDT:USDT", "side": "buy", "limit_price": Decimal("1"), "amount": Decimal("1")}
    rc = script._run_real_lifecycle(ctx, args, plan, ctx["creds"])
    assert rc == 1
