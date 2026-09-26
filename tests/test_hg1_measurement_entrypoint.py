"""Canonical live measurement entrypoint (HG-1 Attempt #2 capability B).

The script is thin orchestration: it may only assemble collaborators and hand control to
``application.futures_declaration_measurement.run_measurement``.  These tests cover the
human gate ordering (before any credential/network work), the preview default, the exact
runner wiring, the evidence sink and the absence of a second execution chain.

No order endpoint is called: the runner is replaced by a recording fake.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.futures_declaration_measurement import DeclarationMeasurementError

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/bm_edge_futures_declaration_execute.py"
CONFIRM = "APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER"


def _load_script():
    spec = importlib.util.spec_from_file_location("bm_edge_declaration_execute_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Scope:
    symbol = "SOLUSDT"
    research_unit_ref = "BM-EDGE-FUTURES-ROUNDTRIP-1"
    authorization_id = "HG-1-SOLUSDT-1"
    declaration_path = "declaration.json"
    declaration_fingerprint = "f" * 64
    mapping_fingerprint = "m" * 64
    attempt_cap = 1
    measurement_direction = "LONG"
    maximum_notional = Decimal("50")
    window_start = __import__("datetime").datetime(
        2026, 9, 25, 14, 50, 29, tzinfo=__import__("datetime").timezone.utc
    )
    window_end = __import__("datetime").datetime(
        2026, 9, 26, 14, 50, 29, tzinfo=__import__("datetime").timezone.utc
    )


class _PreviewClient:
    _base_url = "https://fapi.binance.com"
    _credentials = type("C", (), {"fingerprint": "feb7613d", "api_key": "k", "api_secret": "s"})()
    available = True

    def fetch_venue_filter(self, symbol: str):
        return type(
            "V",
            (),
            {"status": "TRADING", "qty_step": "0.01", "min_qty": "0.01", "min_notional": "5"},
        )()

    def fetch_reference_price(self, symbol: str):
        return Decimal("120.40")


@pytest.fixture()
def script(monkeypatch):
    module = _load_script()
    monkeypatch.setattr(module, "load_and_validate_declaration", lambda *a, **k: _Scope())
    return module


def test_execute_requires_the_exact_confirmation_before_any_credential_work(script, monkeypatch):
    def _boom(*a, **k):  # pragma: no cover - must never run
        raise AssertionError("credentials must not be resolved before the human gate")

    monkeypatch.setattr(script, "resolve_binance_credentials", _boom)
    monkeypatch.setattr(script, "_run_live", _boom)
    for wrong in ("", "approve real solusdt futures measurement order", "yes"):
        with pytest.raises(DeclarationMeasurementError, match="ORDER_CONFIRMATION_MISSING"):
            script.main(["--declaration", "x.json", "--execute", "--order-confirmation", wrong])


def test_preview_only_is_the_default_and_never_enters_the_live_branch(
    script, monkeypatch, capsys
):
    monkeypatch.setattr(script, "_credentialed_client", lambda: _PreviewClient())
    monkeypatch.setattr(
        script, "_run_live", lambda *a, **k: pytest.fail("live branch must not run")
    )
    assert script.main(["--declaration", "x.json"]) == 0
    out = capsys.readouterr().out
    assert "REAL SOLUSDT FUTURES MEASUREMENT ORDER PREVIEW" in out
    assert "STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED" in out


def test_execute_reports_a_denied_replay_as_a_failure_not_a_success(
    script, monkeypatch, capsys
):
    monkeypatch.setattr(script, "resolve_binance_credentials", lambda: object())
    monkeypatch.setattr(script, "BinanceFuturesMeasurementOrderClient", lambda **kw: object())

    def _denied(*a, **k):
        raise DeclarationMeasurementError("ATTEMPT_ALREADY_CONSUMED:HG-1-SOLUSDT-1#1")

    monkeypatch.setattr(script, "_run_live", _denied)
    assert script.main(["--declaration", "x.json", "--execute", "--order-confirmation", CONFIRM]) == 2
    assert "MEASUREMENT FAILED: ATTEMPT_ALREADY_CONSUMED" in capsys.readouterr().out


def test_run_live_hands_control_to_the_canonical_runner_only(script, monkeypatch):
    calls: dict = {}

    async def fake_run_measurement(scope, **kwargs):
        calls["scope"] = scope
        calls.update(kwargs)
        return type(
            "Result",
            (),
            {
                "research_run_id": "run-1",
                "attempt_id": "HG-1-SOLUSDT-1#1",
                "sample": type("S", (), {"state": "COMPLETE"})(),
                "evidence_path": "data/futures_measurement/unit/evidence.jsonl",
                "entry_fill": type("F", (), {"fill_id": "2"})(),
                "exit_fill": type("F", (), {"fill_id": "4"})(),
            },
        )()

    monkeypatch.setattr(script, "run_measurement", fake_run_measurement)
    persisted: list = []
    monkeypatch.setattr(
        script, "persist_evidence", lambda unit_ref, record: persisted.append((unit_ref, record))
    )
    order_client = _PreviewClient()
    summary = script._run_live(_Scope(), order_client, confirmation=CONFIRM, credentials=object())

    assert calls["client"] is order_client
    assert calls["confirmation"] == CONFIRM
    assert calls["account_scope"] == "FUT-ACCT-SCOPE-1"
    assert calls["capture_seconds"] == script.CAPTURE_SECONDS_MAX
    assert calls["poll_deadline_s"] == script.POLL_DEADLINE_S
    assert calls["funding_adapter"].real_venue is True
    assert calls["funding_adapter"]._client is order_client  # one transport, no second client
    assert calls["position_reader"] is not None
    # the declaration-plane replay guard is always wired on the live path
    assert calls["attempt_store"].unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    assert summary["sample_state"] == "COMPLETE"
    assert summary["attempt_id"] == "HG-1-SOLUSDT-1#1"

    # the evidence sink goes through the canonical evidence module, not a bespoke writer
    calls["evidence_recorder"]({"attempt_id": "a1"})
    assert persisted == [("BM-EDGE-FUTURES-ROUNDTRIP-1", {"attempt_id": "a1"})]


def test_script_imports_no_legacy_execution_chain_and_no_raw_transport():
    source = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    assert not [name for name in imported if "sample1" in name]
    assert "urllib" not in source
    assert "submit_market_hedge_order" not in source
    assert "_fill_from_row" not in source
