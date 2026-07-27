"""Risk Rule Engine — pure verdict evaluation over RiskSnapshot (Phase 3C-2).

RCAS §4.3 / §5. This module is a *pure* policy function: it consumes a
RiskSnapshot + thresholds and returns a RiskDecision. It does **not** call
Safety (Kill/Flatten), touch Truth, or mutate TradingContext — that wiring is
Phase 3C-3 (`actions.py` + RiskGuard). Kept dependency-free (stdlib only) so it
is unit-testable without the pydantic contract stack.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sigforge.layer5_execution.risk_state.snapshot import RiskSnapshot


class RiskVerdict(str, Enum):
    """Frozen verdict enum (RCAS §4.3)."""

    ALLOW = "ALLOW"
    WARN = "WARN"
    HALT = "HALT"
    EMERGENCY = "EMERGENCY"


@dataclass(frozen=True)
class RiskRuleConfig:
    """Thresholds for the v1 rules. Loaded from sigforge_risk.yaml in 3C-3."""

    max_daily_loss_pct: Decimal
    max_drawdown_pct: Decimal
    warn_ratio: Decimal = Decimal("0.8")
    # Phase 3D — position / exposure / margin limits
    max_open_positions: int = 3
    max_position_pct: Decimal = Decimal("0.08")
    max_leverage: Decimal = Decimal("3")
    max_notional_hard_cap_usdt: Decimal | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "RiskRuleConfig":
        """Build a RiskRuleConfig from a parsed ``sigforge_risk.yaml`` mapping.

        Only Rule Engine keys are consumed; unrelated RiskLimits keys (for
        example ``approval_timeout_sec``) are ignored. Kept here (not in
        ``limits.py``) so the pure evaluator stays importable without the
        pydantic/config stack.
        """

        def _dec(key: str, default: str) -> Decimal:
            raw = data.get(key)
            return Decimal(str(raw)) if raw is not None else Decimal(default)

        hard_cap_raw = data.get("max_notional_hard_cap_usdt")
        hard_cap = Decimal(str(hard_cap_raw)) if hard_cap_raw is not None else None
        open_raw = data.get("max_open_positions")
        return cls(
            max_daily_loss_pct=_dec("max_daily_loss_pct", "0.03"),
            max_drawdown_pct=_dec("max_drawdown_pct", "0.10"),
            warn_ratio=_dec("warn_ratio", "0.8"),
            max_open_positions=int(open_raw) if open_raw is not None else 3,
            max_position_pct=_dec("max_position_pct", "0.08"),
            max_leverage=_dec("max_leverage", "3"),
            max_notional_hard_cap_usdt=hard_cap,
        )


@dataclass(frozen=True)
class RiskDecision:
    """Result of a rule evaluation."""

    verdict: RiskVerdict
    rule_id: str
    reason: str
    trigger_value: str | None = None
    limit_value: str | None = None
    deny_open: bool = False

    @property
    def opens_blocked(self) -> bool:
        """OPEN/ADD/REVERSE denied for HALT/EMERGENCY or an explicit deny_open.

        ``deny_open`` covers position-level limit breaches (POSITION_COUNT /
        POSITION_PCT / soft EXPOSURE) that block opening new risk but must NOT
        trigger an account-level Kill.
        """
        return (
            self.verdict in (RiskVerdict.HALT, RiskVerdict.EMERGENCY)
            or self.deny_open
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "rule_id": self.rule_id,
            "reason": self.reason,
            "trigger_value": self.trigger_value,
            "limit_value": self.limit_value,
            "opens_blocked": self.opens_blocked,
            "deny_open": self.deny_open,
        }


def evaluate_risk(snapshot: RiskSnapshot, config: RiskRuleConfig) -> RiskDecision:
    """Map a RiskSnapshot to a single RiskDecision.

    Precedence (fail-closed first, then hard breaches, then soft warnings):
      1. degraded / untrusted  → HALT (RISK_STATE_DEGRADED)
      2. daily loss breach     → HALT (DAILY_LOSS)
      3. max drawdown breach   → HALT (MAX_DRAWDOWN)
      4. approaching either    → WARN
      5. otherwise             → ALLOW
    """
    # 1. Fail-closed: an untrusted/degraded snapshot must never permit opens.
    if snapshot.degraded or not snapshot.trusted:
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="RISK_STATE_DEGRADED",
            reason="RiskState degraded/untrusted — fail-closed HALT",
        )

    daily_loss_limit = -config.max_daily_loss_pct
    dd_limit = config.max_drawdown_pct

    # 2. Daily loss (daily_pnl_pct is signed; loss is negative).
    if snapshot.daily_pnl_pct <= daily_loss_limit:
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="DAILY_LOSS",
            reason="Daily loss limit breached — stop new risk + Safety HALT",
            trigger_value=str(snapshot.daily_pnl_pct),
            limit_value=str(daily_loss_limit),
        )

    # 3. Max drawdown (drawdown_pct is non-negative).
    if snapshot.drawdown_pct >= dd_limit:
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="MAX_DRAWDOWN",
            reason="Max drawdown breached — stop new risk + Safety HALT",
            trigger_value=str(snapshot.drawdown_pct),
            limit_value=str(dd_limit),
        )

    # 3b. Exposure hard cap (account-level HALT).
    if (
        config.max_notional_hard_cap_usdt is not None
        and snapshot.notional_exposure_usdt > config.max_notional_hard_cap_usdt
    ):
        return RiskDecision(
            verdict=RiskVerdict.HALT,
            rule_id="EXPOSURE_NOTIONAL",
            reason="Total notional over hard cap — Safety HALT",
            trigger_value=str(snapshot.notional_exposure_usdt),
            limit_value=str(config.max_notional_hard_cap_usdt),
        )

    # 3c. Exposure leverage proxy (deny-open only; no Kill).
    if snapshot.equity_usdt > 0:
        implied_leverage = snapshot.notional_exposure_usdt / snapshot.equity_usdt
        if implied_leverage > config.max_leverage:
            return RiskDecision(
                verdict=RiskVerdict.WARN,
                rule_id="EXPOSURE_NOTIONAL",
                reason="Implied leverage over limit — deny new opens",
                trigger_value=str(implied_leverage),
                limit_value=str(config.max_leverage),
                deny_open=True,
            )

    # 3d. Position count (deny-open only). An additional open would exceed max.
    open_count = sum(1 for v in snapshot.exposure.values() if Decimal(str(v)) != 0)
    if open_count >= config.max_open_positions:
        return RiskDecision(
            verdict=RiskVerdict.WARN,
            rule_id="POSITION_COUNT",
            reason="Open position count at limit — deny new opens",
            trigger_value=str(open_count),
            limit_value=str(config.max_open_positions),
            deny_open=True,
        )

    # 3e. Single-name concentration (deny-open only).
    if snapshot.equity_usdt > 0:
        for row in snapshot.position_summary:
            try:
                size = abs(Decimal(str(row.get("venue_size", "0"))))
                mark = Decimal(str(row.get("mark") or "0"))
            except (ArithmeticError, ValueError):
                continue
            if size == 0 or mark <= 0:
                continue
            name_pct = (size * mark) / snapshot.equity_usdt
            if name_pct > config.max_position_pct:
                return RiskDecision(
                    verdict=RiskVerdict.WARN,
                    rule_id="POSITION_PCT",
                    reason="Single-name exposure over limit — deny new opens",
                    trigger_value=str(name_pct),
                    limit_value=str(config.max_position_pct),
                    deny_open=True,
                )

    # 4. Soft warning zone (approaching a limit but not breached).
    daily_warn = daily_loss_limit * config.warn_ratio
    dd_warn = dd_limit * config.warn_ratio
    if snapshot.daily_pnl_pct <= daily_warn:
        return RiskDecision(
            verdict=RiskVerdict.WARN,
            rule_id="DAILY_LOSS",
            reason="Approaching daily loss limit",
            trigger_value=str(snapshot.daily_pnl_pct),
            limit_value=str(daily_loss_limit),
        )
    if snapshot.drawdown_pct >= dd_warn:
        return RiskDecision(
            verdict=RiskVerdict.WARN,
            rule_id="MAX_DRAWDOWN",
            reason="Approaching max drawdown limit",
            trigger_value=str(snapshot.drawdown_pct),
            limit_value=str(dd_limit),
        )

    # 5. Within budget.
    return RiskDecision(
        verdict=RiskVerdict.ALLOW,
        rule_id="OK",
        reason="Within risk budget",
    )
