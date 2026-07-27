"""RiskGuard — qualification / veto facade (no sizing math)."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.contracts.execution import RiskCheckResult, RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.rules import evaluate_trading_state_rules

if TYPE_CHECKING:
    from collections.abc import Callable

    from sigforge.core.config.settings import CapitalThinLimitsSettings
    from sigforge.layer5_execution.risk.risk_rules import RiskDecision
    from sigforge.layer5_execution.recovery.position_sync import PositionSync
    from sigforge.persistence.repository import Repository

_OPENS_NEW_RISK = (
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
)

_HARD_STALE_MODES = frozenset({TradingMode.TESTNET, TradingMode.LIVE})


class RiskGuard:
    """Hard qualification gate. AI/strategy cannot bypass. Does not size orders."""

    def __init__(
        self,
        engine: RiskEngine,
        *,
        kill_switch_v0: bool = False,
        execution_quote_v0: bool = False,
        recovery_v0: bool = False,
        position_sync: PositionSync | None = None,
        capital_thin_limits_v0: bool = False,
        capital_thin_limits: CapitalThinLimitsSettings | None = None,
        repository: Repository | None = None,
        risk_rules_v0: bool = False,
        risk_decision_provider: "Callable[[], RiskDecision | None] | None" = None,
        ops_block_open_provider: "Callable[[], bool] | None" = None,
    ) -> None:
        self._engine = engine
        self.kill_switch_v0 = bool(kill_switch_v0)
        self.execution_quote_v0 = bool(execution_quote_v0)
        self.recovery_v0 = bool(recovery_v0)
        self.position_sync = position_sync
        self.capital_thin_limits_v0 = bool(capital_thin_limits_v0)
        self._capital_thin_limits = capital_thin_limits
        self._repository = repository
        self.risk_rules_v0 = bool(risk_rules_v0)
        self._risk_decision_provider = risk_decision_provider
        self._ops_block_open_provider = ops_block_open_provider

    def pre(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        trading_context: TradingContext | None = None,
    ) -> RiskCheckResult:
        gate_hits = self._safety_gate_hits(intent, trading_context)
        if gate_hits:
            return RiskCheckResult(passed=False, reasons=gate_hits, phase="pre")

        kill_hits = self._kill_switch_hits(intent, trading_context)
        if kill_hits:
            return RiskCheckResult(passed=False, reasons=kill_hits, phase="pre")

        sync_hits = self._position_sync_hits(intent, trading_context)
        if sync_hits:
            return RiskCheckResult(passed=False, reasons=sync_hits, phase="pre")

        truth_hits = self._truth_verified_hits(intent, trading_context)
        if truth_hits:
            return RiskCheckResult(passed=False, reasons=truth_hits, phase="pre")

        risk_rule_hits = self._risk_rule_hits(intent)
        if risk_rule_hits:
            return RiskCheckResult(passed=False, reasons=risk_rule_hits, phase="pre")

        ops_hits = self._ops_block_open_hits(intent)
        if ops_hits:
            return RiskCheckResult(passed=False, reasons=ops_hits, phase="pre")

        thin_hits = self._thin_capital_hits(intent, trading_context, context)
        if thin_hits:
            return RiskCheckResult(passed=False, reasons=thin_hits, phase="pre")

        ctx = self._overlay_trading_state(context, trading_context)
        if self.kill_switch_v0 and trading_context is not None:
            # Reuse trading-state rule bodies (no duplication of narratives).
            state_hits = evaluate_trading_state_rules(intent, ctx)
            if state_hits:
                reasons = [f"[{h.rule_id}] {h.narrative}" for h in state_hits]
                return RiskCheckResult(passed=False, reasons=reasons, phase="pre")

        return self._engine.pre_check(intent, ctx)

    def post(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        sizing: PortfolioSizingResult | None = None,
        trading_context: TradingContext | None = None,
        execution_quote: ExecutionQuote | None = None,
    ) -> RiskCheckResult:
        gate_hits = self._safety_gate_hits(intent, trading_context)
        if gate_hits:
            return RiskCheckResult(passed=False, reasons=gate_hits, phase="post")

        kill_hits = self._kill_switch_hits(intent, trading_context)
        if kill_hits:
            return RiskCheckResult(passed=False, reasons=kill_hits, phase="post")

        sync_hits = self._position_sync_hits(intent, trading_context)
        if sync_hits:
            return RiskCheckResult(passed=False, reasons=sync_hits, phase="post")

        truth_hits = self._truth_verified_hits(intent, trading_context)
        if truth_hits:
            return RiskCheckResult(passed=False, reasons=truth_hits, phase="post")

        risk_rule_hits = self._risk_rule_hits(intent)
        if risk_rule_hits:
            return RiskCheckResult(passed=False, reasons=risk_rule_hits, phase="post")

        thin_hits = self._thin_capital_hits(intent, trading_context, context)
        if thin_hits:
            return RiskCheckResult(passed=False, reasons=thin_hits, phase="post")

        quote_hits = self._quote_required_hits(
            trading_context=trading_context,
            execution_quote=execution_quote,
            sizing=sizing,
        )
        if quote_hits:
            return RiskCheckResult(passed=False, reasons=quote_hits, phase="post")

        venue_hits = self._venue_mismatch_hits(
            trading_context=trading_context,
            execution_quote=execution_quote,
        )
        if venue_hits:
            return RiskCheckResult(passed=False, reasons=venue_hits, phase="post")

        stale_hits = self._stale_quote_hits(
            intent,
            trading_context=trading_context,
            execution_quote=execution_quote,
        )
        if stale_hits:
            return RiskCheckResult(passed=False, reasons=stale_hits, phase="post")

        ctx = self._overlay_trading_state(context, trading_context)
        if self.kill_switch_v0 and trading_context is not None:
            state_hits = evaluate_trading_state_rules(intent, ctx)
            if state_hits:
                reasons = [f"[{h.rule_id}] {h.narrative}" for h in state_hits]
                return RiskCheckResult(passed=False, reasons=reasons, phase="post")

        return self._engine.post_check(
            intent, ctx, confirm_price, sizing=sizing
        )

    def _position_sync_hits(
        self,
        intent: TradeIntent,
        trading_context: TradingContext | None,
    ) -> list[str]:
        """WP-08: block opens on testnet/live when PositionSync reports mismatch."""
        if not self.recovery_v0 or self.position_sync is None:
            return []
        if not self.position_sync.opens_blocked:
            return []
        if trading_context is not None and trading_context.mode == TradingMode.PAPER:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        alert = self.position_sync.last_alert or "position sync mismatch"
        return [f"[POSITION_SYNC] opens blocked: {alert}"]

    def _safety_gate_hits(
        self,
        intent: TradeIntent,
        trading_context: TradingContext | None,
    ) -> list[str]:
        """Phase 2B-2: Trading Safety Gate — unified open permission (fail-closed)."""
        if self._repository is None:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        from sigforge.layer5_execution.safety.gate import TradingSafetyGate

        decision = TradingSafetyGate(self._repository).evaluate(
            intent, trading_context=trading_context
        )
        if decision.allowed:
            return []
        return list(decision.reasons)

    def _truth_verified_hits(
        self,
        intent: TradeIntent,
        trading_context: TradingContext | None,
    ) -> list[str]:
        """Phase 1B: block opens unless Execution Truth Verified (ETAS §6)."""
        if not self.recovery_v0 or self._repository is None:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        if trading_context is None or trading_context.mode not in _HARD_STALE_MODES:
            return []

        state = self._repository.load_execution_truth_state()
        if state is None:
            return [
                "[TRUTH] opens blocked: execution truth not verified "
                "(run native-recovery / startup truth)"
            ]
        if state.get("truth_verified") is True:
            return []
        recovery_state = state.get("recovery_state") or "unknown"
        return [
            f"[TRUTH] opens blocked: truth_verified=false "
            f"(recovery_state={recovery_state})"
        ]

    def _kill_switch_hits(
        self,
        intent: TradeIntent,
        trading_context: TradingContext | None,
    ) -> list[str]:
        if not self.kill_switch_v0 or trading_context is None:
            return []
        if not trading_context.kill_switch:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        return [
            "[KILL_SWITCH] kill switch active: open / add / reverse intents rejected"
        ]

    def _risk_rule_hits(self, intent: TradeIntent) -> list[str]:
        """Deny OPEN/ADD/REVERSE when Risk verdict blocks opens (Phase 3C-3).

        CLOSE/REDUCE never blocked at Risk layer. Flag-gated (risk_rules_v0);
        default off => legacy behaviour unchanged. Callable provider pattern
        allows RiskStateService to inject latest decision without coupling.
        """
        if not self.risk_rules_v0 or self._risk_decision_provider is None:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        decision = self._risk_decision_provider()
        if decision is None or not decision.opens_blocked:
            return []
        return [f"[RISK_RULE_{decision.rule_id}] {decision.reason}"]

    def _ops_block_open_hits(self, intent: TradeIntent) -> list[str]:
        # Phase 4: 顾问式 ops 硬门禁；仅对开新风险的意图，CLOSE 永不受影响。
        if self._ops_block_open_provider is None:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        try:
            blocked = bool(self._ops_block_open_provider())
        except Exception:  # noqa: BLE001
            return []
        return ["[OPS_BLOCK_OPEN] ops health degraded — opens blocked"] if blocked else []

    def _thin_capital_hits(
        self,
        intent: TradeIntent,
        trading_context: TradingContext | None,
        context: RiskContext,
    ) -> list[str]:
        if not self.capital_thin_limits_v0 or self._capital_thin_limits is None:
            return []
        if trading_context is None or trading_context.mode != TradingMode.LIVE:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []

        from sigforge.layer5_execution.risk.capital_guard import check_thin_capital_limits

        total_notional = Decimal("0")
        if self._repository is not None:
            for pos in self._repository.list_open_positions():
                total_notional += pos.size * pos.entry_price

        result = check_thin_capital_limits(
            intent,
            equity_usdt=context.equity_usdt,
            open_position_count=context.open_position_count,
            daily_pnl_pct=context.daily_pnl_pct,
            total_open_notional_usdt=total_notional,
            limits=self._capital_thin_limits,
        )
        return list(result.reasons)

    def _overlay_trading_state(
        self,
        context: RiskContext,
        trading_context: TradingContext | None,
    ) -> RiskContext:
        if not self.kill_switch_v0 or trading_context is None:
            return context
        # Merge halt sources for open rejection:
        # kill_switch OR circuit-breaker trading_halted OR trading_state==HALTED.
        # Do not wipe RiskContext.trading_halted — effective_trading_state()
        # maps it to HALTED (opens-only) when use_trading_state is on.
        if (
            trading_context.kill_switch
            or context.trading_halted
            or trading_context.trading_state == TradingState.HALTED
        ):
            state = TradingState.HALTED
        else:
            state = trading_context.trading_state
        return context.model_copy(
            update={
                "trading_state": state,
            }
        )

    def _quote_required_hits(
        self,
        *,
        trading_context: TradingContext | None,
        execution_quote: ExecutionQuote | None,
        sizing: PortfolioSizingResult | None,
    ) -> list[str]:
        if not self.execution_quote_v0:
            return []
        if trading_context is None or not trading_context.allow_real_order:
            return []
        quote_id = execution_quote.quote_id if execution_quote is not None else None
        if not quote_id:
            return [
                "[EXECUTION_QUOTE_REQUIRED] allow_real_order requires "
                "ExecutionQuote.quote_id for RiskGuard.post"
            ]
        if sizing is not None and not sizing.quote_id:
            return [
                "[EXECUTION_QUOTE_REQUIRED] PositionSizer result missing quote_id "
                "while allow_real_order is set"
            ]
        if sizing is not None and sizing.quote_id != quote_id:
            return [
                "[EXECUTION_QUOTE_MISMATCH] sizing.quote_id does not match "
                "ExecutionQuote.quote_id"
            ]
        return []

    def _venue_mismatch_hits(
        self,
        *,
        trading_context: TradingContext | None,
        execution_quote: ExecutionQuote | None,
    ) -> list[str]:
        if not self.execution_quote_v0:
            return []
        if trading_context is None or execution_quote is None:
            return []
        if not trading_context.allow_real_order:
            return []
        if execution_quote.venue == trading_context.venue:
            return []
        return [
            "[EXECUTION_QUOTE_VENUE_MISMATCH] ExecutionQuote.venue "
            f"{execution_quote.venue!r} != TradingContext.venue "
            f"{trading_context.venue!r}"
        ]

    def _stale_quote_hits(
        self,
        intent: TradeIntent,
        *,
        trading_context: TradingContext | None,
        execution_quote: ExecutionQuote | None,
    ) -> list[str]:
        """T6 precursor: stale ExecutionQuote hard-rejects opens on testnet/live."""
        if not self.execution_quote_v0:
            return []
        if trading_context is None or execution_quote is None:
            return []
        if trading_context.mode not in _HARD_STALE_MODES:
            return []
        if intent.intent_type not in _OPENS_NEW_RISK:
            return []
        if not execution_quote.stale:
            return []
        return [
            "[EXECUTION_QUOTE_STALE] stale ExecutionQuote hard-rejects opens "
            "on testnet/live"
        ]
