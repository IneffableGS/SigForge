"""Production E2E simulation chain (engineering evidence only).

Drives the real production seam (``ExecutionPipeline`` + ``FakeExchange``) with
an explicit simulation data boundary: the pipeline's ``data_dir`` is the run
directory, so pending approvals, OMS rows, fills and ledger rows belong to the
simulation run and never to production state.

Not trading authority: the verdict vocabulary is SIMULATION_PASS /
SIMULATION_FAIL only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.advisory_paper import build_advisory_paper_pipeline
from sigforge.application.production_simulation.evidence import (
    DEFAULT_ROOT,
    REQUIRED_STAGES,
    SimulationRun,
    SimulationRunStore,
    fingerprint,
    snapshot_production_state,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer5_execution.risk.limits import RiskLimits

ROOT = Path(__file__).resolve().parents[4]
PRODUCTION_DATA_DIR = ROOT / "data"

SCENARIOS = ("valid", "policy_deny", "risk_deny", "reconciliation_fail")

DEFAULT_INPUT: dict[str, Any] = {
    "symbol": "BTCUSDT",
    "side": "long",
    "notional_usdt": "150",
    "leverage": 1,
    "risk_budget_pct": "0.01",
    "stop_distance_pct": "0.02",
    "take_profit_pct": "0.05",
    "authority_scope": "simulation",
    "candidate_scope": "simulation",
}


def _limits_for(scenario: str) -> RiskLimits:
    """Simulation-scoped risk limits (fixtures). Defaults mirror advisory."""
    base = dict(
        max_position_pct=Decimal("0.10"),
        max_risk_per_trade_pct=Decimal("0.02"),
        max_daily_loss_pct=Decimal("0.03"),
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=Decimal("0.005"),
        max_leverage=1,
        liquidation_buffer_pct=Decimal("0.2"),
    )
    if scenario == "policy_deny":
        # The approval expires immediately -> confirm() refuses -> policy denies.
        base["approval_timeout_sec"] = 0
    if scenario == "risk_deny":
        # A real risk-spine violation for this fixture (intent leverage = 2).
        base["max_leverage"] = 1
    return RiskLimits(**base)


def _build_intent(spec: dict[str, Any]) -> TradeIntent:
    intent_type = (
        IntentType.OPEN_LONG if spec.get("side", "long") == "long" else IntentType.OPEN_SHORT
    )
    return TradeIntent(
        intent_id="sim-intent-0001",
        symbol=spec["symbol"],
        intent_type=intent_type,
        intent_source=IntentSource.HUMAN,
        confidence=0.6,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            notional_usdt=Decimal(spec["notional_usdt"]),
            risk_budget_pct=Decimal(spec["risk_budget_pct"]),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal(spec["stop_distance_pct"]),
            take_profit_pct=Decimal(spec["take_profit_pct"]),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="production E2E simulation intent",
        leverage=int(spec.get("leverage", 1)) if spec.get("scenario_intent_leverage") else 1,
        strategy_source={"authority_scope": "simulation", "scope": "simulation"},
    )


class SimulationChain:
    """Runs one simulation run and writes its evidence stage by stage."""

    def __init__(
        self,
        *,
        store_root: Path | str = DEFAULT_ROOT,
        production_data_dir: Path | str = PRODUCTION_DATA_DIR,
        config_dir: str | Path = "config/pilot",
    ) -> None:
        self.store = SimulationRunStore(store_root)
        self.production_data_dir = Path(production_data_dir)
        self.config_dir = config_dir
        self.production_before = snapshot_production_state(self.production_data_dir)

    # -- helpers ------------------------------------------------------------
    def _record(
        self,
        run: SimulationRun,
        *,
        stage: str,
        status: str,
        reason: str,
        previous: str,
        payload: dict,
        volatile: dict | None = None,
    ) -> str:
        out = fingerprint(payload)
        run.append_stage(
            stage=stage,
            status=status,
            reason=reason,
            input_fingerprint=previous,
            output_fingerprint=out,
            payload=payload,
            volatile=volatile,
        )
        return out

    def _skip_remaining(self, run: SimulationRun, *, after: str, previous: str) -> str:
        seen = {row["stage"] for row in run.stages()}
        started = False
        for stage in REQUIRED_STAGES:
            if stage == after:
                started = True
                continue
            if not started or stage in seen:
                continue
            previous = self._record(
                run,
                stage=stage,
                status="SKIPPED",
                reason=f"not reached ({after} halted the chain)",
                previous=previous,
                payload={"stage": stage, "skipped": True},
            )
        return previous

    # -- the chain ----------------------------------------------------------
    def run(
        self,
        *,
        scenario: str = "valid",
        spec: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> tuple[SimulationRun, dict]:
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario: {scenario}")
        spec = {**DEFAULT_INPUT, **(spec or {})}
        run = self.store.create(run_id=run_id, input_payload={**spec, "scenario": scenario})
        previous = fingerprint({**spec, "scenario": scenario})

        previous = self._record(
            run,
            stage="INPUT",
            status="PASS",
            reason="simulation input accepted (scope=simulation)",
            previous=previous,
            payload={
                "stage": "INPUT",
                "scope": "simulation",
                "authority_scope": "simulation",
                "spec": spec,
            },
        )

        pipeline, exchange = build_advisory_paper_pipeline(
            config_dir=self.config_dir,
            data_dir=run.path,
            risk_limits=_limits_for(scenario),
        )
        intent = _build_intent(spec)
        if scenario == "risk_deny":
            intent = intent.model_copy(update={"leverage": 2})
        previous = self._record(
            run,
            stage="TRADE_INTENT",
            status="PASS",
            reason="intent built from simulation fixture",
            previous=previous,
            payload={
                "stage": "TRADE_INTENT",
                "intent_id": intent.intent_id,
                "symbol": intent.symbol,
                "intent_type": intent.intent_type.value,
                "leverage": intent.leverage,
                "authority_scope": "simulation",
            },
        )

        proposal = pipeline.propose(intent, trace_id=f"sim-{run.run_id}")
        risk_ok = bool(proposal.risk_passed)
        previous = self._record(
            run,
            stage="POLICY",
            status="PASS" if risk_ok else "SKIPPED",
            reason=(
                "policy reached risk spine (approval policy: HITL)"
                if risk_ok
                else "policy not evaluated (risk refused earlier)"
            ),
            previous=previous,
            payload={
                "stage": "POLICY",
                "approval_required": proposal.approval is not None,
                "message": proposal.message,
                "scope": "simulation",
            },
        )
        if not risk_ok:
            previous = self._record(
                run,
                stage="RISK",
                status="DENY",
                reason=f"risk refused: {proposal.risk_reasons or proposal.message}",
                previous=previous,
                payload={
                    "stage": "RISK",
                    "risk_passed": False,
                    "risk_reasons": list(proposal.risk_reasons),
                    "scope": "simulation",
                },
            )
            previous = self._skip_remaining(run, after="RISK", previous=previous)
            run.write_verdict("SIMULATION_FAIL")
            return run, self.summary(run, verdict="SIMULATION_FAIL", scenario=scenario)

        previous = self._record(
            run,
            stage="RISK",
            status="PASS",
            reason="risk spine passed (pre-size/post-size)",
            previous=previous,
            payload={"stage": "RISK", "risk_passed": True, "scope": "simulation"},
        )
        approval = proposal.approval
        previous = self._record(
            run,
            stage="ORDER_COMMAND",
            status="PASS" if approval is not None else "FAIL",
            reason=(
                "simulation-scoped pending approval created (not production state)"
                if approval is not None
                else "no approval created"
            ),
            previous=previous,
            payload={
                "stage": "ORDER_COMMAND",
                "approval_created": approval is not None,
                "scope": "simulation",
            },
            volatile={
                "approval_id": getattr(approval, "approval_id", None),
                "held_in": str(run.path),
            },
        )

        # Real semantics: an expired approval makes ApprovalManager.confirm()
        # raise (fail-closed). Both that and a false OrderResult are DENY.
        order = None
        policy_refusal: str | None = None
        if approval is not None:
            try:
                order = pipeline.confirm_and_execute(
                    approval.approval_id, trace_id=f"sim-{run.run_id}"
                )
            except ValueError as exc:  # expired / already processed approval
                policy_refusal = f"approval refused by policy ({exc})"
        else:
            policy_refusal = "no simulation approval to confirm"
        if order is None or not order.success:
            reason = policy_refusal or order.message
            previous = self._record(
                run,
                stage="OMS",
                status="DENY",
                reason=f"policy/OMS refused execution: {reason}",
                previous=previous,
                payload={
                    "stage": "OMS",
                    "success": False,
                    "policy_message": reason,
                    "scope": "simulation",
                },
            )
            previous = self._skip_remaining(run, after="OMS", previous=previous)
            run.write_verdict("SIMULATION_FAIL")
            return run, self.summary(run, verdict="SIMULATION_FAIL", scenario=scenario)

        previous = self._record(
            run,
            stage="OMS",
            status="PASS",
            reason="OMS accepted the order (simulation scope)",
            previous=previous,
            payload={
                "stage": "OMS",
                "order_ack": order.order_id is not None,
                "scope": "simulation",
            },
            volatile={
                "order_id": order.order_id,
                "internal_order_id": order.internal_order_id,
            },
        )
        previous = self._record(
            run,
            stage="EXECUTION",
            status="PASS",
            reason="FakeExchange fill (no real venue call)",
            previous=previous,
            payload={
                "stage": "EXECUTION",
                "fill_price": str(order.fill_price),
                "amount": str(order.amount),
                "fee_usdt": str(order.fee_usdt),
                "venue": type(exchange).__name__,
                "scope": "simulation",
            },
        )

        repo = pipeline.repo
        position = repo.recompute_position(intent.symbol)
        size = getattr(position, "size", None)
        previous = self._record(
            run,
            stage="LEDGER",
            status="PASS",
            reason="fills + position projected inside the simulation repository",
            previous=previous,
            payload={
                "stage": "LEDGER",
                "position_size": str(size),
                "fill_amount": str(order.amount),
                "scope": "simulation",
            },
            volatile={"ledger_db": str(run.path / "sigforge.db")},
        )

        expected = order.amount
        if scenario == "reconciliation_fail":
            expected = (order.amount or Decimal("0")) * Decimal("2")
        reconciled = size is not None and Decimal(str(size)) == Decimal(str(expected))
        previous = self._record(
            run,
            stage="RECONCILIATION",
            status="PASS" if reconciled else "FAIL",
            reason=(
                "position size reconciles with simulated fill"
                if reconciled
                else f"mismatch: position {size} != expected {expected}"
            ),
            previous=previous,
            payload={
                "stage": "RECONCILIATION",
                "position_size": str(size),
                "expected_size": str(expected),
                "scope": "simulation",
            },
        )
        if not reconciled:
            previous = self._skip_remaining(run, after="RECONCILIATION", previous=previous)
            run.write_verdict("SIMULATION_FAIL")
            return run, self.summary(run, verdict="SIMULATION_FAIL", scenario=scenario)

        previous = self._record(
            run,
            stage="TCA",
            status="PASS",
            reason="simulated fee + notional attributable",
            previous=previous,
            payload={
                "stage": "TCA",
                "fee_usdt": str(order.fee_usdt),
                "notional_usdt": spec["notional_usdt"],
                "scope": "simulation",
            },
        )
        previous = self._record(
            run,
            stage="VERDICT",
            status="PASS",
            reason="all simulation stages passed",
            previous=previous,
            payload={
                "stage": "VERDICT",
                "verdict": "SIMULATION_PASS",
                "scope": "simulation",
            },
        )
        run.write_verdict("SIMULATION_PASS")
        return run, self.summary(run, verdict="SIMULATION_PASS", scenario=scenario)

    # -- reporting ----------------------------------------------------------
    def summary(self, run: SimulationRun, *, verdict: str, scenario: str) -> dict:
        after = snapshot_production_state(self.production_data_dir)
        return {
            "scenario": scenario,
            "run_id": run.run_id,
            "run_dir": str(run.path),
            "verdict": verdict,
            "stages": {row["stage"]: row["status"] for row in run.stages()},
            "production_before": self.production_before,
            "production_after": after,
            "production_state_unchanged": self.production_before == after,
        }


def run_simulation(
    *, scenario: str = "valid", spec: dict[str, Any] | None = None, **kwargs: Any
) -> tuple[SimulationRun, dict]:
    return SimulationChain(**kwargs).run(scenario=scenario, spec=spec)
