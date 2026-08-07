"""WP-08F F-2C: position reconcile drill script dry-run / fail-closed tests."""

from __future__ import annotations

from decimal import Decimal


def _load_script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "f2c_demo_position_reconcile.py"
    spec = importlib.util.spec_from_file_location("f2c_demo_position_reconcile", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


script = _load_script()


def test_signed_position_from_fills_net():
    fills = [
        {"side": "buy", "amount": "0.0008"},
        {"side": "sell", "amount": "0.0003"},
    ]
    assert script._signed_position_from_fills(fills) == Decimal("0.0005")


def test_three_way_reconcile_all_equal():
    ok, reasons = script._reconcile_three_way(
        {"exchange": Decimal("0.0008"), "internal": Decimal("0.0008"), "ledger": Decimal("0.0008")}
    )
    assert ok and reasons == []


def test_three_way_reconcile_internal_ledger_mismatch():
    ok, reasons = script._reconcile_three_way(
        {"exchange": Decimal("0.0008"), "internal": Decimal("0.0008"), "ledger": Decimal("0")}
    )
    assert not ok
    assert any("internal != ledger" in r for r in reasons)


def test_dry_run_print_never_contains_secret(capsys):
    ctx = {"profile": type("P", (), {"endpoint": "https://demo-fapi.binance.com"})()}
    creds = type(
        "C",
        (),
        {"source": "BINANCE_DEMO_API_KEY", "fingerprint": "0123456789abcdef"},
    )()
    plan = {"symbol": "BTC/USDT", "ccxt_symbol": "BTC/USDT:USDT", "side": "buy"}
    script._print_dry_run(ctx, creds, plan)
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
    plan = {"symbol": "BTC/USDT", "ccxt_symbol": "BTC/USDT:USDT", "side": "buy"}
    rc = script._real_reconcile(ctx, args, plan, ctx["creds"])
    assert rc == 1
