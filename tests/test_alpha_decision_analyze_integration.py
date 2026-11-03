"""Phase P0-1b: AlphaDecision integration into analyze pipeline tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_decision
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer7_evolution.alpha.decision_service import (
    AlphaDecisionService,
)
from sigforge.persistence.decision_ledger import DecisionLedger


class _FakeEvalLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def by_kind(self, kind: str) -> list[dict]:
        if kind != "shadow_alpha":
            return []
        return list(self._records)

    def append(self, **kwargs) -> None:
        self._records.append(
            {
                "trace_id": kwargs["trace_id"],
                "symbol": kwargs["symbol"],
                "kind": kwargs["kind"],
                "payload": kwargs["payload"],
            }
        )

    def error_records(self) -> list[dict]:
        return [r for r in self._records if r["kind"] == "alpha_decision_error"]


def _shadow_records(n: int = 12) -> list[dict]:
    base = datetime.now(timezone.utc) - timedelta(days=n)
    return [
        {
            "trace_id": f"shadow-{i}",
            "symbol": "BTC/USDT",
            "kind": "shadow_alpha",
            "regime": "trending",
            "created_at": (base + timedelta(days=i)).isoformat(),
            "payload": {
                "symbol": "BTC/USDT",
                "family": "momentum",
                "pnl": 1.0,
                "return_pct": 0.01 if i % 2 == 0 else -0.002,
            },
        }
        for i in range(n)
    ]


def _intent(*, strategy_source: dict | None = None) -> TradeIntent:
    return TradeIntent(
        intent_id="council-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="council",
        strategy_source=strategy_source
        or {"hypothesis_id": "h1", "agent_id": "a1"},
    )


def _app(
    tmp_path,
    *,
    mode: str,
    eval_ledger: _FakeEvalLedger | None = None,
) -> SimpleNamespace:
    ledger = DecisionLedger(tmp_path / "decision.db")
    service = AlphaDecisionService(ledger=ledger)
    return SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(decision=SimpleNamespace(integration_mode=mode))
        ),
        alpha_decision_service=service,
        evaluation_ledger=eval_ledger or _FakeEvalLedger(),
    )


def _state() -> dict:
    return {"regime": "trending"}


def test_off_mode_no_audit_and_intent_unchanged(tmp_path) -> None:
    app = _app(tmp_path, mode="off")
    intent = _intent()
    result = run_alpha_decision(
        app, "BTC/USDT", None, _state(), intent, "trace-1"
    )
    assert result["skipped"] is True
    assert result["intent"] is intent
    assert app.alpha_decision_service._ledger.get_chain(
        result.get("decision_id", "x")
    ) == []


def test_audit_only_writes_audit_and_intent_untouched(tmp_path) -> None:
    eval_ledger = _FakeEvalLedger()
    eval_ledger._records = _shadow_records()
    app = _app(tmp_path, mode="audit_only", eval_ledger=eval_ledger)
    intent = _intent()
    result = run_alpha_decision(
        app, "BTC/USDT", None, _state(), intent, "trace-1"
    )
    assert result["status"] == "validated"
    chain = app.alpha_decision_service._ledger.get_chain(
        result["decision_id"]
    )
    assert {"ALPHA_DECISION_CREATED", "ALPHA_DECISION_VALIDATED"} <= {
        r["stage"] for r in chain
    }
    assert result["intent"] is intent  # audit_only: never mutate the intent


def test_enhance_adds_metadata_keeps_trade_params(tmp_path) -> None:
    eval_ledger = _FakeEvalLedger()
    eval_ledger._records = _shadow_records()
    app = _app(tmp_path, mode="enhance", eval_ledger=eval_ledger)
    intent = _intent()
    before = intent.model_dump(mode="json")
    result = run_alpha_decision(
        app, "BTC/USDT", None, _state(), intent, "trace-1"
    )
    enhanced = result["intent"]
    assert result.get("enhanced") is True
    src = enhanced.strategy_source
    assert src["hypothesis_id"] == "h1"  # original preserved
    assert src["agent_id"] == "a1"
    assert src["strategy_id"] == "momentum"
    assert src["decision_id"] == result["decision_id"]
    after = enhanced.model_dump(mode="json")
    # Trade parameters must be identical: direction, size, symbol, entries/exits.
    assert after["intent_type"] == before["intent_type"]
    assert after["entry"] == before["entry"]
    assert after["exit"] == before["exit"]
    assert after["symbol"] == before["symbol"]
    assert after["confidence"] == before["confidence"]


def test_alpha_exception_never_blocks_council_path(tmp_path, monkeypatch) -> None:
    app = _app(tmp_path, mode="audit_only")
    intent = _intent()

    def _boom(**kwargs):
        raise RuntimeError("alpha layer boom")

    monkeypatch.setattr(
        app.alpha_decision_service, "build_decision", _boom
    )
    result = run_alpha_decision(
        app, "BTC/USDT", None, _state(), intent, "trace-1"
    )
    assert result["skipped"] is True
    assert "alpha layer boom" in result["error"]
    assert result["intent"] is intent
    assert len(app.evaluation_ledger.error_records()) == 1


def test_no_service_recorded_as_error_not_raised(tmp_path) -> None:
    eval_ledger = _FakeEvalLedger()
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(integration_mode="audit_only")
            )
        ),
        alpha_decision_service=None,
        evaluation_ledger=eval_ledger,
    )
    intent = _intent()
    result = run_alpha_decision(
        app, "BTC/USDT", None, _state(), intent, "trace-1"
    )
    assert result["error"] == "alpha_decision_service_missing"
    assert result["intent"] is intent
    assert eval_ledger.error_records()[0]["payload"]["reason"] == (
        "alpha_decision_service_missing"
    )
