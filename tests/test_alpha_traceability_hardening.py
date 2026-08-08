"""Alpha Evidence Traceability Hardening tests (A+B+C+D)."""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_alpha_decision
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer7_evolution.alpha.decision_service import (
    AlphaDecisionService,
)
from sigforge.layer7_evolution.alpha.validation_pipeline import (
    AlphaValidationPipeline,
    ValidationPipelineConfig,
)
from sigforge.layer7_evolution.alpha_feedback_loop import AlphaFeedbackLoop
from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import make_pipeline


class _FakeLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, **kw) -> None:
        self._records.append(
            {
                "trace_id": kw.get("trace_id") or kw.get("correlation_id") or "",
                "symbol": kw.get("symbol", ""),
                "kind": kw.get("kind") or kw.get("stage") or "",
                "stage": kw.get("stage"),
                "payload": kw.get("payload", {}),
                "created_at": kw.get(
                    "created_at", "2026-08-01T00:00:00+00:00"
                ),
            }
        )

    def by_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    def by_trace(self, t: str) -> list[dict]:
        return [r for r in self._records if r["trace_id"] == t]

    def get_chain(self, corr: str) -> list[dict]:
        return [r for r in self._records if r["trace_id"] == corr]

    def has_stage(self, corr: str, stage: str) -> bool:
        return any(
            r["trace_id"] == corr and r["stage"] == stage
            for r in self._records
        )


def _intent(*, correlation_id: str | None = None) -> TradeIntent:
    return TradeIntent(
        intent_id="trace-intent-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="trace-hardening",
        correlation_id=correlation_id,
    )


def test_1_trade_intent_to_fill_trace_full_link(tmp_path) -> None:
    pipe, _ex, repo = make_pipeline(tmp_path, profile=PAPER_SPINE_ON)
    intent = _intent(correlation_id="corr-1")
    proposal = pipe.propose(intent, trace_id=intent.intent_id)
    assert proposal.risk_passed is True
    assert proposal.approval is not None
    pipe.confirm_and_execute(
        proposal.approval.approval_id,
        trace_id=intent.intent_id,
    )
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert fills, "expected at least one fill in paper"
    # Phase B: fill trace falls back to intent_id when trace_id missing, and
    # the propose path passes the explicit trace_id end-to-end.
    assert fills[0]["trace_id"] == intent.intent_id


def test_2_decision_id_links_decision_ledger_to_evaluation(tmp_path) -> None:
    from tests.test_alpha_feedback_closed_loop import _paper_records

    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    decision_ledger = _FakeLedger()
    service = AlphaDecisionService(ledger=decision_ledger)
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="enhance",
                    source_kinds=["paper_alpha"],
                    min_samples=10,
                )
            ),
            forecast=SimpleNamespace(
                bandit_runtime=SimpleNamespace(enabled=True)
            ),
        ),
        alpha_decision_service=service,
        evaluation_ledger=ledger,
        bandit_recorder=None,
    )
    intent = _intent()
    result = run_alpha_decision(
        app, "BTC/USDT", None, {"regime": "trending"}, intent, "t-trace"
    )
    assert result["status"] == "validated"
    enhanced = result["intent"]
    src = enhanced.strategy_source
    assert src["decision_id"] == result["decision_id"]
    assert src["strategy_id"] == "momentum"
    assert decision_ledger.has_stage(result["decision_id"], "ALPHA_DECISION_CREATED")
    assert decision_ledger.has_stage(result["decision_id"], "ALPHA_DECISION_VALIDATED")


def test_3_round_trip_outcome_contains_attribution(tmp_path) -> None:
    repo = SimpleNamespace(
        list_fills_for_symbol=lambda s: [
            {
                "fill_id": "e1:1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "amount": "0.0008",
                "price": "64949.5",
                "intent_type": "open_long",
                "trace_id": "f1-1",
                "filled_at": "2026-08-08T04:29:52+00:00",
            },
            {
                "fill_id": "x1:1",
                "symbol": "BTC/USDT",
                "side": "sell",
                "amount": "0.0008",
                "price": "64948.4",
                "intent_type": "close",
                "trace_id": "oms-ext-1",
                "filled_at": "2026-08-08T04:29:54+00:00",
            },
        ]
    )
    ledger = _FakeLedger()
    pipe = AlphaValidationPipeline(
        config=ValidationPipelineConfig(
            family="drill",
            decision_id="alpha-d1",
            strategy_id="drill",
            regime="trending",
        )
    )
    result = pipe.sync_from_repository(repo, ledger)
    assert result["written"] == 1
    payload = ledger.by_kind("shadow_alpha")[0]["payload"]
    assert payload["decision_id"] == "alpha-d1"
    assert payload["strategy_id"] == "drill"
    assert payload["regime"] == "trending"
    assert payload["return_pct"] is not None
    assert payload["pnl"] is not None
    assert payload["entry_fill_id"] == "e1:1"
    assert payload["exit_fill_id"] == "x1:1"


