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


@dataclass(frozen=True)
class RiskDecision:
    """Result of a rule evaluation."""

    verdict: RiskVerdict
    rule_id: str
    reason: str
    trigger_value: str | None = None
    limit_value: str | None = None

    @property
    def opens_blocked(self) -> bool:
        """OPEN/ADD/REVERSE denied for HALT/EMERGENCY; ALLOW/WARN permit opens."""
        return self.verdict in (RiskVerdict.HALT, RiskVerdict.EMERGENCY)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "rule_id": self.rule_id,
            "reason": self.reason,
            "trigger_value": self.trigger_value,
            "limit_value": self.limit_value,
            "opens_blocked": self.opens_blocked,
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
