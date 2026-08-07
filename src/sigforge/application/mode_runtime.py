"""ModeRuntime — assemble TradingContext; promote/demote without a second spine.

When ``execution.mode_runtime_v0`` is ON, factory binds Context via this module.
Flag OFF leaves G01-B / ``build_paper_app`` unchanged (no Context injection).

Promote requires an explicit confirm token plus readiness checks.
Demote only changes mode/context fields — never deletes fills, ledger, or events.

**Adapter boundary:** promote/demote update ``TradingContext`` / mode only.
They do **not** hot-swap Fake↔Binance. Real testnet/live execution requires
``build_testnet_app`` / ``build_live_app`` (or CLI ``--testnet`` / ``--live``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import EnvSettings, SigForgeSettings

if TYPE_CHECKING:
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger
    from sigforge.persistence.event_store import SQLiteEventStore
    from sigforge.persistence.repository import Repository

_MODE_RANK: dict[TradingMode, int] = {
    TradingMode.PAPER: 0,
    TradingMode.TESTNET: 1,
    TradingMode.LIVE: 2,
}

_VENUE: dict[TradingMode, str] = {
    TradingMode.PAPER: "fake",
    TradingMode.DRY_RUN: "binance_testnet",
    TradingMode.TESTNET: "binance_testnet",
    TradingMode.LIVE: "binance_live",
}

_RISK_PROFILE: dict[TradingMode, str] = {
    TradingMode.PAPER: "paper_default",
    TradingMode.DRY_RUN: "dry_run_default",
    TradingMode.TESTNET: "testnet_default",
    TradingMode.LIVE: "live_default",
}

_APPROVAL_POLICY: dict[TradingMode, str] = {
    TradingMode.PAPER: "paper_auto",
    TradingMode.DRY_RUN: "dry_run_hitl",
    TradingMode.TESTNET: "testnet_hitl",
    TradingMode.LIVE: "live_hitl",
}

_CONFIRM_TOKENS: dict[TradingMode, str] = {
    TradingMode.TESTNET: "PROMOTE_TO_TESTNET",
    TradingMode.LIVE: "PROMOTE_TO_LIVE",
}


class ModeRuntimeError(ValueError):
    """Base error for ModeRuntime transitions."""


class PromoteRejected(ModeRuntimeError):
    """Promote blocked by missing confirm or failed readiness checks."""


class ModeTransitionError(ModeRuntimeError):
    """Illegal mode transition (skip promote steps / demote upward)."""


@dataclass(frozen=True)
class ReadinessCheck:
    name: str
    ok: bool
    message: str


@dataclass(frozen=True)
class ReadinessReport:
    ok: bool
    checks: list[ReadinessCheck] = field(default_factory=list)

    def failure_summary(self) -> str:
        failed = [c for c in self.checks if not c.ok]
        if not failed:
            return "readiness ok"
        return "; ".join(f"{c.name}: {c.message}" for c in failed)


def confirm_token_for(target: TradingMode | str) -> str:
    mode = _coerce_mode(target)
    token = _CONFIRM_TOKENS.get(mode)
    if token is None:
        raise ModeTransitionError(f"no promote confirm token for {mode.value}")
    return token


def _coerce_mode(mode: TradingMode | str) -> TradingMode:
    if isinstance(mode, TradingMode):
        return mode
    return TradingMode(str(mode).strip().lower())


class ModeRuntime:
    """Single owner of TradingContext assembly and mode transitions."""

    def __init__(
        self,
        *,
        settings: SigForgeSettings,
        env: EnvSettings | None = None,
        mode: TradingMode | str = TradingMode.PAPER,
        kill_switch: bool = False,
        trading_state: TradingState = TradingState.NORMAL,
        promotion_locked: bool = False,
        repository: Repository | None = None,
        event_store: SQLiteEventStore | None = None,
        decision_ledger: DecisionLedger | None = None,
        evaluation_ledger: EvaluationLedger | None = None,
        environment: Any | None = None,
    ) -> None:
        self._settings = settings
        self._env = env
        self._mode = _coerce_mode(mode)
        self._environment = environment
        self._kill_switch = bool(kill_switch)
        self._trading_state = trading_state
        self._promotion_locked = bool(promotion_locked)
        # Retention handles — demote must never delete through these.
        self._repository = repository
        self._event_store = event_store
        self._decision_ledger = decision_ledger
        self._evaluation_ledger = evaluation_ledger
        self._pipeline: ExecutionPipeline | None = None
        self._app: Any | None = None

    @property
    def mode(self) -> TradingMode:
        return self._mode

    @property
    def kill_switch(self) -> bool:
        return self._kill_switch

    @property
    def context(self) -> TradingContext:
        if self._pipeline is not None and self._pipeline.trading_context is not None:
            return self._pipeline.trading_context
        return self.build_context()

    def build_context(self) -> TradingContext:
        return self._context_for(self._mode)

    def check_readiness(self, target: TradingMode | str) -> ReadinessReport:
        target_mode = _coerce_mode(target)
        checks: list[ReadinessCheck] = []

        if target_mode == TradingMode.PAPER:
            checks.append(
                ReadinessCheck("target", True, "paper needs no elevate checks")
            )
            return ReadinessReport(ok=True, checks=checks)

        if self._environment is not None:
            from sigforge.core.config.binance_env import BinanceEnvironment

            target_env = (
                BinanceEnvironment.MAINNET
                if target_mode == TradingMode.LIVE
                else BinanceEnvironment.DEMO
            )
            env_ok = self._environment is target_env
            checks.append(
                ReadinessCheck(
                    "environment",
                    env_ok,
                    (
                        f"runtime environment={self._environment.value} matches "
                        f"target {target_mode.value}"
                        if env_ok
                        else (
                            f"runtime environment={self._environment.value} does not "
                            f"match target {target_mode.value}; "
                            "no cross-environment promote"
                        )
                    ),
                )
            )

        keys_ok = bool(self._env is not None and self._env.is_configured)
        checks.append(
            ReadinessCheck(
                "api_keys",
                keys_ok,
                "BINANCE_API_KEY/SECRET configured"
                if keys_ok
                else "API keys required for testnet/live",
            )
        )

        kill_ok = not self._kill_switch
        checks.append(
            ReadinessCheck(
                "kill_switch",
                kill_ok,
                "kill_switch off" if kill_ok else "kill_switch must be off to promote",
            )
        )

        min_c = Decimal(str(self._settings.live_capital_min_usdt))
        max_c = Decimal(str(self._settings.live_capital_max_usdt))
        capital_ok = min_c > 0 and max_c >= min_c
        checks.append(
            ReadinessCheck(
                "capital_limit",
                capital_ok,
                f"min={min_c} max={max_c}"
                if capital_ok
                else f"invalid capital bounds min={min_c} max={max_c}",
            )
        )

        # Target context will allow real orders on testnet/live.
        allow_real = target_mode in (TradingMode.TESTNET, TradingMode.LIVE)
        checks.append(
            ReadinessCheck(
                "allow_real_order",
                allow_real,
                "target allows real orders"
                if allow_real
                else "target does not allow real orders",
            )
        )

        state_ok = self._trading_state != TradingState.HALTED
        checks.append(
            ReadinessCheck(
                "trading_state",
                state_ok,
                f"trading_state={self._trading_state.value}"
                if state_ok
                else "trading_state HALTED blocks promote",
            )
        )

        return ReadinessReport(ok=all(c.ok for c in checks), checks=checks)

    def promote(self, target: TradingMode | str, *, confirm: str) -> TradingContext:
        """Raise mode/Context one step. Does not swap exchange adapters."""
        target_mode = _coerce_mode(target)
        if _MODE_RANK[target_mode] <= _MODE_RANK[self._mode]:
            raise ModeTransitionError(
                f"promote requires higher mode: current={self._mode.value} "
                f"target={target_mode.value}"
            )
        if _MODE_RANK[target_mode] != _MODE_RANK[self._mode] + 1:
            raise ModeTransitionError(
                f"promote must step adjacent modes (no skip): "
                f"{self._mode.value} → {target_mode.value}"
            )

        expected = confirm_token_for(target_mode)
        if (confirm or "").strip() != expected:
            raise PromoteRejected(
                f"explicit confirm required: pass confirm={expected!r}"
            )

        current_ctx = self.context
        if current_ctx.promotion_locked or self._promotion_locked:
            raise PromoteRejected(
                "promotion_locked — clear emergency per runbook before promote"
            )

        report = self.check_readiness(target_mode)
        if not report.ok:
            raise PromoteRejected(report.failure_summary())

        self._mode = target_mode
        ctx = self.build_context()
        self._sync_pipeline(ctx)
        return ctx

    def demote(self, target: TradingMode | str) -> TradingContext:
        """Lower mode/Context only. Never delete fills/ledger/events or swap adapters."""
        target_mode = _coerce_mode(target)
        if _MODE_RANK[target_mode] >= _MODE_RANK[self._mode]:
            raise ModeTransitionError(
                f"demote requires lower mode: current={self._mode.value} "
                f"target={target_mode.value}"
            )
        # Explicit non-deletion: do not call delete/clear on retention handles.
        _ = self._repository
        _ = self._event_store
        _ = self._decision_ledger
        _ = self._evaluation_ledger

        self._mode = target_mode
        ctx = self.build_context()
        self._sync_pipeline(ctx)
        return ctx

    def bind_pipeline(self, pipeline: ExecutionPipeline) -> TradingContext:
        """Inject TradingContext + mode into the existing execution spine."""
        self._pipeline = pipeline
        ctx = self.build_context()
        self._sync_pipeline(ctx)
        return ctx

    def attach_app(self, app: Any) -> None:
        """Keep SigForgeApp.mode aligned with Context after promote/demote."""
        self._app = app
        if app is not None and getattr(app, "mode", None) is not None:
            app.mode = self._mode.value

    def _sync_pipeline(self, ctx: TradingContext) -> None:
        # Phase 2B-1: durable Safety State overrides in-memory kill/state on bind.
        if self._repository is not None:
            from sigforge.application.emergency_gate import (
                hydrate_trading_context_from_safety,
            )

            hydrate_trading_context_from_safety(ctx, self._repository)
        self._kill_switch = bool(ctx.kill_switch)
        self._trading_state = ctx.trading_state
        self._promotion_locked = bool(ctx.promotion_locked)
        if self._pipeline is not None:
            self._pipeline.trading_context = ctx
            self._pipeline.mode = ctx.mode.value
        if self._app is not None:
            self._app.mode = ctx.mode.value

    def _context_for(self, mode: TradingMode) -> TradingContext:
        min_c = Decimal(str(self._settings.live_capital_min_usdt))
        max_c = Decimal(str(self._settings.live_capital_max_usdt))
        if mode == TradingMode.PAPER:
            capital = CapitalLimit(
                min_usdt=Decimal("0"),
                max_usdt=Decimal("1000000"),
            )
            allow_real = False
        elif mode == TradingMode.DRY_RUN:
            capital = CapitalLimit(min_usdt=min_c, max_usdt=max_c)
            allow_real = False
        else:
            capital = CapitalLimit(min_usdt=min_c, max_usdt=max_c)
            allow_real = True
        return TradingContext(
            mode=mode,
            venue=_VENUE[mode],
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile=_RISK_PROFILE[mode],
            approval_policy=_APPROVAL_POLICY[mode],
            capital_limit=capital,
            allow_real_order=allow_real,
            kill_switch=self._kill_switch,
            trading_state=self._trading_state,
            promotion_locked=self._promotion_locked,
        )


def bind_mode_runtime(
    pipeline: ExecutionPipeline,
    settings: SigForgeSettings,
    *,
    mode: str,
    env: EnvSettings | None = None,
    repository: Any = None,
    event_store: Any = None,
    decision_ledger: Any = None,
    evaluation_ledger: Any = None,
    kill_switch: bool = False,
) -> ModeRuntime | None:
    """Factory helper: inject Context when ``mode_runtime_v0`` is ON; else no-op."""
    if not settings.execution.mode_runtime_v0:
        return None
    runtime = ModeRuntime(
        settings=settings,
        env=env,
        mode=mode,
        kill_switch=kill_switch,
        repository=repository,
        event_store=event_store,
        decision_ledger=decision_ledger,
        evaluation_ledger=evaluation_ledger,
    )
    runtime.bind_pipeline(pipeline)
    return runtime