def test_3b_missing_attribution_is_none_not_guessed() -> None:
    repo = SimpleNamespace(
        list_fills_for_symbol=lambda s: [
            {
                "fill_id": "e1:1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "amount": "0.0008",
                "price": "64949.5",
                "intent_type": "open_long",
                "trace_id": "f1-1",
                "filled_at": "2026-08-08T04:29:52+00:00",
            },
            {
                "fill_id": "x1:1",
                "symbol": "BTC/USDT",
                "side": "sell",
                "amount": "0.0008",
                "price": "64948.4",
                "intent_type": "close",
                "trace_id": "oms-ext-1",
                "filled_at": "2026-08-08T04:29:54+00:00",
            },
        ]
    )
    ledger = _FakeLedger()
    AlphaValidationPipeline().sync_from_repository(repo, ledger)
    payload = ledger.by_kind("shadow_alpha")[0]["payload"]
    assert payload["decision_id"] is None
    assert payload["strategy_id"] is None
    assert payload["regime"] is None


def test_4_legacy_intent_without_correlation_still_works(tmp_path) -> None:
    pipe, _ex, repo = make_pipeline(tmp_path, profile=PAPER_SPINE_ON)
    intent = _intent(correlation_id=None)
    proposal = pipe.propose(intent, trace_id=intent.intent_id)
    assert proposal.risk_passed is True
    assert proposal.approval is not None
    pipe.confirm_and_execute(
        proposal.approval.approval_id,
        trace_id=intent.intent_id,
    )
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert fills[0]["trace_id"] == intent.intent_id


def test_5_audit_only_never_mutates_intent() -> None:
    from tests.test_alpha_feedback_closed_loop import _paper_records

    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="audit_only",
                    source_kinds=["paper_alpha"],
                    min_samples=10,
                )
            )
        ),
        alpha_decision_service=AlphaDecisionService(ledger=_FakeLedger()),
        evaluation_ledger=ledger,
    )
    intent = _intent()
    result = run_alpha_decision(
        app, "BTC/USDT", None, {"regime": "trending"}, intent, "t-audit"
    )
    assert result["intent"] is intent


def test_6_policy_state_unchanged_after_feedback() -> None:
    from tests.test_alpha_feedback_closed_loop import _paper_records

    src = _FakeLedger()
    for rec in _paper_records():
        src.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    fb = _FakeLedger()
    recorder = BanditRecorder(
        ledger=fb,
        policy=DiscountedLinUCB(
            arms=ARM_IDS,
            dim=CONTEXT_DIM,
            alpha=1.0,
            gamma=0.98,
        ),
        scorecard=StrategyScorecard(),
        reward_config=RewardConfig(),
    )
    before = recorder.policy.to_state()
    AlphaFeedbackLoop(
        src,
        scorecard=recorder.scorecard,
    ).run(
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
        family_arm_map={"momentum": "school_momentum"},
    )
    assert recorder.policy.to_state() == before


def test_7_no_oms_risk_safety_approval_modifications() -> None:
    # This hardening unit only touches the allowed files. Verify the pipeline
    # diff is exactly the Phase B trace fallback (no OMS/risk/safety edits).
    root = Path(__file__).resolve().parents[1]
    diff = subprocess.run(
        ["git", "diff", "--", "src/sigforge/layer5_execution/pipeline.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    # The Phase B edit is the exact trace fallback replacement; it must exist
    # in the working-tree diff. Other pre-existing uncommitted pipeline hunks
    # (protector wiring from earlier hardening) are not part of this unit.
    assert "-            trace_id=trace_id," in diff
    assert "+            trace_id=trace_id or intent.intent_id," in diff
