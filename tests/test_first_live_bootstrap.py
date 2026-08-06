"""First-Live Bootstrap Exception — frozen-spec TDD suite.

Covers: state machine, SQLite CAS single-flight, nonce, operator identity,
expiry, consume-on-fill (incl. partial), crash/restart A-D, concurrency,
ordinary-path non-regression, I11 risk-parameter snapshot equivalence, and
the 50-samples / 14-day Phase-2 semantics.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.first_live_bootstrap import (
    BootstrapConflict,
    BootstrapDenied,
    FirstLiveBootstrap,
)
from sigforge.contracts.intent import IntentType
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate_phased
from sigforge.layer7_evolution.alpha.sample_progress import build_live_sample_progress
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.repository import Repository
from tests.conftest import seed_execution_truth_ok, seed_safety_normal
from tests.integration.spine_fixtures import make_intent, make_limits


class Clock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 8, 6, 4, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "bootstrap.db")


@pytest.fixture
def audit_dir(tmp_path: Path) -> Path:
    return tmp_path / "audit"


@pytest.fixture
def clock() -> Clock:
    return Clock()


def make_bs(repo: Repository, audit_dir: Path, clock: Clock, operator: str = "tester") -> FirstLiveBootstrap:
    return FirstLiveBootstrap(repo, audit_dir=audit_dir, operator=operator, clock=clock)


def authorize_one(bs: FirstLiveBootstrap, symbol: str = "SOL/USDT") -> str:
    seed_safety_normal(bs.repo)
    seed_execution_truth_ok(bs.repo)
    rec = bs.request(symbol)
    auth_id = rec["auth_id"]
    nonce = rec["nonce"]
    bs.authorize(auth_id, nonce, operator="tester")
    return auth_id


def claim_one(bs: FirstLiveBootstrap, symbol: str = "SOL/USDT") -> str:
    auth_id = authorize_one(bs, symbol=symbol)
    assert bs.claim(symbol, correlation_id="corr-1") is not None
    return auth_id


def valid_proof(
    auth_id: str,
    symbol: str,
    clock: Clock,
    *,
    correlation_id: str | None = "corr-1",
    generated_ago: int = 60,
    valid_sec: int = 120,
    evidence_overrides: dict | None = None,
    verdict: str = "VERIFIED_NO_FILL_NO_ORDER",
) -> dict:
    now = clock()
    evidence = {
        "truth_verified": True,
        "reconciliation_pass": True,
        "opens_blocked": False,
        "local_order_absent": True,
        "local_fill_absent": True,
        "venue_order_absent": True,
        "venue_position_verified": True,
    }
    if evidence_overrides:
        evidence.update(evidence_overrides)
    return {
        "verdict": verdict,
        "auth_id": auth_id,
        "symbol": symbol,
        "correlation_id": correlation_id,
        "generated_at": (now - timedelta(seconds=generated_ago)).isoformat(),
        "expires_at": (
            now + timedelta(seconds=valid_sec - generated_ago)
        ).isoformat(),
        "evidence": evidence,
        "error": None,
    }


# ---------------------------------------------------------------------------
# 1. State machine: requested -> authorized -> in_flight -> consumed
# ---------------------------------------------------------------------------


def test_request_creates_requested_with_nonce_and_ttl(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    assert rec["status"] == "requested"
    assert rec["symbol"] == "SOL/USDT"
    assert len(rec["nonce"]) == 6
    assert rec["ttl_min"] == FirstLiveBootstrap.DEFAULT_TTL_MIN
    assert rec["request_expires_at"] is not None
    assert bs.status()["auth_id"] == rec["auth_id"]


def test_request_ttl_bounds(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    with pytest.raises(ValueError):
        bs.request("SOL/USDT", ttl_min=0)
    with pytest.raises(ValueError):
        bs.request("SOL/USDT", ttl_min=FirstLiveBootstrap.MAX_TTL_MIN + 1)


def test_authorize_transitions_to_authorized(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT", ttl_min=60)
    auth = bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    assert auth["status"] == "authorized"
    assert auth["authorized_by"] == "tester"
    assert auth["authorized_at"] == clock().isoformat()
    assert auth["expires_at"] == (clock() + timedelta(minutes=60)).isoformat()
    assert auth.get("nonce") is None


def test_claim_transitions_to_in_flight(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    claimed = bs.claim("SOL/USDT", correlation_id="corr-x")
    assert claimed is not None
    assert claimed["status"] == "in_flight"
    assert claimed["correlation_id"] == "corr-x"
    assert claimed["reservation_token"]
    assert bs.status()["status"] == "in_flight"


def test_consume_transitions_to_consumed_permanent(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    consumed = bs.consume(auth_id, fill_id="fill-1", order_id="ord-1")
    assert consumed["status"] == "consumed"
    assert consumed["fill_id"] == "fill-1"
    assert consumed["order_id"] == "ord-1"
    assert consumed["consumed_at"] == clock().isoformat()
    # tombstone: re-consume is idempotent (crash-recovery replay safe)
    again = bs.consume(auth_id, fill_id="fill-1", order_id="ord-1")
    assert again["status"] == "consumed"
    # a different authorization cannot consume this tombstone
    with pytest.raises(BootstrapConflict):
        bs.consume("bt-auth-other", fill_id="fill-x")
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    with pytest.raises(BootstrapConflict):
        bs.release(auth_id, proof, operator="tester", reason="nope")
    with pytest.raises(BootstrapConflict):
        bs.invalidate(auth_id, operator="tester", reason="nope")
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")


def test_consume_idempotent_when_already_consumed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    bs.consume(auth_id, fill_id="fill-1")
    again = bs.consume(auth_id, fill_id="fill-1", order_id="ord-9")
    assert again["status"] == "consumed"
    assert again["fill_id"] == "fill-1"


def test_consume_requires_in_flight(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    with pytest.raises(BootstrapConflict):
        bs.consume(auth_id, fill_id="fill-1")


# ---------------------------------------------------------------------------
# 2. Expiry / invalidate / release
# ---------------------------------------------------------------------------


def test_authorized_expires_and_claim_denied(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)  # ttl default 1440 min
    clock.advance(FirstLiveBootstrap.DEFAULT_TTL_MIN * 60 + 1)
    assert bs.claim("SOL/USDT", correlation_id="c") is None
    assert bs.status()["status"] == "expired"
    with pytest.raises(BootstrapDenied):
        bs.validate_for_confirm(auth_id, symbol="SOL/USDT")


def test_request_expiry_blocks_authorize(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    clock.advance(FirstLiveBootstrap.REQUEST_TTL_SEC + 1)
    with pytest.raises(BootstrapDenied):
        bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    assert bs.status()["status"] == "requested"


def test_invalidate_blocks_all_paths(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    bs.invalidate(auth_id, operator="tester", reason="abort")
    assert bs.status()["status"] == "invalidated"
    assert bs.claim("SOL/USDT") is None
    with pytest.raises(BootstrapDenied):
        bs.validate_for_confirm(auth_id, symbol="SOL/USDT")


def test_release_requires_operator_and_reason(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    # reason-only release is forbidden (I13): proof is mandatory
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, None, operator="tester", reason="reason only")
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    rel = bs.release(auth_id, proof, operator="tester", reason="recovery ok")
    assert rel["status"] == "authorized"
    assert rel["released_at"] is not None
    assert rel["release_reason"] == "recovery ok"


def test_release_uses_operator_fallback_chain(repo, audit_dir, clock, monkeypatch) -> None:
    monkeypatch.setenv("SIGFORGE_OPERATOR", "release-op")
    bs = FirstLiveBootstrap(repo, audit_dir=audit_dir, clock=clock)
    auth_id = claim_one(bs)
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    rel = bs.release(auth_id, proof, operator="", reason="no fill provable")
    assert rel["released_by"] == "release-op"


def test_release_not_allowed_from_consumed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    bs.consume(auth_id, fill_id="f")
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    with pytest.raises(BootstrapConflict):
        bs.release(auth_id, proof, operator="tester", reason="x")


def test_expired_never_auto_renews(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    clock.advance(FirstLiveBootstrap.DEFAULT_TTL_MIN * 60 + 5)
    assert bs.claim("SOL/USDT") is None
    assert bs.status()["status"] == "expired"
    # no automatic re-authorization: status remains expired
    assert bs.status()["status"] == "expired"


def test_new_request_allowed_after_expired_not_after_consumed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    clock.advance(FirstLiveBootstrap.DEFAULT_TTL_MIN * 60 + 5)
    assert bs.claim("SOL/USDT") is None
    rec = bs.request("SOL/USDT")
    assert rec["status"] == "requested"
    assert rec["auth_id"] != auth_id
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    assert bs.claim("SOL/USDT", correlation_id="c2") is not None
    bs.consume(rec["auth_id"], fill_id="f")
    # consumed tombstone is permanent
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")


# ---------------------------------------------------------------------------
# 3. Nonce single-use + operator identity
# ---------------------------------------------------------------------------


def test_nonce_single_use(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    with pytest.raises(BootstrapDenied):
        bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")


def test_authorize_wrong_nonce_denied_and_preserves_request(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    with pytest.raises(BootstrapDenied):
        bs.authorize(rec["auth_id"], "zzzzzz", operator="tester")
    assert bs.status()["status"] == "requested"
    assert bs.status()["nonce"] == rec["nonce"]


def test_authorize_missing_auth_id_denied(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    with pytest.raises(BootstrapDenied):
        bs.authorize("bt-auth-nope", "abcdef", operator="tester")


def test_operator_identity_precedence(repo, audit_dir, clock, monkeypatch) -> None:
    monkeypatch.delenv("SIGFORGE_OPERATOR", raising=False)
    monkeypatch.setattr("sigforge.application.first_live_bootstrap.getpass.getuser", lambda: "os-user")
    bs = FirstLiveBootstrap(repo, audit_dir=audit_dir, clock=clock)
    rec = bs.request("SOL/USDT")
    auth = bs.authorize(rec["auth_id"], rec["nonce"])  # no explicit operator
    assert auth["authorized_by"] == "os-user"

    monkeypatch.setenv("SIGFORGE_OPERATOR", "env-operator")
    bs.invalidate(rec["auth_id"], operator="tester", reason="rotate")
    rec2 = bs.request("SOL/USDT")
    auth2 = bs.authorize(rec2["auth_id"], rec2["nonce"])
    assert auth2["authorized_by"] == "env-operator"

    bs.invalidate(rec2["auth_id"], operator="tester", reason="rotate")
    rec3 = bs.request("SOL/USDT")
    auth3 = bs.authorize(rec3["auth_id"], rec3["nonce"], operator="explicit-op")
    assert auth3["authorized_by"] == "explicit-op"


def test_operator_identity_empty_rejected(repo, audit_dir, clock, monkeypatch) -> None:
    monkeypatch.delenv("SIGFORGE_OPERATOR", raising=False)
    monkeypatch.setattr("sigforge.application.first_live_bootstrap.getpass.getuser", lambda: "  ")
    bs = FirstLiveBootstrap(repo, audit_dir=audit_dir, clock=clock)
    rec = bs.request("SOL/USDT")
    with pytest.raises(ValueError):
        bs.authorize(rec["auth_id"], rec["nonce"])


# ---------------------------------------------------------------------------
# 4. Claim CAS conditions (safety / truth / symbol / expiry)
# ---------------------------------------------------------------------------


def test_claim_denied_when_safety_not_normal(repo, audit_dir, clock) -> None:
    from sigforge.layer5_execution.safety.kill import KillSwitch

    KillSwitch(repo).trigger(reason="drill", source="test", operator="tester", confirm="KILL_HALT")
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs)
    assert bs.claim("SOL/USDT") is None
    with pytest.raises(BootstrapDenied):
        bs.validate_for_confirm(auth_id, symbol="SOL/USDT")


def test_claim_denied_when_truth_not_verified(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    seed_safety_normal(repo)
    auth_id = authorize_one(bs)
    repo.set_state("execution_truth_state", json.dumps({
        "truth_verified": False, "opens_blocked": True, "reconciliation_pass": False,
    }))
    assert bs.claim("SOL/USDT") is None
    with pytest.raises(BootstrapDenied):
        bs.validate_for_confirm(auth_id, symbol="SOL/USDT")


def test_claim_symbol_mismatch_denied(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("XRP/USDT") is None
    assert bs.status()["status"] == "authorized"


def test_claim_when_missing_safety_or_truth_fails_closed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    # no safety_state / execution_truth_state persisted -> fail closed
    assert bs.claim("SOL/USDT") is None


# ---------------------------------------------------------------------------
# 5. Partial fill / zero fill semantics
# ---------------------------------------------------------------------------


def test_partial_fill_consumes_bootstrap(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    consumed = bs.consume(auth_id, fill_id="fill-partial-1", order_id="ord-1")
    assert consumed["status"] == "consumed"


def test_partial_fill_after_consume_blocks_second_bootstrap_order(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    bs.consume(auth_id, fill_id="fill-partial")
    # any second bootstrap attempt is denied (tombstone)
    assert bs.claim("SOL/USDT") is None
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")


def test_zero_fill_rejected_order_does_not_consume(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    # venue rejected / no fill: consume is never called -> still in_flight
    assert bs.status()["status"] == "in_flight"
    # explicit release (proven no fill) is the only way back
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    rel = bs.release(auth_id, proof, operator="tester", reason="order rejected, no fill")
    assert rel["status"] == "authorized"
    assert rel.get("consumed_at") is None


# ---------------------------------------------------------------------------
# 8. End-to-end pipeline: propose -> confirm -> fill -> consume -> live_alpha=1
# ---------------------------------------------------------------------------


def _live_pipeline(tmp_path: Path):
    ex = FakeExchange(balance=Decimal("300"), prices={"SOL/USDT": Decimal("74")})
    repo = Repository(tmp_path / "live.db")
    seed_execution_truth_ok(repo)
    seed_safety_normal(repo)
    ledger = EvaluationLedger(tmp_path / "eval.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
        live_trading=True,
        execution_backend="native",
        mode="live",
        risk_guard_v0=True,
        kill_switch_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        recovery_v0=False,
        execution_quote_v0=True,
        native_alpha_projection_v0=True,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        evaluation_ledger=ledger,
    )
    return pipe, repo, ledger


def test_full_lifecycle_through_pipeline(tmp_path, audit_dir, clock) -> None:
    pipe, repo, ledger = _live_pipeline(tmp_path)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("SOL/USDT", correlation_id="bootstrap-it") is not None

    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    stamped = FirstLiveBootstrap.stamp_intent(intent, auth_id)
    proposal = pipe.propose(stamped, trace_id="bootstrap-it")
    assert proposal.approval is not None

    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="bootstrap-it")
    assert order.success is True
    assert bs.status()["status"] == "consumed"
    assert bs.status()["fill_id"]

    progress = build_live_sample_progress(
        ledger, __import__("sigforge.core.config.settings", fromlist=["AlphaSettings"]).AlphaSettings()
    )
    assert progress.live_count == 1
    assert progress.total_count == 1
    assert progress.soak_days in (0, None) or progress.soak_days < 14


def test_confirm_denied_when_kill_after_authorization(tmp_path, audit_dir, clock) -> None:
    from sigforge.layer5_execution.safety.kill import KillSwitch

    pipe, repo, _ledger = _live_pipeline(tmp_path)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("SOL/USDT", correlation_id="kill-it") is not None
    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    proposal = pipe.propose(FirstLiveBootstrap.stamp_intent(intent, auth_id), trace_id="kill-it")
    assert proposal.approval is not None
    # kill switch triggered after authorization, before confirm
    KillSwitch(repo).trigger(reason="ops", source="test", operator="tester", confirm="KILL_HALT")
    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="kill-it")
    assert order.success is False
    assert "bootstrap" in order.message.lower() or "safety" in order.message.lower() or "kill" in order.message.lower()
    assert bs.status()["status"] in ("in_flight", "invalidated")


def test_confirm_denied_when_truth_recovery_mismatch(tmp_path, audit_dir, clock) -> None:
    pipe, repo, _ledger = _live_pipeline(tmp_path)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("SOL/USDT", correlation_id="truth-it") is not None
    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    proposal = pipe.propose(FirstLiveBootstrap.stamp_intent(intent, auth_id), trace_id="truth-it")
    assert proposal.approval is not None
    repo.set_state("execution_truth_state", json.dumps({
        "truth_verified": False, "opens_blocked": True, "reconciliation_pass": False,
    }))
    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="truth-it")
    assert order.success is False
    assert "bootstrap" in order.message.lower() or "truth" in order.message.lower()


# ---------------------------------------------------------------------------
# 9. Ordinary path completely unaffected (TradeService orchestration)
# ---------------------------------------------------------------------------


class _StubSettings:
    def __init__(self) -> None:
        self.execution = type(
            "Exec",
            (),
            {
                "auto_confirm_modes": [],
                "auto_close_reduce": True,
                "approval_expired_v0": True,
            },
        )()
        self.event = type("Ev", (), {"production_event_wiring_v1": False})()


def _fake_analyze_result(intent, *, ops_gate_block: bool):
    from sigforge.application.schema import AnalyzeResult

    state = {}
    if ops_gate_block:
        state["ops_gate_block"] = "ops_gate no_go: Phase 2 hard gate"
    return AnalyzeResult(
        trace_id="trace-1",
        symbol="SOL/USDT",
        snapshot=None,
        forecast=None,
        research=None,
        decision=None,
        intent=intent,
        regime="event_risk",
        state=state,
    )


class _StubPropose:
    def __init__(self, repo: Repository, tmp_path: Path) -> None:
        self.repo = repo
        self.data_dir = tmp_path
        self.calls: list = []
        self.result: object | None = None
        self.last_proposal = None

    def propose(self, intent, *, trace_id=None):
        self.calls.append((intent, trace_id))
        if self.result is None:
            from sigforge.layer5_execution.pipeline import ProposalResult

            self.result = ProposalResult(intent, None, False, [], message="risk denied")
        return self.result


def _stub_trade_service(repo: Repository, tmp_path: Path, monkeypatch, *, analyze_result):
    from sigforge.application.trade_service import TradeService

    app = type(
        "App",
        (),
        {
            "mode": "live",
            "settings": _StubSettings(),
            "metrics": type("M", (), {"inc": lambda *a, **k: None})(),
            "intent_handler": type("H", (), {"last_proposal": None})(),
            "pipeline": _StubPropose(repo, tmp_path),
            "decision_ledger": None,
            "bus": type("B", (), {"replay": lambda *a, **k: None})(),
        },
    )()
    service = TradeService(app)

    async def _wrapper(*a, **k):
        return analyze_result(*a, **k)

    monkeypatch.setattr(service._analyze, "analyze", _wrapper)
    return service, app


@pytest.mark.asyncio
async def test_trade_ops_gate_block_without_bootstrap_unchanged(repo, tmp_path, monkeypatch) -> None:
    seed_safety_normal(repo)
    intent = make_intent(symbol="SOL/USDT")
    service, app = _stub_trade_service(
        repo, tmp_path, monkeypatch,
        analyze_result=lambda *a, **k: _fake_analyze_result(intent, ops_gate_block=True),
    )
    result = await service.trade("SOL/USDT")
    assert result.message == "ops_gate no_go: Phase 2 hard gate"
    assert app.pipeline.calls == []


@pytest.mark.asyncio
async def test_trade_bootstrap_branch_claims_stamps_and_proposes(repo, tmp_path, audit_dir, monkeypatch, clock) -> None:
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    intent = make_intent(symbol="SOL/USDT")
    service, app = _stub_trade_service(
        repo, tmp_path, monkeypatch,
        analyze_result=lambda *a, **k: _fake_analyze_result(intent, ops_gate_block=True),
    )
    from sigforge.layer5_execution.pipeline import ProposalResult

    approval = type("A", (), {"approval_id": "appr-boot"})()
    app.pipeline.result = ProposalResult(intent, approval, True, [], message="已创建待确认信号")
    result = await service.trade("SOL/USDT")
    assert app.pipeline.calls, "bootstrap branch must propose"
    stamped, _trace = app.pipeline.calls[0]
    assert FirstLiveBootstrap.auth_id_from_intent(stamped) == auth_id
    assert result.proposal is not None
    assert bs.status()["status"] == "in_flight"


@pytest.mark.asyncio
async def test_trade_bootstrap_release_when_propose_fails(repo, tmp_path, audit_dir, monkeypatch, clock) -> None:
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    bs = make_bs(repo, audit_dir, clock)
    authorize_one(bs, symbol="SOL/USDT")
    intent = make_intent(symbol="SOL/USDT")
    service, app = _stub_trade_service(
        repo, tmp_path, monkeypatch,
        analyze_result=lambda *a, **k: _fake_analyze_result(intent, ops_gate_block=True),
    )
    result = await service.trade("SOL/USDT")
    assert app.pipeline.calls
    # I13: no auto-release on propose failure — stays in_flight (fail-closed)
    assert bs.status()["status"] == "in_flight"
    assert "bootstrap" in result.message.lower()


# ---------------------------------------------------------------------------
# 10. I11: bootstrap must not modify any risk/safety parameter
# ---------------------------------------------------------------------------


def _risk_snapshot(repo: Repository, limits: RiskLimits) -> dict:
    return {
        "limits": limits.model_dump(mode="json"),
        "safety_state": repo.get_state("safety_state", ""),
        "truth_state": repo.get_state("execution_truth_state", ""),
        "daily_pnl_pct": repo.get_state("daily_pnl_pct", "0"),
        "app_state_keys": sorted(
            row[0]
            for row in __import__("sqlite3").connect(
                f"file:{repo.db_path}?mode=ro", uri=True
            ).execute("SELECT key FROM app_state")
        ),
    }


def test_i11_risk_parameters_unchanged_across_lifecycle(repo, audit_dir, clock) -> None:
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    limits = make_limits()
    before = _risk_snapshot(repo, limits)
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    auth_id = rec["auth_id"]
    bs.claim("SOL/USDT", correlation_id="i11")
    bs.consume(auth_id, fill_id="fill-i11", order_id="ord-i11")
    after = _risk_snapshot(repo, limits)
    assert after["limits"] == before["limits"]
    assert after["safety_state"] == before["safety_state"]
    assert after["truth_state"] == before["truth_state"]
    assert after["daily_pnl_pct"] == before["daily_pnl_pct"]
    # only the bootstrap record itself may be added to app_state
    assert set(after["app_state_keys"]) - set(before["app_state_keys"]) <= {
        FirstLiveBootstrap.STATE_KEY
    }


def test_i11_claim_failure_does_not_alter_risk_state(repo, audit_dir, clock) -> None:
    seed_safety_normal(repo)
    limits = make_limits()
    before = _risk_snapshot(repo, limits)
    bs = make_bs(repo, audit_dir, clock)
    rec = bs.request("SOL/USDT")
    bs.authorize(rec["auth_id"], rec["nonce"], operator="tester")
    assert bs.claim("SOL/USDT") is None  # truth missing -> denied
    after = _risk_snapshot(repo, limits)
    assert after["limits"] == before["limits"]
    assert after["safety_state"] == before["safety_state"]
    assert after["truth_state"] == before["truth_state"]
    assert after["daily_pnl_pct"] == before["daily_pnl_pct"]
    assert set(after["app_state_keys"]) - set(before["app_state_keys"]) <= {
        FirstLiveBootstrap.STATE_KEY
    }


# ---------------------------------------------------------------------------
# 11. 50 samples / 14d gate semantics preserved after bootstrap
# ---------------------------------------------------------------------------


def test_post_bootstrap_phase2_stays_no_go(tmp_path, audit_dir, clock) -> None:
    from sigforge.core.config.settings import AlphaSettings

    ledger = EvaluationLedger(tmp_path / "eval.db")
    alpha = AlphaSettings(min_live_samples=50, soak_days_target=14)
    # one valid live_alpha sample (as produced by the first bootstrap fill)
    ledger.append(
        trace_id="t1",
        symbol="SOL/USDT",
        kind="live_alpha",
        regime="event_risk",
        payload={
            "fill_id": "fill-boot",
            "oms_fill": True,
            "fee_usdt": 0.0,
            "mode": "live",
            "venue": "binance",
        },
    )
    progress = build_live_sample_progress(ledger, alpha)
    assert progress.live_count == 1
    assert progress.min_samples == 50
    assert progress.soak_days in (0, None) or progress.soak_days < 14
    assert progress.gate_ready is False
    result = evaluate_ops_gate_phased(
        ledger, alpha, emergency_active=False, capital_configured=True, phase="all"
    )
    assert result.phase2.verdict == "no_go"
    assert result.verdict == "no_go"


# ---------------------------------------------------------------------------
# 12. Audit trail fields
# ---------------------------------------------------------------------------


def test_audit_trail_contains_lifecycle_fields(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    rec = bs.request("SOL/USDT")
    auth = bs.authorize(rec["auth_id"], rec["nonce"], operator="tester", reason="first live")
    claimed = bs.claim("SOL/USDT", correlation_id="audit-corr")
    bs.consume(claimed["auth_id"], fill_id="fill-a", order_id="ord-a")
    lines = list((audit_dir / f"audit-{clock().strftime('%Y-%m-%d')}.jsonl").read_text().splitlines())
    events = [json.loads(line) for line in lines]
    kinds = {e["event"] for e in events}
    assert {"bootstrap_request", "bootstrap_authorize", "bootstrap_claim", "bootstrap_consume"} <= kinds
    auth_event = next(e for e in events if e["event"] == "bootstrap_authorize")
    for field in ("auth_id", "symbol", "requested_at", "authorized_at", "authorized_by", "expires_at", "reason"):
        assert field in auth_event
    consume_event = next(e for e in events if e["event"] == "bootstrap_consume")
    assert consume_event["fill_id"] == "fill-a"
    assert consume_event["order_id"] == "ord-a"


# ---------------------------------------------------------------------------
# 13. Admin CLI lifecycle
# ---------------------------------------------------------------------------


def _cli_args(**kw):
    return type("Args", (), kw)()


def _challenge_from_out(out: str) -> str:
    for line in out.splitlines():
        if line.startswith("challenge: "):
            return line.split("challenge: ", 1)[1].strip()
    raise AssertionError(f"challenge not found in output: {out}")


def test_admin_bootstrap_cli_full_flow(tmp_path, capsys) -> None:
    from sigforge.cli.admin import (
        cmd_bootstrap_authorize,
        cmd_bootstrap_request,
        cmd_bootstrap_release,
        cmd_bootstrap_status,
    )

    data_dir = tmp_path / "cli_data"
    assert (
        cmd_bootstrap_request(
            _cli_args(
                data_dir=str(data_dir),
                symbol="SOL/USDT",
                ttl_min=60,
                reason="cli",
                json=False,
            )
        )
        == 0
    )
    challenge = _challenge_from_out(capsys.readouterr().out)
    auth_id, nonce = challenge.split(":")
    assert auth_id.startswith("bt-auth-")
    assert len(nonce) == 6

    assert (
        cmd_bootstrap_authorize(
            _cli_args(
                data_dir=str(data_dir),
                auth_id=auth_id,
                confirm=challenge,
                operator="tester",
                reason="cli",
                json=False,
            )
        )
        == 0
    )
    assert "authorized" in capsys.readouterr().out

    assert cmd_bootstrap_status(_cli_args(data_dir=str(data_dir), json=False)) == 0
    status_out = capsys.readouterr().out
    assert auth_id in status_out
    assert "authorized" in status_out

    # I13: release requires a mechanical ReleaseProof file; write one.
    proof_file = tmp_path / "proof.json"
    proof_file.write_text(
        json.dumps(
            {
                "verdict": "VERIFIED_NO_FILL_NO_ORDER",
                "auth_id": auth_id,
                "symbol": "SOL/USDT",
                "correlation_id": None,
                "generated_at": "2026-08-06T05:00:00+00:00",
                "expires_at": "2026-08-06T05:05:00+00:00",
                "evidence": {
                    "truth_verified": True,
                    "reconciliation_pass": True,
                    "opens_blocked": False,
                    "local_order_absent": True,
                    "local_fill_absent": True,
                    "venue_order_absent": True,
                    "venue_position_verified": True,
                },
                "error": None,
            }
        ),
        encoding="utf-8",
    )
    # release requires in_flight; authorized -> release must fail (no-op safety)
    assert (
        cmd_bootstrap_release(
            _cli_args(
                data_dir=str(data_dir),
                auth_id=auth_id,
                proof=str(proof_file),
                reason="should fail from authorized",
                operator="tester",
                json=False,
            )
        )
        == 1
    )


def test_admin_bootstrap_cli_wrong_nonce_fails(tmp_path, capsys) -> None:
    from sigforge.cli.admin import cmd_bootstrap_authorize, cmd_bootstrap_request

    data_dir = tmp_path / "cli_data2"
    assert (
        cmd_bootstrap_request(
            _cli_args(
                data_dir=str(data_dir),
                symbol="SOL/USDT",
                ttl_min=60,
                reason="",
                json=False,
            )
        )
        == 0
    )
    challenge = _challenge_from_out(capsys.readouterr().out)
    auth_id = challenge.split(":")[0]
    assert (
        cmd_bootstrap_authorize(
            _cli_args(
                data_dir=str(data_dir),
                auth_id=auth_id,
                confirm=f"{auth_id}:zzzzzz",
                operator="tester",
                reason="",
                json=False,
            )
        )
        == 1
    )
    assert "FAIL" in capsys.readouterr().out


def test_admin_reservation_cli_status_and_clear(tmp_path, capsys) -> None:
    from sigforge.application.execution_reservation import ExecutionReservation
    from sigforge.cli.admin import cmd_reservation_clear, cmd_reservation_status
    from sigforge.persistence.repository import Repository

    data_dir = tmp_path / "cli_res"
    repo = Repository(data_dir / "sigforge.db")
    ExecutionReservation(repo, audit_dir=data_dir / "audit").acquire("appr-cli")
    assert (
        cmd_reservation_status(
            _cli_args(data_dir=str(data_dir), approval_id=None, json=False)
        )
        == 0
    )
    assert "appr-cli" in capsys.readouterr().out
    assert (
        cmd_reservation_clear(
            _cli_args(
                data_dir=str(data_dir),
                approval_id="appr-cli",
                reason="manual",
                operator="op",
                json=False,
            )
        )
        == 0
    )
    assert "cleared" in capsys.readouterr().out
    assert (
        cmd_reservation_status(
            _cli_args(data_dir=str(data_dir), approval_id=None, json=False)
        )
        == 0
    )
    assert "none" in capsys.readouterr().out


def test_late_fill_after_release_invalidates_and_audits(
    tmp_path, audit_dir, clock
) -> None:
    pipe, repo, _ledger = _live_pipeline(tmp_path)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("SOL/USDT", correlation_id="late") is not None
    proof = valid_proof(auth_id, "SOL/USDT", clock, correlation_id="late")
    rel = bs.release(auth_id, proof, operator="tester", reason="recovered")
    assert rel["status"] == "authorized"

    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    stamped = FirstLiveBootstrap.stamp_intent(intent, auth_id)
    result = type(
        "R",
        (),
        {
            "success": True,
            "message": "ok",
            "fill_price": Decimal("74"),
            "amount": Decimal("0.1"),
            "order_id": "ord-late",
            "client_order_id": "c-late",
            "internal_order_id": "i-late",
            "trade_id": None,
            "stop_loss_order_id": None,
            "take_profit_order_id": None,
            "stop_loss_price": None,
            "take_profit_price": None,
            "position_id": None,
            "leverage": 1,
            "liquidation_price": None,
        },
    )()
    pipe._record_fill(stamped, result, None, trace_id="late")
    assert bs.status()["status"] == "invalidated"
    # late fill must never re-authorize a second bootstrap
    assert bs.claim("SOL/USDT", correlation_id="again") is None
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")
    # audit contains the invalidation
    events = [
        json.loads(line)
        for p in audit_dir.glob("audit-*.jsonl")
        for line in p.read_text().splitlines()
    ]
    invalidations = [e for e in events if e["event"] == "bootstrap_invalidate"]
    assert invalidations
    assert "late fill after release" in (invalidations[-1].get("reason") or "")


# ---------------------------------------------------------------------------
# 14. Concurrency and crash recovery matrix
# ---------------------------------------------------------------------------


def test_two_concurrent_claims_exactly_one_succeeds(repo, audit_dir, clock) -> None:
    bs0 = make_bs(repo, audit_dir, clock)
    authorize_one(bs0)
    results: list[str | None] = []
    lock = threading.Lock()

    def worker() -> None:
        bs = FirstLiveBootstrap(repo, audit_dir=audit_dir, operator="w", clock=clock)
        r = bs.claim("SOL/USDT", correlation_id=f"c-{threading.get_ident()}")
        with lock:
            results.append(r["auth_id"] if r else None)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [x for x in results if x is not None]
    assert len(winners) == 1
    assert bs0.status()["status"] == "in_flight"


def test_claim_after_in_flight_denied(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    claim_one(bs)
    assert bs.claim("SOL/USDT", correlation_id="second") is None


def test_confirm_replay_denied_max_one_execution(repo, audit_dir, clock) -> None:
    # Single-flight claim guarantees at most ONE bootstrap approval exists, so a
    # second concurrent confirm cannot target a second bootstrap approval. For the
    # same approval, ApprovalManager's pending->confirmed transition is terminal:
    # replay is denied (existing HITL lifecycle, unchanged by bootstrap).
    from sigforge.layer5_execution.approval import ApprovalManager
    from sigforge.layer5_execution.store import ExecutionStore

    bs = make_bs(repo, audit_dir, clock)
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    manager = ApprovalManager(
        ExecutionStore(repo, approval_timeout_sec=90),
        mode="live",
        approval_expired_v0=True,
        auto_confirm_modes=[],
    )
    intent = make_intent(intent_type=IntentType.OPEN_LONG)
    approval = manager.create_pending(intent)
    assert approval is not None
    manager.confirm(approval.approval_id)
    with pytest.raises(ValueError):
        manager.confirm(approval.approval_id)


def test_crash_A_claim_then_restart_stays_in_flight_and_requires_manual_release(
    repo, audit_dir, clock
) -> None:
    bs = make_bs(repo, audit_dir, clock)
    claim_one(bs)
    # simulate restart: brand-new module instance, same db
    bs2 = make_bs(repo, audit_dir, clock)
    assert bs2.status()["status"] == "in_flight"
    assert bs2.allows_open("SOL/USDT") is False
    assert bs2.claim("SOL/USDT") is None  # no second bootstrap order
    # manual release after proven no order/fill
    proof = valid_proof(bs2.status()["auth_id"], "SOL/USDT", clock)
    rel = bs2.release(
        bs2.status()["auth_id"],
        proof,
        operator="tester",
        reason="recovery: no order, no fill",
    )
    assert rel["status"] == "authorized"


def test_crash_B_restart_reconciles_fill_then_consumed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    # crash before consume; on restart recovery re-records the fill -> consume
    bs2 = make_bs(repo, audit_dir, clock)
    assert bs2.status()["status"] == "in_flight"
    consumed = bs2.consume(auth_id, fill_id="fill-recovered", order_id="ord-9")
    assert consumed["status"] == "consumed"
    assert consumed["fill_id"] == "fill-recovered"


def test_crash_C_restart_release_only_with_explicit_operator(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    claim_one(bs)
    bs2 = make_bs(repo, audit_dir, clock)
    # never auto-released on restart
    assert bs2.status()["status"] == "in_flight"
    proof = valid_proof(bs2.status()["auth_id"], "SOL/USDT", clock)
    rel = bs2.release(
        bs2.status()["auth_id"],
        proof,
        operator="tester",
        reason="recovery: no fill, no open order",
    )
    assert rel["status"] == "authorized"


def test_crash_D_unknown_venue_state_fail_closed(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    claim_one(bs)
    bs2 = make_bs(repo, audit_dir, clock)
    assert bs2.status()["status"] == "in_flight"
    assert bs2.claim("SOL/USDT") is None
    assert bs2.allows_open("SOL/USDT") is False
    # fail-closed: stays in_flight, no second bootstrap order, waiting for
    # reconciliation + explicit human release
    assert bs2.status()["status"] == "in_flight"


def test_restart_never_auto_reauthorizes(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    authorize_one(bs)
    clock.advance(FirstLiveBootstrap.DEFAULT_TTL_MIN * 60 + 1)
    bs2 = make_bs(repo, audit_dir, clock)
    assert bs2.status()["status"] == "expired"
    assert bs2.allows_open("SOL/USDT") is False


# ---------------------------------------------------------------------------
# 14b. Crash/restart matrix — explicit scenarios S2/S4/S7/S8
# (S1/S3/S5/S6/S9/S10/S11/S12 are covered by the tests above.)
# ---------------------------------------------------------------------------


def test_crash_S2_approval_created_then_restart_confirm_allowed(tmp_path) -> None:
    pipe, _ex, repo = _live_pipeline(tmp_path)
    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    proposal = pipe.propose(intent, trace_id="s2")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id
    # simulate restart: brand-new pipeline over the same durable DB
    pipe2, _ex2, _repo2 = _live_pipeline(tmp_path)
    result = pipe2.confirm_and_execute(approval_id, trace_id="s2-restart")
    assert result.success is True


def test_crash_S4_venue_submitted_local_order_blocks_release(
    repo, audit_dir, clock
) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    # a local order exists -> proof can never be VERIFIED_NO_FILL_NO_ORDER
    proof = valid_proof(
        auth_id, "SOL/USDT", clock, evidence_overrides={"venue_order_absent": False}
    )
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester", reason="order exists")
    assert bs.status()["status"] == "in_flight"


def test_crash_S7_venue_unknown_blocks_release(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    proof = valid_proof(
        auth_id, "SOL/USDT", clock, evidence_overrides={"venue_position_verified": False}
    )
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester", reason="venue unknown")
    assert bs.status()["status"] == "in_flight"


def test_crash_S8_network_partition_blocks_release(repo, audit_dir, clock) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    proof = valid_proof(auth_id, "SOL/USDT", clock, verdict="UNKNOWN")
    with pytest.raises(BootstrapDenied):
        bs.release(auth_id, proof, operator="tester", reason="network partition")
    assert bs.status()["status"] == "in_flight"


# ---------------------------------------------------------------------------
# 15. Final security review: concurrent propose / confirm / release evidence
# ---------------------------------------------------------------------------


def test_concurrent_claim_and_propose_single_flight_real_threads(
    repo, audit_dir, clock
) -> None:
    """4 concurrent claim+propose attempts on the same auth_id/symbol:
    exactly one claim (SQLite CAS) succeeds, hence exactly one propose call.
    Propose is only reachable after a successful claim (trade_service wiring).
    """
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    bs = make_bs(repo, audit_dir, clock)
    authorize_one(bs)
    propose_calls: list[str] = []
    lock = threading.Lock()
    start = threading.Barrier(4)

    def worker() -> None:
        b = FirstLiveBootstrap(repo, audit_dir=audit_dir, operator="w", clock=clock)
        start.wait()
        claimed = b.claim("SOL/USDT", correlation_id=f"w-{threading.get_ident()}")
        if claimed is not None:
            with lock:
                propose_calls.append(claimed["auth_id"])

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(propose_calls) == 1
    assert bs.status()["status"] == "in_flight"
    assert bs.claim("SOL/USDT", correlation_id="after") is None


def test_confirm_toctou_double_confirm_possible(repo, audit_dir, clock, monkeypatch) -> None:
    """Demonstrates the PRE-EXISTING approval-gate TOCTOU: two concurrent confirms
    of the SAME approval_id can both pass the pending->confirmed gate when the
    read window overlaps (ExecutionStore is an in-memory dict; status transition
    is not atomic). Bootstrap does not introduce this, and does not close it:
    venue double-fill is guarded only by the pre-existing adapter idempotency
    (stable clientOrderId + query-before-submit, adapter_idempotency_v0=true in
    the small_live profile) plus Binance duplicate clientOrderId rejection.
    """
    from sigforge.layer5_execution.approval import ApprovalManager
    from sigforge.layer5_execution.store import ExecutionStore

    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    store = ExecutionStore(repo, approval_timeout_sec=90)
    manager = ApprovalManager(
        store, mode="live", approval_expired_v0=True, auto_confirm_modes=[]
    )
    intent = make_intent(intent_type=IntentType.OPEN_LONG)
    approval = manager.create_pending(intent)
    assert approval is not None

    original_get = store.get_pending
    overlap = threading.Barrier(2)

    def racing_get(approval_id):
        # Stale snapshot: each concurrent caller (e.g. two `trade-confirm`
        # processes) reads its own pending copy before either writes.
        record = original_get(approval_id)
        try:
            overlap.wait(timeout=5)
        except threading.BrokenBarrierError:
            pass
        return record.model_copy(deep=True)

    monkeypatch.setattr(store, "get_pending", racing_get)
    results: list[str] = []
    lock = threading.Lock()
    start = threading.Barrier(2)

    def worker() -> None:
        start.wait()
        try:
            manager.confirm(approval.approval_id)
            outcome = "confirmed"
        except ValueError:
            outcome = "denied"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # Both confirm calls pass the gate -> the TOCTOU is real at the approval layer.
    assert results.count("confirmed") == 2


def test_release_denied_without_mechanical_proof(repo, audit_dir, clock) -> None:
    """I13: reason-only release is forbidden; invalid proofs keep in_flight."""
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    for bad in (
        None,
        {},
        valid_proof(auth_id, "SOL/USDT", clock, correlation_id="wrong"),
    ):
        with pytest.raises(BootstrapDenied):
            bs.release(auth_id, bad, operator="tester", reason="reason only")
        assert bs.status()["status"] == "in_flight"


# ---------------------------------------------------------------------------
# 16. Late-fill remediation (R1-R10): unified bootstrap lifecycle reconciliation
# ---------------------------------------------------------------------------


class StubOMS:
    def __init__(self, repo: Repository) -> None:
        self.repository = repo
        self.record_fill_calls: list[dict] = []

    def record_fill(self, **kwargs):
        self.record_fill_calls.append(kwargs)
        return True


class StubExchange:
    def __init__(self, fills: list | None = None, fail: bool = False) -> None:
        self.fills = fills or []
        self.fail = fail

    def fill_stream(self, symbol: str, **kwargs):
        if self.fail:
            raise RuntimeError("venue API unavailable")
        return iter(self.fills)

    def query_order(self, symbol: str, *, order_id=None, client_order_id=None):
        return None


def _insert_recoverable_order(
    repo: Repository, *, order_id: str, client_order_id: str
) -> None:
    import sqlite3

    with sqlite3.connect(str(repo.db_path)) as conn:
        conn.execute(
            "INSERT INTO oms_orders "
            "(order_id, symbol, status, client_order_id, updated_at, exchange_order_id) "
            "VALUES (?, 'SOL/USDT', 'submitted', ?, 'now', 'ex-1')",
            (order_id, client_order_id),
        )


def _record_linkage(bs: FirstLiveBootstrap, auth_id: str) -> None:
    bs.record_order(
        auth_id,
        order_id="ord-ex",
        client_order_id="intent-x_entry",
        internal_order_id="oms-intent-x-entry",
    )


def _make_fill_recovery(repo: Repository, audit_dir: Path, clock: Clock, exchange=None):
    from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery

    oms = StubOMS(repo)
    ex = exchange or StubExchange()
    reconciler_calls: list[dict] = []

    def reconciler(context: dict) -> None:
        reconciler_calls.append(context)
        from sigforge.application.first_live_bootstrap import reconcile_after_fill

        reconcile_after_fill(
            repo,
            audit_dir,
            symbol=context["symbol"],
            fill_id=context["fill_id"],
            internal_order_id=context["order_id"],
            client_order_id=context["client_order_id"],
            exchange_order_id=context["exchange_order_id"],
            clock=clock,
        )

    fr = FillRecovery(oms, ex, recovery_v0=True, after_fill_reconciler=reconciler)
    return fr, oms, reconciler_calls


def test_R1_recovery_fill_consumes_in_flight_bootstrap(repo, audit_dir, clock) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:oms-intent-x-entry:t1",
        internal_order_id="oms-intent-x-entry",
        client_order_id="intent-x_entry",
        clock=clock,
    )
    assert bs.status()["status"] == "consumed"


def test_R2_recovery_partial_fill_consumes_bootstrap(
    repo, audit_dir, clock, tmp_path
) -> None:
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    _insert_recoverable_order(
        repo, order_id="oms-intent-x-entry", client_order_id="intent-x_entry"
    )
    fr, oms, calls = _make_fill_recovery(
        repo,
        audit_dir,
        clock,
        exchange=StubExchange(
            fills=[
                {
                    "id": "f-partial",
                    "trade_id": "t1",
                    "amount": "0.01",
                    "price": "74",
                    "side": "buy",
                }
            ]
        ),
    )
    wrote = fr.recover_open_orders(intent_type="open_long")
    assert wrote == 1
    assert len(oms.record_fill_calls) == 1
    assert calls, "reconciler must fire on recovery fill"
    assert bs.status()["status"] == "consumed"


def test_R3_recovery_late_fill_after_release_invalidates_permanently(
    repo, audit_dir, clock
) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    assert (
        bs.release(auth_id, proof, operator="tester", reason="recovered")["status"]
        == "authorized"
    )
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:oms-intent-x-entry:t9",
        internal_order_id="oms-intent-x-entry",
        client_order_id="intent-x_entry",
        clock=clock,
    )
    rec = bs.status()
    assert rec["status"] == "invalidated"
    assert rec.get("permanent") is True
    assert bs.claim("SOL/USDT", correlation_id="again") is None
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")


def test_R4_recovery_unknown_does_not_change_bootstrap_state(
    repo, audit_dir, clock
) -> None:
    bs = make_bs(repo, audit_dir, clock)
    claim_one(bs)
    _insert_recoverable_order(
        repo, order_id="oms-intent-x-entry", client_order_id="intent-x_entry"
    )
    # venue UNKNOWN: fill_stream yields nothing -> no fill persisted -> no reconcile
    fr, oms, calls = _make_fill_recovery(
        repo, audit_dir, clock, exchange=StubExchange(fills=[])
    )
    assert fr.recover_open_orders(intent_type="open_long") == 0
    assert oms.record_fill_calls == []
    assert calls == []
    assert bs.status()["status"] == "in_flight"
    # venue API unavailable: exception propagates, state unchanged
    fr2, _oms2, _calls2 = _make_fill_recovery(
        repo, audit_dir, clock, exchange=StubExchange(fail=True)
    )
    with pytest.raises(RuntimeError):
        fr2.recover_open_orders(intent_type="open_long")
    assert bs.status()["status"] == "in_flight"


def test_R5_recovery_fill_does_not_execute_again(repo, audit_dir, clock) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:oms-intent-x-entry:t1",
        internal_order_id="oms-intent-x-entry",
        clock=clock,
    )
    assert bs.status()["status"] == "consumed"
    assert bs.claim("SOL/USDT", correlation_id="second") is None
    with pytest.raises(BootstrapConflict):
        bs.request("SOL/USDT")


def test_R6_pipeline_fill_regression(tmp_path, audit_dir, clock) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    pipe, repo, _ledger = _live_pipeline(tmp_path)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = authorize_one(bs, symbol="SOL/USDT")
    assert bs.claim("SOL/USDT", correlation_id="reg") is not None
    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    stamped = FirstLiveBootstrap.stamp_intent(intent, auth_id)
    proposal = pipe.propose(stamped, trace_id="reg")
    assert proposal.approval is not None
    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="reg")
    assert order.success is True
    assert bs.status()["status"] == "consumed"
    # double reconciliation is idempotent (no state rollback, no double audit)
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="replay",
        internal_order_id="oms-intent-x-entry",
        client_order_id="intent-x_entry",
        auth_id=auth_id,
        clock=clock,
    )
    assert bs.status()["status"] == "consumed"


def test_R7_recovery_unresolvable_auth_mapping_fail_closed(
    repo, audit_dir, clock, tmp_path
) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:other:t1",
        internal_order_id="oms-other-entry",
        client_order_id="other_entry",
        clock=clock,
    )
    assert bs.status()["status"] == "in_flight"
    events = [
        json.loads(line)
        for p in audit_dir.glob("audit-*.jsonl")
        for line in p.read_text().splitlines()
    ]
    assert any(e["event"] == "bootstrap_reconcile_unresolved" for e in events)
    # no linkage recorded at all -> unresolved as well
    repo2 = Repository(tmp_path / "b2.db")
    audit2 = tmp_path / "audit2"
    bs2 = make_bs(repo2, audit2, clock)
    claim_one(bs2)
    reconcile_after_fill(
        repo2,
        audit2,
        symbol="SOL/USDT",
        fill_id="recovery:x:t1",
        internal_order_id="oms-x",
        clock=clock,
    )
    assert bs2.status()["status"] == "in_flight"
    assert auth_id


def test_R8_concurrent_pipeline_recovery_reconciliation_exactly_once(
    repo, audit_dir, clock
) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    barrier = threading.Barrier(2)
    errors: list[str] = []
    lock = threading.Lock()

    def worker_auth() -> None:
        barrier.wait()
        try:
            reconcile_after_fill(
                repo,
                audit_dir,
                symbol="SOL/USDT",
                fill_id="recovery:a:t1",
                auth_id=auth_id,
                clock=clock,
            )
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"auth:{exc}")

    def worker_linkage() -> None:
        barrier.wait()
        try:
            reconcile_after_fill(
                repo,
                audit_dir,
                symbol="SOL/USDT",
                fill_id="recovery:l:t1",
                internal_order_id="oms-intent-x-entry",
                clock=clock,
            )
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"link:{exc}")

    threads = [threading.Thread(target=worker_auth), threading.Thread(target=worker_linkage)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert bs.status()["status"] == "consumed"


def test_R9_release_vs_recovery_fill_races(
    repo, audit_dir, clock, tmp_path
) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    # Race A: release first -> authorized -> late-fill reconcile -> invalidated(permanent)
    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    _record_linkage(bs, auth_id)
    proof = valid_proof(auth_id, "SOL/USDT", clock)
    assert (
        bs.release(auth_id, proof, operator="tester", reason="race-a")["status"]
        == "authorized"
    )
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:race-a:t1",
        internal_order_id="oms-intent-x-entry",
        clock=clock,
    )
    rec = bs.status()
    assert rec["status"] == "invalidated"
    assert rec.get("permanent") is True

    # Race B: fill first -> consumed -> release denied
    repo2 = Repository(tmp_path / "b9.db")
    audit2 = tmp_path / "audit9"
    bs2 = make_bs(repo2, audit2, clock)
    auth_id2 = claim_one(bs2)
    _record_linkage(bs2, auth_id2)
    reconcile_after_fill(
        repo2,
        audit2,
        symbol="SOL/USDT",
        fill_id="recovery:race-b:t1",
        internal_order_id="oms-intent-x-entry",
        auth_id=auth_id2,
        clock=clock,
    )
    assert bs2.status()["status"] == "consumed"
    proof2 = valid_proof(auth_id2, "SOL/USDT", clock)
    with pytest.raises(BootstrapConflict):
        bs2.release(auth_id2, proof2, operator="tester", reason="race-b")


def test_R10_reconcile_integrity_error_observable_fail_closed(
    repo, audit_dir, clock
) -> None:
    from sigforge.application.first_live_bootstrap import reconcile_after_fill

    bs = make_bs(repo, audit_dir, clock)
    auth_id = claim_one(bs)
    repo.set_state(FirstLiveBootstrap.STATE_KEY, "{not-json")
    reconcile_after_fill(
        repo,
        audit_dir,
        symbol="SOL/USDT",
        fill_id="recovery:corrupt:t1",
        internal_order_id="oms-intent-x-entry",
        auth_id=auth_id,
        clock=clock,
    )
    events = [
        json.loads(line)
        for p in audit_dir.glob("audit-*.jsonl")
        for line in p.read_text().splitlines()
    ]
    assert any(e["event"] == "bootstrap_reconcile_error" for e in events)


def test_second_confirm_never_reaches_oms(tmp_path, monkeypatch) -> None:
    """I12 pipeline-level proof: concurrent confirm of the same approval_id
    yields exactly one execution side effect at OMS."""
    pipe, repo, _ledger = _live_pipeline(tmp_path)
    ex = pipe.exchange
    intent = make_intent(symbol="SOL/USDT", size_pct="0.05")
    proposal = pipe.propose(intent, trace_id="it")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    oms_calls: list[str] = []
    original = ex.create_entry_order

    def spy(*args, **kwargs):
        oms_calls.append("create_entry_order")
        return original(*args, **kwargs)

    monkeypatch.setattr(ex, "create_entry_order", spy)
    results: list[bool] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2)

    def worker() -> None:
        barrier.wait()
        try:
            result = pipe.confirm_and_execute(approval_id, trace_id="it")
            with lock:
                results.append(bool(result.success))
        except Exception:  # noqa: BLE001 — loser may hit terminal approval state
            with lock:
                results.append(False)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(True) == 1
    assert len(oms_calls) == 1
    from sigforge.application.execution_reservation import ExecutionReservation

    reservation = ExecutionReservation(repo, audit_dir=tmp_path / "audit").get(
        approval_id
    )
    assert reservation is not None
    assert reservation["status"] in ("reserved", "executed")
