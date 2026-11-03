"""WP-08F F1-D~H: Demo drill script dry-run / fail-closed unit tests.

These tests never submit an order and never touch the network.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest


def _load_drill():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "f1_demo_order_drill.py"
    spec = importlib.util.spec_from_file_location("f1_demo_order_drill", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


drill = _load_drill()


class _MockExchange:
    """ccxt-shaped minimal exchange for metadata / precision tests."""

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

    def amount_to_precision(self, symbol, amount):
        # ccxt rounds down to the step (0.0001).
        return f"{float(amount) // 0.0001 * 0.0001:.4f}"

    def fetch_ticker(self, symbol):
        return {"last": 65000.0}


def test_calculate_min_test_amount_respects_floor_and_precision():
    ex = _MockExchange()
    result = drill.calculate_min_test_amount(ex, "BTC/USDT:USDT")
    # floor = max(0.0001, 50/65000) ~= 0.000769 -> normalized up to 0.0008
    assert result["min_amount"] == Decimal("0.0001")
    assert result["min_cost"] == Decimal("50.0")
    assert result["normalized_amount"] == Decimal("0.0008")
    assert result["normalized_amount"] >= result["requested_amount"]


def test_calculate_min_test_amount_fails_closed_without_minimum():
    ex = _MockExchange()
    ex.markets["BTC/USDT:USDT"]["limits"]["amount"]["min"] = 0
    ex.markets["BTC/USDT:USDT"]["limits"]["cost"]["min"] = 0
    with pytest.raises(RuntimeError):
        drill.calculate_min_test_amount(ex, "BTC/USDT:USDT")


def test_resolve_ccxt_symbol_prefers_linear_format():
    ex = _MockExchange()
    assert drill._resolve_ccxt_symbol(ex, "BTC/USDT") == "BTC/USDT:USDT"


def test_demo_exchange_rejects_non_demo_env(monkeypatch):
    monkeypatch.setenv("BINANCE_MAINNET_API_KEY", "mainnet-key")
    monkeypatch.setenv("BINANCE_MAINNET_API_SECRET", "mainnet-secret")
    with pytest.raises(RuntimeError):
        drill._demo_exchange("mainnet")
    with pytest.raises(RuntimeError):
        drill._demo_exchange("testnet")


def test_real_fail_closed_gate_requires_all_conditions():
    from sigforge.core.config.binance_env import BinanceEnvironment

    ctx = {
        "environment": BinanceEnvironment.DEMO,
        "profile": SimpleNamespace(endpoint="https://demo-fapi.binance.com"),
        "creds": SimpleNamespace(source="BINANCE_DEMO_API_KEY"),
    }
    args = SimpleNamespace(real=True)
    # All conditions met: passes (no exception).
    drill._real_fail_closed_gate(ctx, args)

    bad_endpoint = dict(ctx, profile=SimpleNamespace(endpoint="https://fapi.binance.com"))
    with pytest.raises(RuntimeError):
        drill._real_fail_closed_gate(bad_endpoint, args)

    bad_source = dict(ctx, creds=SimpleNamespace(source="BINANCE_API_KEY"))
    with pytest.raises(RuntimeError):
        drill._real_fail_closed_gate(bad_source, args)


def test_dry_run_print_never_contains_secret(capsys):
    plan = {
        "endpoint": "https://demo-fapi.binance.com",
        "credential_source": "BINANCE_DEMO_API_KEY",
        "credential_fingerprint": "0123456789abcdef",
        "ccxt_symbol": "BTC/USDT:USDT",
        "side": "buy",
        "order_type": "market",
        "amount": {
            "requested_amount": Decimal("0.000769"),
            "normalized_amount": Decimal("0.0008"),
            "min_amount": Decimal("0.0001"),
            "min_cost": Decimal("50.0"),
        },
        "last_price": Decimal("65000"),
    }
    drill._print_secret_safe(plan)
    out = capsys.readouterr().out
    assert "DRY_RUN=true" in out
    assert "NO ORDER SUBMITTED" in out
    assert "secret" not in out.lower()
    assert "api_key=" not in out.lower()
    assert "api_secret" not in out.lower()


class _PositionReadFails:
    """Exchange whose position read raises (venue unavailable)."""

    def __init__(self):
        self.calls = 0

    def fetch_position_size(self, symbol):
        self.calls += 1
        raise RuntimeError("venue position API unavailable")


def test_read_position_fails_closed_instead_of_returning_zero():
    """Position read failure must stop the drill, never masquerade as flat."""
    sf = SimpleNamespace(pipeline=SimpleNamespace(exchange=_PositionReadFails()))
    with pytest.raises(RuntimeError):
        drill._read_position(sf, "BTC/USDT")


def test_verify_reconciliation_returns_false_on_venue_error():
    """Reconciliation failure must be observable so cleanup is not attempted."""

    class _FailingExchange:
        def fetch_order(self, order_id, symbol):
            raise RuntimeError("venue query failed")

        def fetch_position_size(self, symbol):
            raise RuntimeError("venue position API unavailable")

    sf = SimpleNamespace(pipeline=SimpleNamespace(exchange=_FailingExchange()))
    order = SimpleNamespace(exchange_order_id="o1", order_id="o1", success=True)
    assert drill._verify_reconciliation(sf, order, "BTC/USDT") is False
