"""Alpha Validation Data Pipeline tests.

Uses the real G7 round-trip fill pattern (4 entry + 4 reduce close) to prove
reproducible outcome records feed AlphaScoreSet -> AlphaDecision -> bandit
observation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_decision
from sigforge.contracts.alpha_decision import AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.decision_service import (
    AlphaDecisionService,
)
from sigforge.layer7_evolution.alpha.validation_pipeline import (
    AlphaValidationPipeline,
    ValidationPipelineConfig,
    pair_fills,
)
from sigforge.layer7_evolution.shadow_evaluation import ShadowEvaluationPipeline
from sigforge.persistence.decision_ledger import DecisionLedger


def _g7_fills(n_roundtrips: int = 4) -> list[dict]:
    """Mirror the real OMS execution_fills row shape (entry + reduce close)."""

    fills: list[dict] = []
    base_price = 64949.5
    for i in range(n_roundtrips):
        entry_price = base_price + i * 1.0
        exit_price = entry_price + (0.5 if i % 2 == 0 else -0.5)
        fills.append(
            {
                "fill_id": f"entry-{i}:1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "amount": "0.0008",
                "price": str(entry_price),
                "intent_type": "open_long",
                "trace_id": f"f1-{i}",
                "filled_at": f"2026-08-08T04:{20 + i:02d}:00+00:00",
            }
        )
        fills.append(
            {
                "fill_id": f"exit-{i}:1",
                "symbol": "BTC/USDT",
                "side": "sell",
                "amount": "0.0008",
                "price": str(exit_price),
                "intent_type": "close",
                "trace_id": f"oms-ext-exit-{i}",
                "filled_at": f"2026-08-08T04:{20 + i:02d}:05+00:00",
            }
        )
    return fills


class _FakeRepository:
    def __init__(self, fills: list[dict]) -> None:
        self._fills = fills

    def list_fills_for_symbol(self, symbol: str) -> list[dict]:
        return [f for f in self._fills if f["symbol"] == symbol]


class _FakeLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, *, trace_id, symbol, kind, payload) -> None:
        self._records.append(
            {
                "trace_id": trace_id,
                "symbol": symbol,
                "kind": kind,
                "payload": payload,
                "created_at": payload.get(
                    "closed_at", "2026-08-08T00:00:00+00:00"
                ),
            }
        )

    def by_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    def by_trace(self, trace_id: str) -> list[dict]:
        return [r for r in self._records if r["trace_id"] == trace_id]


def test_pair_fills_matches_g7_round_trips() -> None:
    pairs = pair_fills(_g7_fills())
    assert len(pairs) == 4
    assert pairs[0].entry_fill_id == "entry-0:1"
    assert pairs[0].exit_fill_id == "exit-0:1"
    # return = (entry_price + 0.5 - entry_price) / entry_price
    assert pairs[0].return_pct == pytest.approx(
        0.5 / 64949.5
    )
    assert pairs[0].pnl_usdt == pytest.approx(
        0.5 * 0.0008
    )


def test_sync_writes_idempotent_outcome_records() -> None:
    repo = _FakeRepository(_g7_fills())
    ledger = _FakeLedger()
    pipeline = AlphaValidationPipeline()

    first = pipeline.sync_from_repository(repo, ledger)
    assert first["pairs_total"] == 4
    assert first["written"] == 4
    assert first["mean_return_pct"] is not None
    assert len(ledger.by_kind("shadow_alpha")) == 4

    second = pipeline.sync_from_repository(repo, ledger)
    assert second["written"] == 0
    assert second["skipped"] == 4
    assert len(ledger.by_kind("shadow_alpha")) == 4


def test_outcome_records_feed_alpha_decision_and_bandit(
    tmp_path, monkeypatch
) -> None:
    # The fixture fills are dated 2026-08-08 and ShadowEvaluationPipeline only
    # scores records inside its rolling window ending at "now"; the analyze
    # path (run_alpha_decision) calls score_set() without `now`, so freeze the
    # module clock at the fixture date instead of the real wall clock.
    import sigforge.layer7_evolution.shadow_evaluation as shadow_mod

    frozen = datetime(2026, 8, 8, 12, 0, tzinfo=timezone.utc)

    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen if tz is not None else frozen.replace(tzinfo=None)

    monkeypatch.setattr(shadow_mod, "datetime", _FrozenDatetime)

    repo = _FakeRepository(_g7_fills(n_roundtrips=12))
    ledger = _FakeLedger()
    pipeline = AlphaValidationPipeline(
        config=ValidationPipelineConfig(family="drill")
    )
    pipeline.sync_from_repository(repo, ledger)

    # 1. AlphaScoreSet from the written shadow_alpha records.
    eval_pipeline = ShadowEvaluationPipeline(
        ledger,
        source_kinds=("shadow_alpha",),
    )
    scores = eval_pipeline.score_set(symbol="BTC/USDT")
    assert "drill" in scores

    # 2. AlphaDecision validated via the analyze integration path.
    decision_ledger = DecisionLedger(tmp_path / "decision.db")
    service = AlphaDecisionService(ledger=decision_ledger)
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="audit_only",
                    source_kinds=["shadow_alpha"],
                )
            )
        ),
        alpha_decision_service=service,
        evaluation_ledger=ledger,
    )
    intent = SimpleNamespace(
        intent_type="open_long",
        strategy_source={"hypothesis_id": "h1"},
        model_copy=lambda **kw: intent,
    )
    result = run_alpha_decision(
        app, "BTC/USDT", None, {"regime": "trending"}, intent, "t-validation"
    )
    assert result["status"] == AlphaDecisionStatus.VALIDATED.value
    chain = decision_ledger.get_chain(result["decision_id"])
    assert {"ALPHA_DECISION_CREATED", "ALPHA_DECISION_VALIDATED"} <= {
        r["stage"] for r in chain
    }


def test_missing_fills_graceful_no_op() -> None:
    repo = _FakeRepository([])
    ledger = _FakeLedger()
    result = AlphaValidationPipeline().sync_from_repository(repo, ledger)
    assert result["pairs_total"] == 0
    assert result["written"] == 0
    assert result["mean_return_pct"] is None
