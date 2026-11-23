"""Dynamic Weekly Rebalance Core Spine (L5 Policy + Risk + Leverage + Execution + Lifecycle).

Implements Steps 1 and 3-11 of the redesigned weekly rebalance architecture:
  - Strict separation between Council discovery recommendations (never direct orders)
    and L5 Policy / Risk / Leverage / HITL execution authorization.
  - Distinction between ``DATA_UNAVAILABLE`` (fail-closed halt) and
    ``NO_QUALIFIED_OPPORTUNITIES`` (valid flat / 0-position portfolio).
  - Joint position sizing (risk-budget / volatility / stop-distance / liquidity / correlation)
    and constrained dynamic leverage optimization (1x..37x).
  - Three-tier (single-trade, portfolio, account) pre-trade checks and independent
    post-trade continuous lifecycle risk monitoring.
  - Execution exclusively through ``ExecutionPipeline`` (``propose`` -> ``confirm_and_execute``
    -> ``_execute_via_policy_spine``).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer5_execution.risk.leverage_engine import (
    ABSOLUTE_MAX_LEVERAGE,
    DynamicLeverageDecision,
    DynamicLeverageInputs,
    VenueLeverageBracket,
    optimize_symbol_leverage,
)
from sigforge.layer5_execution.risk.limits import RiskLimits, WeeklyRebalanceLimits

if TYPE_CHECKING:
    from sigforge.layer5_execution.pipeline import ExecutionPipeline


@dataclass(frozen=True)
class WeeklyCandidateInput:
    """Candidate opportunity emitted by Council (strictly non-authorizing)."""

    symbol: str
    side: Literal["LONG", "SHORT"]
    council_score: float
    confidence: float
    expected_return_pct: float
    stop_loss_pct: float
    take_profit_pct: float
    volatility_weekly_pct: float
    quote_volume_24h_usdt: float
    top10_depth_usdt: float
    spread_bps: float
    funding_rate_bps_8h: float = 0.0
    liquidity_score: float = 0.85
    structure_score: float = 65.0
    catalyst_score: float = 55.0
    hotspot_score: float = 55.0
    derivatives_score: float | None = None
    risk_veto: bool = False
    risk_level: str = "LOW"
    min_notional_usdt: float = 5.0
    entry_price: float | None = None
    rationale: str = ""
    return_basis: str = ""
    risk_evaluation: str = ""
    cited_evidence_ids: tuple[str, ...] = ()
    authorizes_orders: bool = False


@dataclass(frozen=True)
class ExistingPositionInput:
    """Current open position snapshot for rebalance stay/trim/exit evaluation."""

    symbol: str
    side: Literal["LONG", "SHORT"]
    quantity: Decimal
    notional_usdt: Decimal
    entry_price: Decimal
    mark_price: Decimal
    leverage: int
    isolated_margin_usdt: Decimal
    unrealized_pnl_usdt: Decimal = Decimal("0")
    stop_price: Decimal | None = None
    liquidation_price: Decimal | None = None


@dataclass(frozen=True)
class AccountMarketSnapshot:
    """Point-in-time verified account and market snapshot (Step 1)."""

    as_of_utc: datetime
    equity_usdt: Decimal
    free_margin_usdt: Decimal
    data_healthy: bool = True
    data_issue: str = ""
    daily_pnl_pct: Decimal = Decimal("0")
    weekly_drawdown_pct: Decimal = Decimal("0")
    trading_halted: bool = False
    market_prices: Mapping[str, Decimal] = field(default_factory=dict)
    existing_positions: tuple[ExistingPositionInput, ...] = ()
    brackets_by_symbol: Mapping[str, tuple[VenueLeverageBracket, ...]] = field(default_factory=dict)
    venue_max_leverage_by_symbol: Mapping[str, int] = field(default_factory=dict)
    pairwise_correlations: Mapping[str, Mapping[str, float]] = field(default_factory=dict)


@dataclass(frozen=True)
class QualifiedOpportunity:
    """Candidate that cleared cost, liquidity, risk-reward, and anti-hype checks."""

    candidate: WeeklyCandidateInput
    entry_price: Decimal
    total_cost_pct: float
    net_expected_return_pct: float
    risk_reward_ratio: float
    quality_score: float
    liquidity_notional_cap_usdt: float


@dataclass(frozen=True)
class EliminatedCandidate:
    """Candidate rejected before portfolio allocation with explicit audit reason."""

    symbol: str
    side: str
    reasons: tuple[str, ...]
    detail: str
    council_score: float
    net_expected_return_pct: float | None = None


@dataclass(frozen=True)
class ExistingPositionAction:
    """Explicit stay / adjust / close evaluation for an existing position."""

    symbol: str
    current_side: str
    current_notional_usdt: Decimal
    target_notional_usdt: Decimal
    action: Literal["HOLD", "ADD", "REDUCE", "CLOSE"]
    reason: str


@dataclass(frozen=True)
class PlannedPositionAllocation:
    """Target position after joint risk-budget, correlation, and dynamic leverage sizing."""

    symbol: str
    side: Literal["LONG", "SHORT"]
    entry_price: Decimal
    stop_price: Decimal
    take_profit_price: Decimal
    stop_distance_pct: Decimal
    take_profit_pct: Decimal
    risk_budget_pct: Decimal
    target_notional_usdt: Decimal
    notional_pct_equity: Decimal
    required_margin_usdt: Decimal
    margin_pct_equity: Decimal
    potential_loss_usdt: Decimal
    leverage: int
    correlation_penalty_factor: float
    leverage_decision: DynamicLeverageDecision
    rationale: str
    return_basis: str
    risk_evaluation: str
    cited_evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class PreTradeRiskReport:
    """Three-tier (single-trade, portfolio, account) pre-trade risk check result."""

    passed: bool
    trade_checks: tuple[str, ...]
    portfolio_checks: tuple[str, ...]
    account_checks: tuple[str, ...]
    violations: tuple[str, ...] = ()
    portfolio_gross_leverage: float = 0.0
    total_risk_budget_pct: float = 0.0
    total_margin_used_usdt: float = 0.0
    projected_free_margin_pct: float = 1.0
    max_correlated_cluster_share: float = 0.0


@dataclass(frozen=True)
class RebalanceOrderSpec:
    """Single actionable order step ordered reduction-first before new risk."""

    symbol: str
    intent_type: IntentType
    side: Literal["LONG", "SHORT"]
    delta_quantity: Decimal
    target_notional_usdt: Decimal
    leverage: int
    intent: TradeIntent
    purpose: Literal["reduce", "increase"]
    reason: str


@dataclass(frozen=True)
class WeeklyRebalancePlan:
    """Complete explainable output of Steps 1-8 (never executes directly)."""

    plan_id: str
    as_of_utc: datetime
    status: Literal[
        "READY",
        "NO_REBALANCE_NEEDED",
        "NO_QUALIFIED_OPPORTUNITIES",
        "BLOCKED_DATA_UNAVAILABLE",
        "BLOCKED_RISK",
    ]
    rebalance_needed: bool
    data_healthy: bool
    authorizes_orders: bool
    summary: str
    equity_usdt: Decimal
    available_margin_after_releases_usdt: Decimal
    projected_free_margin_usdt: Decimal
    cash_retention_pct: float
    total_target_notional_usdt: Decimal
    qualified_opportunities: tuple[QualifiedOpportunity, ...]
    eliminated_candidates: tuple[EliminatedCandidate, ...]
    existing_position_actions: tuple[ExistingPositionAction, ...]
    target_positions: tuple[PlannedPositionAllocation, ...]
    orders: tuple[RebalanceOrderSpec, ...]
    pre_trade_risk: PreTradeRiskReport
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SpineExecutionReport:
    """Result of Step 9 executing the plan strictly through ExecutionPipeline."""

    plan_id: str
    executed_count: int
    pending_approval_ids: tuple[str, ...]
    results: tuple[OrderResult, ...]
    rejected_messages: tuple[str, ...]
    all_succeeded: bool


@dataclass(frozen=True)
class RebalanceReconciliationReport:
    """Step 10 verification against actual venue fills, positions, leverage, and margin."""

    plan_id: str
    reconciled: bool
    equity_usdt: Decimal
    free_margin_usdt: Decimal
    position_mismatches: tuple[str, ...]
    failed_orders: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class LifecycleAccountSnapshot:
    """Live post-trade account & position state for independent continuous risk monitor."""

    as_of_utc: datetime
    equity_usdt: Decimal
    free_margin_usdt: Decimal
    used_margin_usdt: Decimal
    daily_pnl_pct: Decimal
    weekly_drawdown_pct: Decimal
    kill_switch_active: bool = False
    positions: tuple[ExistingPositionInput, ...] = ()
    pairwise_correlations: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    event_risk_symbols: frozenset[str] = frozenset()
    data_healthy: bool = True


@dataclass(frozen=True)
class LifecycleRiskAction:
    """Independent post-trade risk decision: hold, dynamic de-risk, single close, or flatten."""

    symbol: str | None
    action: Literal["HOLD", "DE_RISK_REDUCE", "CLOSE_POSITION", "EMERGENCY_FLATTEN"]
    tier: Literal["TRADE", "PORTFOLIO", "ACCOUNT"]
    reduce_fraction: Decimal = Decimal("0")
    reduce_quantity: Decimal | None = None
    reason: str = ""


@dataclass(frozen=True)
class LifecycleMonitorDecision:
    """Outcome of continuous post-trade monitoring independent of weekly schedule."""

    status: Literal["OK", "DE_RISK_TRIGGERED", "EMERGENCY_FLATTEN", "DATA_UNAVAILABLE"]
    margin_utilization_pct: float
    gross_leverage: float
    actions: tuple[LifecycleRiskAction, ...]
    alerts: tuple[str, ...]


def _corr_value(
    matrix: Mapping[str, Mapping[str, float]],
    sym_a: str,
    sym_b: str,
) -> float:
    if sym_a == sym_b:
        return 1.0
    row = matrix.get(sym_a)
    if isinstance(row, Mapping) and sym_b in row:
        return max(-1.0, min(1.0, float(row[sym_b])))
    row_b = matrix.get(sym_b)
    if isinstance(row_b, Mapping) and sym_a in row_b:
        return max(-1.0, min(1.0, float(row_b[sym_a])))
    return 0.0


def evaluate_candidates(
    candidates: Sequence[WeeklyCandidateInput],
    snapshot: AccountMarketSnapshot,
    dyn_limits: WeeklyRebalanceLimits,
) -> tuple[list[QualifiedOpportunity], list[EliminatedCandidate]]:
    """Step 3: Evaluate quality, all-in costs, anti-hype trap, and venue feasibility."""
    qualified: list[QualifiedOpportunity] = []
    eliminated: list[EliminatedCandidate] = []

    for c in candidates:
        reasons: list[str] = []
        price = (
            Decimal(str(c.entry_price))
            if c.entry_price is not None and c.entry_price > 0
            else snapshot.market_prices.get(c.symbol, Decimal("0"))
        )
        if price <= 0:
            eliminated.append(
                EliminatedCandidate(
                    symbol=c.symbol,
                    side=c.side,
                    reasons=("MISSING_MARKET_PRICE",),
                    detail=f"{c.symbol} 缺少有效市场价格",
                    council_score=c.council_score,
                )
            )
            continue

        if c.risk_veto or str(c.risk_level).upper() == "CRITICAL":
            reasons.append("RISK_VETO")
        if (c.catalyst_score >= 75.0 or c.hotspot_score >= 75.0) and c.structure_score < 50.0:
            reasons.append("HYPE_WITHOUT_STRUCTURE")
        if c.council_score < 52.0 or c.confidence < 0.45:
            reasons.append("LOW_CONVICTION")
        if c.stop_loss_pct <= 0 or c.stop_loss_pct > dyn_limits.max_stop_loss_pct:
            reasons.append("STOP_DISTANCE_OUT_OF_RANGE")
        if c.volatility_weekly_pct >= 0.65:
            reasons.append("EXCESSIVE_VOLATILITY")
        if c.liquidity_score < 0.25 or c.quote_volume_24h_usdt < 5_000_000.0 or c.spread_bps > 25.0:
            reasons.append("INSUFFICIENT_LIQUIDITY")

        roundtrip_bps = 2.0 * (dyn_limits.taker_fee_bps + dyn_limits.slippage_bps) + 0.5 * max(0.0, c.spread_bps)
        if c.funding_rate_bps_8h != 0.0:
            # 21 funding settlements per 7-day rebalance cycle
            directional_funding = c.funding_rate_bps_8h if c.side == "LONG" else -c.funding_rate_bps_8h
            weekly_funding_bps = max(0.0, directional_funding * 21.0)
        else:
            weekly_funding_bps = dyn_limits.funding_cost_weekly_bps
        total_cost_pct = (roundtrip_bps + weekly_funding_bps) / 10_000.0
        net_return_pct = float(c.expected_return_pct) - total_cost_pct
        rr_ratio = float(c.take_profit_pct) / max(1e-6, float(c.stop_loss_pct))

        if net_return_pct <= 0.003:
            reasons.append("NEGATIVE_OR_LOW_NET_EXPECTANCY")
        if rr_ratio < 1.2:
            reasons.append("POOR_RISK_REWARD_RATIO")

        liq_notional_cap = max(
            0.0,
            min(c.quote_volume_24h_usdt * 0.002, max(c.top10_depth_usdt, 1000.0) * 0.5),
        )
        if liq_notional_cap < c.min_notional_usdt:
            reasons.append("BELOW_MIN_FEASIBLE_NOTIONAL")

        if reasons:
            eliminated.append(
                EliminatedCandidate(
                    symbol=c.symbol,
                    side=c.side,
                    reasons=tuple(reasons),
                    detail=f"淘汰原因：{', '.join(reasons)}（净预期 {net_return_pct:.2%}，合议分 {c.council_score:.1f}）",
                    council_score=c.council_score,
                    net_expected_return_pct=net_return_pct,
                )
            )
            continue

        # Risk-adjusted composite quality score in [0, 1]
        vol = max(0.03, float(c.volatility_weekly_pct))
        edge_per_vol = min(1.0, (net_return_pct / vol) / 1.2)
        rr_score = min(1.0, rr_ratio / 3.0)
        council_norm = max(0.0, min(1.0, (c.council_score - 40.0) / 55.0))
        quality = (
            0.40 * council_norm
            + 0.30 * edge_per_vol
            + 0.15 * rr_score
            + 0.15 * max(0.0, min(1.0, c.confidence))
        )
        qualified.append(
            QualifiedOpportunity(
                candidate=c,
                entry_price=price,
                total_cost_pct=total_cost_pct,
                net_expected_return_pct=net_return_pct,
                risk_reward_ratio=rr_ratio,
                quality_score=quality,
                liquidity_notional_cap_usdt=liq_notional_cap,
            )
        )

    qualified.sort(key=lambda q: (q.quality_score, q.net_expected_return_pct), reverse=True)
    return qualified, eliminated


def _target_stop_and_tp(
    side: Literal["LONG", "SHORT"],
    entry_price: Decimal,
    stop_pct: Decimal,
    tp_pct: Decimal,
) -> tuple[Decimal, Decimal]:
    if side == "LONG":
        return entry_price * (Decimal("1") - stop_pct), entry_price * (Decimal("1") + tp_pct)
    return entry_price * (Decimal("1") + stop_pct), entry_price * (Decimal("1") - tp_pct)


def _select_opportunity_subset_and_risk_budgets(
    qualified: Sequence[QualifiedOpportunity],
    snapshot: AccountMarketSnapshot,
    dyn_limits: WeeklyRebalanceLimits,
) -> list[tuple[QualifiedOpportunity, Decimal, float]]:
    """Step 5a: Dynamically pick subset & risk budgets with correlation/quality awareness."""
    if not qualified:
        return []

    top_qualities = [q.quality_score for q in qualified[:3]]
    avg_top_quality = sum(top_qualities) / len(top_qualities)
    # Conviction scaling: weak average opportunity quality scales total portfolio risk
    # utilization down automatically so cash & free margin stay preserved.
    if avg_top_quality >= 0.72:
        conviction_scale = 1.0
    elif avg_top_quality <= 0.35:
        conviction_scale = 0.25
    else:
        conviction_scale = 0.25 + (avg_top_quality - 0.35) / (0.72 - 0.35) * 0.75

    total_risk_budget = dyn_limits.max_portfolio_risk_budget_pct * conviction_scale

    chosen: list[QualifiedOpportunity] = []
    corr_penalties: dict[str, float] = {}
    for opp in qualified:
        c = opp.candidate
        signed_corr_sum = 0.0
        for prev in chosen:
            sign_align = 1.0 if prev.candidate.side == c.side else -1.0
            raw_corr = _corr_value(snapshot.pairwise_correlations, c.symbol, prev.candidate.symbol)
            signed_corr = sign_align * raw_corr
            if signed_corr > 0:
                signed_corr_sum += signed_corr
        penalty_factor = 1.0 / (1.0 + signed_corr_sum)
        # Do not clutter the book with sub-threshold redundant clones once we hold peers
        if len(chosen) >= 1 and signed_corr_sum >= 2.2 and opp.quality_score < 0.65:
            continue
        chosen.append(opp)
        corr_penalties[c.symbol] = penalty_factor

    raw_weights: dict[str, float] = {}
    for opp in chosen:
        sym = opp.candidate.symbol
        pen = corr_penalties[sym]
        vol = max(0.03, float(opp.candidate.volatility_weekly_pct))
        raw_weights[sym] = (opp.quality_score ** 1.4) * pen / math.sqrt(vol)

    weight_sum = sum(raw_weights.values())
    if weight_sum <= 0:
        return []

    raw_budgets: dict[str, float] = {
        opp.candidate.symbol: min(dyn_limits.max_risk_per_trade_pct, total_risk_budget * (raw_weights[opp.candidate.symbol] / weight_sum))
        for opp in chosen
    }

    # Enforce correlated cluster cap against total portfolio risk budget ceiling
    cluster_cap_risk = dyn_limits.max_correlated_cluster_pct * dyn_limits.max_portfolio_risk_budget_pct
    for i, oi in enumerate(chosen):
        si = oi.candidate.symbol
        cluster_syms = [si]
        for j, oj in enumerate(chosen):
            if i == j:
                continue
            sj = oj.candidate.symbol
            sign_align = 1.0 if oi.candidate.side == oj.candidate.side else -1.0
            if sign_align * _corr_value(snapshot.pairwise_correlations, si, sj) >= dyn_limits.max_pairwise_correlation:
                cluster_syms.append(sj)
        if len(cluster_syms) > 1:
            cluster_sum = sum(raw_budgets.get(s, 0.0) for s in cluster_syms)
            if cluster_sum > cluster_cap_risk > 0:
                scale = cluster_cap_risk / cluster_sum
                for s in cluster_syms:
                    raw_budgets[s] = raw_budgets[s] * scale

    budgets: list[tuple[QualifiedOpportunity, Decimal, float]] = []
    for opp in chosen:
        sym = opp.candidate.symbol
        rb_dec = Decimal(str(round(raw_budgets[sym], 6)))
        if rb_dec <= 0:
            continue
        budgets.append((opp, rb_dec, corr_penalties[sym]))
    return budgets


def evaluate_pre_trade_three_tier_risk(
    *,
    snapshot: AccountMarketSnapshot,
    allocations: Sequence[PlannedPositionAllocation],
    usable_free_margin_usdt: Decimal,
    dyn_limits: WeeklyRebalanceLimits,
    limits: RiskLimits,
) -> PreTradeRiskReport:
    """Step 7: Explicit single-trade, portfolio, and account pre-trade risk verification."""
    trade_checks: list[str] = []
    portfolio_checks: list[str] = []
    account_checks: list[str] = []
    violations: list[str] = []

    equity = snapshot.equity_usdt
    total_notional = Decimal("0")
    total_margin = Decimal("0")
    total_risk_usdt = Decimal("0")

    # Tier 1: Single-trade checks
    for alloc in allocations:
        d = alloc.leverage_decision
        if not d.feasible or alloc.leverage < 1 or alloc.leverage > ABSOLUTE_MAX_LEVERAGE:
            msg = f"TRADE[{alloc.symbol}]: 杠杆或保证金可行性失败 ({d.binding_constraint})"
            violations.append(msg)
        if alloc.leverage > d.matched_bracket.max_leverage:
            msg = f"TRADE[{alloc.symbol}]: 杠杆 {alloc.leverage}x 超过 Binance 档位上限 {d.matched_bracket.max_leverage}x"
            violations.append(msg)
        if alloc.potential_loss_usdt > equity * Decimal(str(dyn_limits.max_risk_per_trade_pct)) * Decimal("1.005"):
            msg = f"TRADE[{alloc.symbol}]: 单笔止损亏损 {alloc.potential_loss_usdt:.2f} 超过风险预算上限"
            violations.append(msg)
        if d.safety_margin_to_liquidation_pct <= 0:
            msg = f"TRADE[{alloc.symbol}]: 止损距离与预估强平价格安全间距不足"
            violations.append(msg)
        total_notional += alloc.target_notional_usdt
        total_margin += alloc.required_margin_usdt
        total_risk_usdt += alloc.potential_loss_usdt

    trade_checks.append(
        f"单笔风控检查 {len(allocations)} 笔：每笔均已校验强平缓冲、Binance 杠杆档位与单笔最大止损"
    )

    # Tier 2: Portfolio checks
    gross_lev = float(total_notional / equity) if equity > 0 else 0.0
    if gross_lev > dyn_limits.max_portfolio_gross_leverage + 1e-6:
        violations.append(
            f"PORTFOLIO: 组合总名义杠杆 {gross_lev:.2f}x 超过上限 {dyn_limits.max_portfolio_gross_leverage:.2f}x"
        )

    total_risk_pct = float(total_risk_usdt / equity) if equity > 0 else 0.0
    if total_risk_pct > dyn_limits.max_portfolio_risk_budget_pct + 1e-4:
        violations.append(
            f"PORTFOLIO: 组合总止损风险预算 {total_risk_pct:.2%} 超过上限 {dyn_limits.max_portfolio_risk_budget_pct:.2%}"
        )

    max_cluster_share = 0.0
    portfolio_budget_ref_usdt = equity * Decimal(str(dyn_limits.max_portfolio_risk_budget_pct))
    if portfolio_budget_ref_usdt > 0 and allocations:
        for i, ai in enumerate(allocations):
            cluster_risk = ai.potential_loss_usdt
            cluster_count = 1
            for j, aj in enumerate(allocations):
                if i == j:
                    continue
                sign_align = 1.0 if ai.side == aj.side else -1.0
                corr = sign_align * _corr_value(snapshot.pairwise_correlations, ai.symbol, aj.symbol)
                if corr >= dyn_limits.max_pairwise_correlation:
                    cluster_risk += aj.potential_loss_usdt
                    cluster_count += 1
            share = float(cluster_risk / portfolio_budget_ref_usdt)
            max_cluster_share = max(max_cluster_share, share)
        if any(True for _ in allocations) and max_cluster_share > dyn_limits.max_correlated_cluster_pct + 0.05:
            # Multi-asset correlated cluster share cannot dominate the portfolio risk budget
            for i, ai in enumerate(allocations):
                c_syms = [
                    aj.potential_loss_usdt
                    for j, aj in enumerate(allocations)
                    if i == j or (1.0 if ai.side == aj.side else -1.0) * _corr_value(snapshot.pairwise_correlations, ai.symbol, aj.symbol) >= dyn_limits.max_pairwise_correlation
                ]
                if len(c_syms) > 1 and float(sum(c_syms, Decimal("0")) / portfolio_budget_ref_usdt) > dyn_limits.max_correlated_cluster_pct + 0.05:
                    violations.append(
                        f"PORTFOLIO: 同向高相关簇风险占总预算比例 {max_cluster_share:.1%} 超过上限 {dyn_limits.max_correlated_cluster_pct:.1%}"
                    )
                    break

    portfolio_checks.append(
        f"组合风控：总名义杠杆 {gross_lev:.2f}x / 组合止损风险 {total_risk_pct:.2%} / 最大高相关簇占比 {max_cluster_share:.1%}"
    )

    # Tier 3: Account checks
    if equity <= 0:
        violations.append("ACCOUNT: 账户权益 <= 0")
    if snapshot.trading_halted:
        violations.append("ACCOUNT: 系统级交易熔断/Kill Switch 已激活")
    if float(snapshot.daily_pnl_pct) <= -limits.max_daily_loss_pct:
        violations.append(f"ACCOUNT: 当日亏损 {float(snapshot.daily_pnl_pct):.2%} 达到熔断线")
    if float(snapshot.weekly_drawdown_pct) >= dyn_limits.max_weekly_drawdown_pct:
        violations.append(f"ACCOUNT: 周度回撤 {float(snapshot.weekly_drawdown_pct):.2%} 达到上限")

    proj_free = usable_free_margin_usdt - total_margin
    proj_free_pct = float(proj_free / equity) if equity > 0 else 0.0
    if proj_free < 0:
        violations.append(
            f"ACCOUNT: 所需保证金 {total_margin:.2f} USDT 超过扣除安全垫后的可用保证金 {usable_free_margin_usdt:.2f} USDT"
        )
    account_checks.append(
        f"账户风控：可用保证金缓冲池 {usable_free_margin_usdt:.2f} USDT，执行后预留自由保证金率 {proj_free_pct:.1%}"
    )

    return PreTradeRiskReport(
        passed=len(violations) == 0,
        trade_checks=tuple(trade_checks),
        portfolio_checks=tuple(portfolio_checks),
        account_checks=tuple(account_checks),
        violations=tuple(violations),
        portfolio_gross_leverage=gross_lev,
        total_risk_budget_pct=total_risk_pct,
        total_margin_used_usdt=float(total_margin),
        projected_free_margin_pct=proj_free_pct,
        max_correlated_cluster_share=max_cluster_share,
    )


def _build_weekly_intent(
    *,
    plan_id: str,
    symbol: str,
    intent_type: IntentType,
    side: Literal["LONG", "SHORT"],
    leverage: int,
    stop_loss_pct: Decimal,
    take_profit_pct: Decimal,
    risk_budget_pct: Decimal,
    margin_pct_equity: Decimal,
    target_notional_usdt: Decimal,
    entry_price: Decimal,
    maint_margin_rate: Decimal,
    venue_max_leverage: int,
    volatility_weekly_pct: float,
    liquidity_usdt: float,
    max_loss_usdt: Decimal,
    confidence: float,
    thesis_summary: str,
    valid_until: datetime,
    reduce_quantity: Decimal | None = None,
    evidence_ids: Sequence[str] = (),
    rationale: str = "",
    next_leverage_blocker: str = "",
) -> TradeIntent:
    bounded_size_pct = max(Decimal("0.01"), min(Decimal("0.10"), margin_pct_equity))
    entry_spec: EntrySpec | None = None
    if intent_type in (IntentType.OPEN_LONG, IntentType.OPEN_SHORT, IntentType.ADD):
        entry_spec = EntrySpec(
            type="market",
            price=entry_price,
            size_pct_equity=bounded_size_pct,
            risk_budget_pct=max(Decimal("0.0001"), min(Decimal("1"), risk_budget_pct)),
        )
    safe_sl = max(Decimal("0.001"), min(Decimal("0.10"), stop_loss_pct))
    safe_tp = max(Decimal("0.002"), min(Decimal("0.30"), take_profit_pct))
    return TradeIntent(
        intent_id=f"{plan_id}-{symbol}-{intent_type.value}-{uuid4().hex[:6]}",
        symbol=symbol,
        intent_type=intent_type,
        intent_source=IntentSource.STRATEGY_DECISION,
        confidence=max(0.0, min(1.0, float(confidence))),
        entry=entry_spec,
        exit=ExitSpec(stop_loss_pct=safe_sl, take_profit_pct=safe_tp),
        valid_until=valid_until,
        agent_votes={
            "council": {
                "bias": side.lower(),
                "cited_evidence_ids": list(evidence_ids),
            }
        },
        dissent=[],
        thesis_summary=thesis_summary[:400] or f"Weekly dynamic {symbol} {side}",
        leverage=max(1, min(ABSOLUTE_MAX_LEVERAGE, int(leverage))),
        margin_mode="isolated",
        strategy_source={
            "mode": "dynamic_weekly_rebalance",
            "plan_id": plan_id,
            "margin_pct_equity": str(margin_pct_equity),
            "target_notional_usdt": str(target_notional_usdt),
            "maint_margin_rate": str(maint_margin_rate),
            "venue_max_leverage": int(venue_max_leverage),
            "volatility": str(volatility_weekly_pct),
            "liquidity_usdt": str(liquidity_usdt),
            "max_loss_usdt": str(max_loss_usdt),
            "reduce_quantity": str(reduce_quantity) if reduce_quantity is not None else None,
            "next_leverage_blocker": next_leverage_blocker,
            "rationale": rationale,
        },
    )


def build_dynamic_weekly_portfolio(
    snapshot: AccountMarketSnapshot,
    candidates: Sequence[WeeklyCandidateInput],
    limits: RiskLimits,
    *,
    plan_id: str | None = None,
    rebalance_deadband_pct: float = 0.15,
) -> WeeklyRebalancePlan:
    """Execute Steps 1-8: evaluate candidates, size dynamic book & leverage, and build orders."""
    pid = plan_id or f"wdr-{snapshot.as_of_utc:%Y%m%d%H%M%S}"
    dyn = limits.dynamic_weekly
    valid_until = snapshot.as_of_utc + timedelta(hours=24)

    # Fail-closed immediately when market/account snapshot is missing or stale
    if not snapshot.data_healthy or snapshot.equity_usdt <= 0:
        empty_risk = PreTradeRiskReport(
            passed=False,
            trade_checks=(),
            portfolio_checks=(),
            account_checks=(snapshot.data_issue or "市场或账户数据源不可用，已阻断调仓",),
            violations=(snapshot.data_issue or "DATA_UNAVAILABLE",),
        )
        return WeeklyRebalancePlan(
            plan_id=pid,
            as_of_utc=snapshot.as_of_utc,
            status="BLOCKED_DATA_UNAVAILABLE",
            rebalance_needed=False,
            data_healthy=False,
            authorizes_orders=False,
            summary=f"数据故障已安全阻断调仓（保持现状、不执行错误清仓）：{snapshot.data_issue or 'DATA_UNAVAILABLE'}",
            equity_usdt=max(Decimal("0"), snapshot.equity_usdt),
            available_margin_after_releases_usdt=max(Decimal("0"), snapshot.free_margin_usdt),
            projected_free_margin_usdt=max(Decimal("0"), snapshot.free_margin_usdt),
            cash_retention_pct=1.0,
            total_target_notional_usdt=Decimal("0"),
            qualified_opportunities=(),
            eliminated_candidates=(),
            existing_position_actions=(),
            target_positions=(),
            orders=(),
            pre_trade_risk=empty_risk,
            notes=("DATA_UNAVAILABLE",),
        )

    qualified, eliminated = evaluate_candidates(candidates, snapshot, dyn)
    held_by_sym = {p.symbol: p for p in snapshot.existing_positions if p.quantity > 0}
    released_margin = sum((p.isolated_margin_usdt for p in held_by_sym.values()), Decimal("0"))
    # Available margin for fresh sizing includes currently free balance plus margin
    # released from existing positions being rebalanced/closed, minus required cash buffer.
    total_account_margin_base = snapshot.free_margin_usdt + released_margin
    buffer_mult = Decimal(str(max(0.05, 1.0 - dyn.min_free_margin_buffer_pct)))
    usable_margin_budget = max(Decimal("0"), total_account_margin_base * buffer_mult)

    budget_rows = _select_opportunity_subset_and_risk_budgets(qualified, snapshot, dyn)

    preliminary_targets: dict[str, dict[str, Any]] = {}
    equity = snapshot.equity_usdt
    gross_cap_usdt = equity * Decimal(str(dyn.max_portfolio_gross_leverage))

    for opp, rb_pct, corr_pen in budget_rows:
        c = opp.candidate
        stop_dec = Decimal(str(round(c.stop_loss_pct, 6)))
        tp_dec = Decimal(str(round(c.take_profit_pct, 6)))
        risk_usdt = equity * rb_pct
        base_notional = risk_usdt / stop_dec
        # Cap by liquidity and pairwise correlation penalty
        corr_capped_notional = base_notional * Decimal(str(round(corr_pen, 4)))
        liq_capped_notional = min(corr_capped_notional, Decimal(str(round(opp.liquidity_notional_cap_usdt, 2))))
        if float(liq_capped_notional) < c.min_notional_usdt:
            eliminated.append(
                EliminatedCandidate(
                    symbol=c.symbol,
                    side=c.side,
                    reasons=("SIZED_BELOW_MIN_NOTIONAL",),
                    detail=f"经波动/流动性/相关性折减后目标名义 {float(liq_capped_notional):.2f} < 最小下单 {c.min_notional_usdt}",
                    council_score=c.council_score,
                    net_expected_return_pct=opp.net_expected_return_pct,
                )
            )
            continue
        preliminary_targets[c.symbol] = {
            "opp": opp,
            "rb_pct": rb_pct,
            "corr_pen": corr_pen,
            "stop_dec": stop_dec,
            "tp_dec": tp_dec,
            "notional": liq_capped_notional,
        }

    # Gross leverage proportional scaling across portfolio if combined notional exceeds cap
    sum_prelim = sum((v["notional"] for v in preliminary_targets.values()), Decimal("0"))
    if sum_prelim > gross_cap_usdt > 0:
        scale = gross_cap_usdt / sum_prelim
        for v in preliminary_targets.values():
            v["notional"] = (v["notional"] * scale).quantize(Decimal("0.01"))
            v["rb_pct"] = (v["rb_pct"] * scale).quantize(Decimal("0.000001"))

    # Step 6: Optimize leverage jointly with notional, brackets, volatility, and free margin
    allocations: list[PlannedPositionAllocation] = []
    corr_load_base = Decimal(str(min(1.0, max(0.0, (len(preliminary_targets) - 1) * 0.12))))
    risk_util_base = (
        sum((v["rb_pct"] for v in preliminary_targets.values()), Decimal("0"))
        / Decimal(str(max(1e-6, dyn.max_portfolio_risk_budget_pct)))
    )

    for sym, item in preliminary_targets.items():
        opp: QualifiedOpportunity = item["opp"]
        c = opp.candidate
        notional = item["notional"]
        stop_dec: Decimal = item["stop_dec"]
        tp_dec: Decimal = item["tp_dec"]
        rb_pct: Decimal = item["rb_pct"]
        stop_px, tp_px = _target_stop_and_tp(c.side, opp.entry_price, stop_dec, tp_dec)

        sym_corr_load = min(
            Decimal("1.0"),
            sum(
                (
                    Decimal(str(max(0.0, _corr_value(snapshot.pairwise_correlations, sym, other))))
                    for other in preliminary_targets
                    if other != sym and preliminary_targets[other]["opp"].candidate.side == c.side
                ),
                Decimal("0"),
            ) / Decimal("2.0"),
        ) if len(preliminary_targets) > 1 else corr_load_base

        brackets = snapshot.brackets_by_symbol.get(sym, ())
        venue_max = snapshot.venue_max_leverage_by_symbol.get(sym)
        lev_decision = optimize_symbol_leverage(
            DynamicLeverageInputs(
                symbol=sym,
                side=c.side,
                equity_usdt=equity,
                free_margin_usdt=usable_margin_budget,
                position_notional_usdt=notional,
                entry_price=opp.entry_price,
                stop_price=stop_px,
                max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                volatility_weekly_pct=Decimal(str(c.volatility_weekly_pct)),
                liquidity_score=Decimal(str(c.liquidity_score)),
                portfolio_correlation_load=sym_corr_load,
                portfolio_risk_utilization=min(Decimal("1.0"), risk_util_base),
                venue_brackets=brackets,
                venue_max_leverage=venue_max,
                system_max_leverage=dyn.system_max_leverage,
                liquidation_buffer_pct=Decimal(str(dyn.liquidation_buffer_pct)),
                max_margin_utilization_pct=Decimal(str(dyn.max_single_margin_pct / max(0.05, 1.0 - dyn.min_free_margin_buffer_pct))),
            )
        )

        # If notional breached a narrow Binance tier or margin floor, iteratively trim notional
        # to reconcile with venue bracket / margin capacity cleanly.
        if not lev_decision.feasible and brackets:
            capped_bracket = min(brackets, key=lambda b: b.notional_cap)
            safe_notional = min(notional, capped_bracket.notional_cap * Decimal("0.95"))
            if float(safe_notional) >= c.min_notional_usdt and safe_notional < notional:
                notional = safe_notional.quantize(Decimal("0.01"))
                lev_decision = optimize_symbol_leverage(
                    DynamicLeverageInputs(
                        symbol=sym,
                        side=c.side,
                        equity_usdt=equity,
                        free_margin_usdt=usable_margin_budget,
                        position_notional_usdt=notional,
                        entry_price=opp.entry_price,
                        stop_price=stop_px,
                        max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                        volatility_weekly_pct=Decimal(str(c.volatility_weekly_pct)),
                        liquidity_score=Decimal(str(c.liquidity_score)),
                        portfolio_correlation_load=sym_corr_load,
                        portfolio_risk_utilization=min(Decimal("1.0"), risk_util_base),
                        venue_brackets=brackets,
                        venue_max_leverage=venue_max,
                        system_max_leverage=dyn.system_max_leverage,
                        liquidation_buffer_pct=Decimal(str(dyn.liquidation_buffer_pct)),
                        max_margin_utilization_pct=Decimal("1.0"),
                    )
                )

        if not lev_decision.feasible:
            eliminated.append(
                EliminatedCandidate(
                    symbol=sym,
                    side=c.side,
                    reasons=("LEVERAGE_OPTIMIZATION_INFEASIBLE", lev_decision.binding_constraint),
                    detail=lev_decision.next_leverage_blocker,
                    council_score=c.council_score,
                    net_expected_return_pct=opp.net_expected_return_pct,
                )
            )
            continue

        notional_pct = notional / equity
        margin_pct = lev_decision.required_margin_usdt / equity
        allocations.append(
            PlannedPositionAllocation(
                symbol=sym,
                side=c.side,
                entry_price=opp.entry_price,
                stop_price=stop_px,
                take_profit_price=tp_px,
                stop_distance_pct=stop_dec,
                take_profit_pct=tp_dec,
                risk_budget_pct=(lev_decision.potential_loss_usdt / equity).quantize(Decimal("0.000001")),
                target_notional_usdt=notional,
                notional_pct_equity=notional_pct,
                required_margin_usdt=lev_decision.required_margin_usdt,
                margin_pct_equity=margin_pct,
                potential_loss_usdt=lev_decision.potential_loss_usdt,
                leverage=lev_decision.leverage,
                correlation_penalty_factor=item["corr_pen"],
                leverage_decision=lev_decision,
                rationale=c.rationale or f"Council 评分 {c.council_score:.1f}，风险预算 {float(rb_pct):.2%}",
                return_basis=c.return_basis or f"净预期收益 {opp.net_expected_return_pct:.2%}（扣费率/滑点 {opp.total_cost_pct:.2%}，R:R {opp.risk_reward_ratio:.2f}）",
                risk_evaluation=c.risk_evaluation or f"周波动率 {c.volatility_weekly_pct:.1%}，{lev_decision.rationale}",
                cited_evidence_ids=c.cited_evidence_ids,
            )
        )

    # Portfolio-wide margin budget scaling if combined isolated margin exceeds usable margin
    total_margin_req = sum((a.required_margin_usdt for a in allocations), Decimal("0"))
    if total_margin_req > usable_margin_budget > 0:
        margin_scale = usable_margin_budget / total_margin_req
        rescaled: list[PlannedPositionAllocation] = []
        for a in allocations:
            new_notional = (a.target_notional_usdt * margin_scale).quantize(Decimal("0.01"))
            opp_match = preliminary_targets[a.symbol]["opp"]
            if float(new_notional) < opp_match.candidate.min_notional_usdt:
                continue
            new_margin = (new_notional / Decimal(a.leverage)).quantize(Decimal("0.0001"))
            new_loss = (new_notional * a.stop_distance_pct).quantize(Decimal("0.0001"))
            rescaled.append(
                PlannedPositionAllocation(
                    **{
                        **a.__dict__,
                        "target_notional_usdt": new_notional,
                        "notional_pct_equity": new_notional / equity,
                        "required_margin_usdt": new_margin,
                        "margin_pct_equity": new_margin / equity,
                        "potential_loss_usdt": new_loss,
                        "risk_budget_pct": (new_loss / equity).quantize(Decimal("0.000001")),
                    }
                )
            )
        allocations = rescaled

    # Step 4 & 8: Evaluate existing holdings & emit ordered reduction-first TradeIntents
    alloc_by_sym = {a.symbol: a for a in allocations}
    pos_actions: list[ExistingPositionAction] = []
    reduce_orders: list[RebalanceOrderSpec] = []
    increase_orders: list[RebalanceOrderSpec] = []

    # 1) Close or trim held positions
    for sym in sorted(held_by_sym):
        pos = held_by_sym[sym]
        target = alloc_by_sym.get(sym)
        if target is None or target.side != pos.side:
            reason = "不再具备正净预期优势或已转向，执行平仓退出" if target is None else f"方向由 {pos.side} 转为 {target.side}，先平旧仓"
            pos_actions.append(
                ExistingPositionAction(
                    symbol=sym,
                    current_side=pos.side,
                    current_notional_usdt=pos.notional_usdt,
                    target_notional_usdt=Decimal("0"),
                    action="CLOSE",
                    reason=reason,
                )
            )
            reduce_orders.append(
                RebalanceOrderSpec(
                    symbol=sym,
                    intent_type=IntentType.CLOSE,
                    side=pos.side,
                    delta_quantity=pos.quantity,
                    target_notional_usdt=Decimal("0"),
                    leverage=max(1, pos.leverage),
                    intent=_build_weekly_intent(
                        plan_id=pid,
                        symbol=sym,
                        intent_type=IntentType.CLOSE,
                        side=pos.side,
                        leverage=max(1, pos.leverage),
                        stop_loss_pct=min(Decimal("0.015"), (Decimal("1") / Decimal(max(1, pos.leverage))) * Decimal("0.5")),
                        take_profit_pct=Decimal("0.06"),
                        risk_budget_pct=Decimal("0.005"),
                        margin_pct_equity=Decimal("0.01"),
                        target_notional_usdt=Decimal("0"),
                        entry_price=pos.mark_price,
                        maint_margin_rate=Decimal("0.005"),
                        venue_max_leverage=max(1, pos.leverage),
                        volatility_weekly_pct=0.1,
                        liquidity_usdt=1_000_000.0,
                        max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                        confidence=0.9,
                        thesis_summary=reason,
                        valid_until=valid_until,
                    ),
                    purpose="reduce",
                    reason=reason,
                )
            )
            continue

        rel_diff = abs(float(target.target_notional_usdt - pos.notional_usdt)) / max(1e-6, float(pos.notional_usdt))
        if rel_diff <= rebalance_deadband_pct and pos.leverage == target.leverage:
            pos_actions.append(
                ExistingPositionAction(
                    symbol=sym,
                    current_side=pos.side,
                    current_notional_usdt=pos.notional_usdt,
                    target_notional_usdt=pos.notional_usdt,
                    action="HOLD",
                    reason=f"偏离度 {rel_diff:.1%} 在免交易带 ({rebalance_deadband_pct:.0%}) 内，维持持仓不盲目调仓",
                )
            )
            continue

        if target.target_notional_usdt < pos.notional_usdt:
            diff_notional = pos.notional_usdt - target.target_notional_usdt
            trim_qty = (diff_notional / pos.mark_price).quantize(Decimal("0.00001"))
            reason = f"风险/相关性权重下调，名义持仓从 {pos.notional_usdt:.2f} 缩减至 {target.target_notional_usdt:.2f} USDT"
            pos_actions.append(
                ExistingPositionAction(
                    symbol=sym,
                    current_side=pos.side,
                    current_notional_usdt=pos.notional_usdt,
                    target_notional_usdt=target.target_notional_usdt,
                    action="REDUCE",
                    reason=reason,
                )
            )
            if trim_qty > 0:
                reduce_orders.append(
                    RebalanceOrderSpec(
                        symbol=sym,
                        intent_type=IntentType.FORCE_REDUCE,
                        side=pos.side,
                        delta_quantity=trim_qty,
                        target_notional_usdt=target.target_notional_usdt,
                        leverage=target.leverage,
                        intent=_build_weekly_intent(
                            plan_id=pid,
                            symbol=sym,
                            intent_type=IntentType.FORCE_REDUCE,
                            side=pos.side,
                            leverage=target.leverage,
                            stop_loss_pct=target.stop_distance_pct,
                            take_profit_pct=target.take_profit_pct,
                            risk_budget_pct=target.risk_budget_pct,
                            margin_pct_equity=target.margin_pct_equity,
                            target_notional_usdt=target.target_notional_usdt,
                            entry_price=pos.mark_price,
                            maint_margin_rate=target.leverage_decision.matched_bracket.maint_margin_rate,
                            venue_max_leverage=target.leverage_decision.matched_bracket.max_leverage,
                            volatility_weekly_pct=0.1,
                            liquidity_usdt=1_000_000.0,
                            max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                            confidence=0.85,
                            thesis_summary=reason,
                            valid_until=valid_until,
                            reduce_quantity=trim_qty,
                        ),
                        purpose="reduce",
                        reason=reason,
                    )
                )
        else:
            diff_notional = target.target_notional_usdt - pos.notional_usdt
            add_qty = (diff_notional / target.entry_price).quantize(Decimal("0.00001"))
            add_risk_budget = (diff_notional * target.stop_distance_pct / equity).quantize(Decimal("0.000001"))
            add_margin_pct = (diff_notional / Decimal(target.leverage) / equity).quantize(Decimal("0.0001"))
            reason = f"机会质量增强，追加 {diff_notional:.2f} USDT 名义持仓至 {target.target_notional_usdt:.2f} USDT"
            pos_actions.append(
                ExistingPositionAction(
                    symbol=sym,
                    current_side=pos.side,
                    current_notional_usdt=pos.notional_usdt,
                    target_notional_usdt=target.target_notional_usdt,
                    action="ADD",
                    reason=reason,
                )
            )
            if add_qty > 0:
                opp_match = preliminary_targets[sym]["opp"]
                increase_orders.append(
                    RebalanceOrderSpec(
                        symbol=sym,
                        intent_type=IntentType.ADD,
                        side=target.side,
                        delta_quantity=add_qty,
                        target_notional_usdt=diff_notional,
                        leverage=target.leverage,
                        intent=_build_weekly_intent(
                            plan_id=pid,
                            symbol=sym,
                            intent_type=IntentType.ADD,
                            side=target.side,
                            leverage=target.leverage,
                            stop_loss_pct=target.stop_distance_pct,
                            take_profit_pct=target.take_profit_pct,
                            risk_budget_pct=add_risk_budget,
                            margin_pct_equity=add_margin_pct,
                            target_notional_usdt=diff_notional,
                            entry_price=target.entry_price,
                            maint_margin_rate=target.leverage_decision.matched_bracket.maint_margin_rate,
                            venue_max_leverage=target.leverage_decision.matched_bracket.max_leverage,
                            volatility_weekly_pct=opp_match.candidate.volatility_weekly_pct,
                            liquidity_usdt=opp_match.liquidity_notional_cap_usdt,
                            max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                            confidence=opp_match.candidate.confidence,
                            thesis_summary=reason,
                            valid_until=valid_until,
                            evidence_ids=target.cited_evidence_ids,
                            rationale=target.rationale,
                            next_leverage_blocker=target.leverage_decision.next_leverage_blocker,
                        ),
                        purpose="increase",
                        reason=reason,
                    )
                )

    # 2) New openings (including flips from opposite side already added to reduce_orders)
    held_same_side = {
        a.symbol for a in allocations if a.symbol in held_by_sym and held_by_sym[a.symbol].side == a.side
    }
    for alloc in allocations:
        if alloc.symbol in held_same_side:
            continue
        qty = (alloc.target_notional_usdt / alloc.entry_price).quantize(Decimal("0.00001"))
        if qty <= 0:
            continue
        opp_match = preliminary_targets[alloc.symbol]["opp"]
        intent_type = IntentType.OPEN_LONG if alloc.side == "LONG" else IntentType.OPEN_SHORT
        increase_orders.append(
            RebalanceOrderSpec(
                symbol=alloc.symbol,
                intent_type=intent_type,
                side=alloc.side,
                delta_quantity=qty,
                target_notional_usdt=alloc.target_notional_usdt,
                leverage=alloc.leverage,
                intent=_build_weekly_intent(
                    plan_id=pid,
                    symbol=alloc.symbol,
                    intent_type=intent_type,
                    side=alloc.side,
                    leverage=alloc.leverage,
                    stop_loss_pct=alloc.stop_distance_pct,
                    take_profit_pct=alloc.take_profit_pct,
                    risk_budget_pct=alloc.risk_budget_pct,
                    margin_pct_equity=alloc.margin_pct_equity,
                    target_notional_usdt=alloc.target_notional_usdt,
                    entry_price=alloc.entry_price,
                    maint_margin_rate=alloc.leverage_decision.matched_bracket.maint_margin_rate,
                    venue_max_leverage=alloc.leverage_decision.matched_bracket.max_leverage,
                    volatility_weekly_pct=opp_match.candidate.volatility_weekly_pct,
                    liquidity_usdt=opp_match.liquidity_notional_cap_usdt,
                    max_loss_usdt=equity * Decimal(str(dyn.max_risk_per_trade_pct)),
                    confidence=opp_match.candidate.confidence,
                    thesis_summary=alloc.rationale,
                    valid_until=valid_until,
                    evidence_ids=alloc.cited_evidence_ids,
                    rationale=alloc.rationale,
                    next_leverage_blocker=alloc.leverage_decision.next_leverage_blocker,
                ),
                purpose="increase",
                reason=f"动态开仓 {alloc.symbol} ({alloc.side}) {alloc.leverage}x，名义 {alloc.target_notional_usdt:.2f} USDT",
            )
        )

    ordered_orders = tuple(reduce_orders + increase_orders)
    pre_risk = evaluate_pre_trade_three_tier_risk(
        snapshot=snapshot,
        allocations=allocations,
        usable_free_margin_usdt=total_account_margin_base,
        dyn_limits=dyn,
        limits=limits,
    )

    total_target_notional = sum((a.target_notional_usdt for a in allocations), Decimal("0"))
    total_margin_used = sum((a.required_margin_usdt for a in allocations), Decimal("0"))
    proj_free_margin = max(Decimal("0"), total_account_margin_base - total_margin_used)
    cash_retention_pct = max(0.0, min(1.0, float(proj_free_margin / equity))) if equity > 0 else 1.0

    if not pre_risk.passed:
        status: Any = "BLOCKED_RISK"
        rebalance_needed = False
        summary = "开仓前全维度风控未通过：" + "；".join(pre_risk.violations)
    elif not allocations and not ordered_orders:
        status = "NO_QUALIFIED_OPPORTUNITIES"
        rebalance_needed = False
        summary = "数据源正常，但当前市场无合格盈利机会，保持 0 持仓（100% 现金与可用保证金）"
    elif not allocations and ordered_orders:
        status = "NO_QUALIFIED_OPPORTUNITIES"
        rebalance_needed = True
        summary = f"数据源正常，当前无合格保留机会，将平掉 {len(ordered_orders)} 笔不达标旧仓并空仓观望（保留 100% 现金）"
    elif not ordered_orders:
        status = "NO_REBALANCE_NEEDED"
        rebalance_needed = False
        summary = f"现有 {len(pos_actions)} 个持仓均在目标免交易带内，本周无需调仓，保留自由保证金比例 {cash_retention_pct:.1%}"
    else:
        status = "READY"
        rebalance_needed = True
        summary = (
            f"动态入选 {len(allocations)} 个标的（待执行 {len(ordered_orders)} 笔调仓单），"
            f"总名义 {total_target_notional:.2f} USDT，占用保证金 {total_margin_used:.2f} USDT，"
            f"保留自由保证金比例 {cash_retention_pct:.1%}"
        )

    return WeeklyRebalancePlan(
        plan_id=pid,
        as_of_utc=snapshot.as_of_utc,
        status=status,
        rebalance_needed=rebalance_needed,
        data_healthy=True,
        authorizes_orders=False,  # Planning never authorizes execution directly
        summary=summary,
        equity_usdt=equity,
        available_margin_after_releases_usdt=total_account_margin_base,
        projected_free_margin_usdt=proj_free_margin,
        cash_retention_pct=cash_retention_pct,
        total_target_notional_usdt=total_target_notional,
        qualified_opportunities=tuple(qualified),
        eliminated_candidates=tuple(eliminated),
        existing_position_actions=tuple(pos_actions),
        target_positions=tuple(allocations),
        orders=ordered_orders,
        pre_trade_risk=pre_risk,
    )


def execute_weekly_rebalance_via_spine(
    plan: WeeklyRebalancePlan,
    pipeline: ExecutionPipeline,
    *,
    trace_id: str | None = None,
    auto_confirm: bool = False,
) -> SpineExecutionReport:
    """Step 9: Route every rebalance order strictly through ExecutionPipeline Policy/Risk/HITL Spine.

    Never bypasses ``propose``, ``RiskEngine``, ``PortfolioEngine``, ``ApprovalManager``,
    or ``_execute_via_policy_spine``.
    """
    if plan.status == "BLOCKED_DATA_UNAVAILABLE" or not plan.data_healthy:
        return SpineExecutionReport(
            plan_id=plan.plan_id,
            executed_count=0,
            pending_approval_ids=(),
            results=(),
            rejected_messages=("DATA_UNAVAILABLE: 数据不可用，禁止执行",),
            all_succeeded=False,
        )
    if not plan.pre_trade_risk.passed:
        return SpineExecutionReport(
            plan_id=plan.plan_id,
            executed_count=0,
            pending_approval_ids=(),
            results=(),
            rejected_messages=plan.pre_trade_risk.violations,
            all_succeeded=False,
        )
    if not plan.orders:
        return SpineExecutionReport(
            plan_id=plan.plan_id,
            executed_count=0,
            pending_approval_ids=(),
            results=(),
            rejected_messages=(),
            all_succeeded=True,
        )

    pending_ids: list[str] = []
    results: list[OrderResult] = []
    rejected: list[str] = []

    # ExecutionPipeline runs RiskEngine.pre_check -> PortfolioEngine.size -> RiskEngine.post_check
    # -> HITL PendingApproval -> confirm_and_execute -> _execute_via_policy_spine.
    for order_spec in plan.orders:
        prop = pipeline.propose(order_spec.intent, trace_id=trace_id or plan.plan_id)
        if not prop.risk_passed:
            rejected.append(f"{order_spec.symbol}: {'; '.join(prop.risk_reasons) or prop.message}")
            continue
        if prop.auto_result is not None:
            results.append(prop.auto_result)
            if not prop.auto_result.success:
                rejected.append(f"{order_spec.symbol}: {prop.auto_result.message}")
            continue
        if prop.approval is not None:
            if auto_confirm and order_spec.purpose == "reduce":
                res = pipeline.confirm_and_execute(prop.approval.approval_id, trace_id=trace_id or plan.plan_id)
                results.append(res)
                if not res.success:
                    rejected.append(f"{order_spec.symbol}: {res.message}")
            elif auto_confirm:
                res = pipeline.confirm_and_execute(prop.approval.approval_id, trace_id=trace_id or plan.plan_id)
                results.append(res)
                if not res.success:
                    rejected.append(f"{order_spec.symbol}: {res.message}")
            else:
                pending_ids.append(prop.approval.approval_id)

    executed = sum(1 for r in results if r.success)
    return SpineExecutionReport(
        plan_id=plan.plan_id,
        executed_count=executed,
        pending_approval_ids=tuple(pending_ids),
        results=tuple(results),
        rejected_messages=tuple(rejected),
        all_succeeded=len(rejected) == 0,
    )


def reconcile_weekly_rebalance(
    plan: WeeklyRebalancePlan,
    exchange: Any,
    execution_report: SpineExecutionReport,
) -> RebalanceReconciliationReport:
    """Step 10: Reconcile actual exchange positions, free margin, and fill results against plan."""
    equity = exchange.fetch_total_balance_usdt()
    free_margin = exchange.fetch_balance_usdt()
    failed_orders = tuple(
        f"{r.client_order_id or 'order'}: {r.message}" for r in execution_report.results if not r.success
    ) + execution_report.rejected_messages

    mismatches: list[str] = []
    if not execution_report.pending_approval_ids and plan.pre_trade_risk.passed:
        for alloc in plan.target_positions:
            actual_qty = exchange.fetch_position_size(alloc.symbol)
            expected_sign = Decimal("1") if alloc.side == "LONG" else Decimal("-1")
            expected_qty = (alloc.target_notional_usdt / alloc.entry_price) * expected_sign
            if abs(actual_qty) == 0 and abs(expected_qty) > 0:
                mismatches.append(f"{alloc.symbol}: 计划持仓 {expected_qty:.4f}，交易所实际持仓为 0")
                continue
            if actual_qty * expected_qty < 0:
                mismatches.append(f"{alloc.symbol}: 持仓方向不符（预期 {alloc.side}，实际数量 {actual_qty}）")
                continue
            rel_err = abs(abs(actual_qty) - abs(expected_qty)) / max(Decimal("1e-8"), abs(expected_qty))
            if rel_err > Decimal("0.15"):
                mismatches.append(
                    f"{alloc.symbol}: 成交数量偏差 {float(rel_err):.1%}（计划 {expected_qty:.4f}，实际 {actual_qty:.4f}）"
                )

    ok = len(failed_orders) == 0 and len(mismatches) == 0
    return RebalanceReconciliationReport(
        plan_id=plan.plan_id,
        reconciled=ok,
        equity_usdt=equity,
        free_margin_usdt=free_margin,
        position_mismatches=tuple(mismatches),
        failed_orders=failed_orders,
        summary=(
            f"对账通过：权益 {equity:.2f} USDT，可用保证金 {free_margin:.2f} USDT"
            if ok
            else f"对账发现 {len(mismatches)} 项持仓偏差 / {len(failed_orders)} 笔失败订单"
        ),
    )


def evaluate_post_trade_lifecycle_risk(
    snapshot: LifecycleAccountSnapshot,
    limits: RiskLimits,
) -> LifecycleMonitorDecision:
    """Step 11: Independent continuous post-trade risk control across all 3 risk tiers."""
    if not snapshot.data_healthy or snapshot.equity_usdt <= 0:
        return LifecycleMonitorDecision(
            status="DATA_UNAVAILABLE",
            margin_utilization_pct=0.0,
            gross_leverage=0.0,
            actions=(),
            alerts=("监控数据源不可用或权益无效，已触发告警",),
        )

    dyn = limits.dynamic_weekly
    equity = snapshot.equity_usdt
    margin_denom = max(equity, snapshot.used_margin_usdt + snapshot.free_margin_usdt)
    margin_util = float(snapshot.used_margin_usdt / margin_denom) if margin_denom > 0 else 0.0
    total_notional = sum((p.notional_usdt for p in snapshot.positions), Decimal("0"))
    gross_lev = float(total_notional / equity) if equity > 0 else 0.0

    actions: list[LifecycleRiskAction] = []
    alerts: list[str] = []

    # Tier 3: Account-level emergency gates (independent of weekly rebalance)
    if (
        snapshot.kill_switch_active
        or float(snapshot.daily_pnl_pct) <= -limits.max_daily_loss_pct
        or float(snapshot.weekly_drawdown_pct) >= dyn.max_weekly_drawdown_pct
        or margin_util >= dyn.emergency_margin_utilization_pct
    ):
        reason_parts = []
        if snapshot.kill_switch_active:
            reason_parts.append("Kill Switch 触发")
        if float(snapshot.daily_pnl_pct) <= -limits.max_daily_loss_pct:
            reason_parts.append(f"日亏损 {float(snapshot.daily_pnl_pct):.2%} 超限")
        if float(snapshot.weekly_drawdown_pct) >= dyn.max_weekly_drawdown_pct:
            reason_parts.append(f"周回撤 {float(snapshot.weekly_drawdown_pct):.2%} 超限")
        if margin_util >= dyn.emergency_margin_utilization_pct:
            reason_parts.append(f"保证金占用率 {margin_util:.1%} >= 紧急线 {dyn.emergency_margin_utilization_pct:.1%}")
        reason = "账户级紧急平仓：" + "，".join(reason_parts)
        alerts.append(reason)
        for pos in snapshot.positions:
            if pos.quantity > 0:
                actions.append(
                    LifecycleRiskAction(
                        symbol=pos.symbol,
                        action="EMERGENCY_FLATTEN",
                        tier="ACCOUNT",
                        reduce_fraction=Decimal("1"),
                        reduce_quantity=pos.quantity,
                        reason=reason,
                    )
                )
        return LifecycleMonitorDecision(
            status="EMERGENCY_FLATTEN",
            margin_utilization_pct=margin_util,
            gross_leverage=gross_lev,
            actions=tuple(actions),
            alerts=tuple(alerts),
        )

    # Tier 1: Single-trade protective exits (event hits, stop breach, liquidation distance squeeze)
    handled_symbols: set[str] = set()
    for pos in snapshot.positions:
        if pos.quantity <= 0 or pos.mark_price <= 0:
            continue
        if pos.symbol in snapshot.event_risk_symbols:
            reason = f"{pos.symbol} 命中事件风险退出名单"
            actions.append(
                LifecycleRiskAction(
                    symbol=pos.symbol,
                    action="CLOSE_POSITION",
                    tier="TRADE",
                    reduce_fraction=Decimal("1"),
                    reduce_quantity=pos.quantity,
                    reason=reason,
                )
            )
            alerts.append(reason)
            handled_symbols.add(pos.symbol)
            continue

        if pos.stop_price is not None and pos.stop_price > 0:
            stop_hit = (pos.side == "LONG" and pos.mark_price <= pos.stop_price) or (
                pos.side == "SHORT" and pos.mark_price >= pos.stop_price
            )
            if stop_hit:
                reason = f"{pos.symbol} 标记价 {pos.mark_price} 已跌破/升破止损价 {pos.stop_price}"
                actions.append(
                    LifecycleRiskAction(
                        symbol=pos.symbol,
                        action="CLOSE_POSITION",
                        tier="TRADE",
                        reduce_fraction=Decimal("1"),
                        reduce_quantity=pos.quantity,
                        reason=reason,
                    )
                )
                alerts.append(reason)
                handled_symbols.add(pos.symbol)
                continue

        if pos.liquidation_price is not None and pos.liquidation_price > 0:
            liq_dist = abs(pos.mark_price - pos.liquidation_price) / pos.mark_price
            stop_dist = (
                abs(pos.mark_price - pos.stop_price) / pos.mark_price
                if pos.stop_price and pos.stop_price > 0
                else Decimal("0.02")
            )
            if liq_dist <= max(Decimal("0.012"), stop_dist * Decimal("1.10")):
                # Dynamic de-risk trim by 50% (or close if tiny) to widen liquidation cushion
                trim_qty = (pos.quantity * Decimal("0.50")).quantize(Decimal("0.00001"))
                reason = f"{pos.symbol} 距离强平价过近（{float(liq_dist):.2%}），立即减仓 50% 扩大强平安全距离"
                actions.append(
                    LifecycleRiskAction(
                        symbol=pos.symbol,
                        action="DE_RISK_REDUCE",
                        tier="TRADE",
                        reduce_fraction=Decimal("0.50"),
                        reduce_quantity=trim_qty,
                        reason=reason,
                    )
                )
                alerts.append(reason)
                handled_symbols.add(pos.symbol)

    # Tier 2: Portfolio-level de-risking when margin utilization or gross exposure climbs
    portfolio_overloaded = (
        margin_util >= dyn.de_risk_margin_utilization_pct
        or gross_lev > dyn.max_portfolio_gross_leverage * 1.05
    )
    if portfolio_overloaded:
        # Reduce highest-notional / highest-risk remaining positions proportionally
        excess_ratio = max(
            (margin_util - dyn.de_risk_margin_utilization_pct * 0.9) / max(0.05, margin_util),
            (gross_lev - dyn.max_portfolio_gross_leverage) / max(0.1, gross_lev),
        )
        trim_frac = Decimal(str(round(min(0.65, max(0.25, excess_ratio)), 2)))
        remaining = sorted(
            (p for p in snapshot.positions if p.symbol not in handled_symbols and p.quantity > 0),
            key=lambda p: p.notional_usdt,
            reverse=True,
        )
        if remaining:
            reason = (
                f"组合保证金占用 ({margin_util:.1%}) 或总名义杠杆 ({gross_lev:.2f}x) 过高，"
                f"独立风控主动减仓 {float(trim_frac):.0%}"
            )
            alerts.append(reason)
            for pos in remaining:
                trim_qty = (pos.quantity * trim_frac).quantize(Decimal("0.00001"))
                if trim_qty > 0:
                    actions.append(
                        LifecycleRiskAction(
                            symbol=pos.symbol,
                            action="DE_RISK_REDUCE",
                            tier="PORTFOLIO",
                            reduce_fraction=trim_frac,
                            reduce_quantity=trim_qty,
                            reason=reason,
                        )
                    )

    if not actions:
        return LifecycleMonitorDecision(
            status="OK",
            margin_utilization_pct=margin_util,
            gross_leverage=gross_lev,
            actions=(LifecycleRiskAction(symbol=None, action="HOLD", tier="ACCOUNT", reason="全维度持仓风险健康"),),
            alerts=(),
        )

    return LifecycleMonitorDecision(
        status="DE_RISK_TRIGGERED",
        margin_utilization_pct=margin_util,
        gross_leverage=gross_lev,
        actions=tuple(actions),
        alerts=tuple(alerts),
    )


def enact_lifecycle_risk_actions(
    decision: LifecycleMonitorDecision,
    snapshot: LifecycleAccountSnapshot,
    pipeline: ExecutionPipeline,
    *,
    trace_id: str | None = None,
) -> tuple[OrderResult, ...]:
    """Execute de-risk reductions/closes strictly through ExecutionPipeline (auto-confirmed reduce-only)."""
    if decision.status in ("OK", "DATA_UNAVAILABLE"):
        return ()
    pos_map = {p.symbol: p for p in snapshot.positions}
    results: list[OrderResult] = []
    now = snapshot.as_of_utc if snapshot.as_of_utc.tzinfo else snapshot.as_of_utc.replace(tzinfo=timezone.utc)
    valid_until = now + timedelta(minutes=30)

    for act in decision.actions:
        if not act.symbol or act.action == "HOLD":
            continue
        pos = pos_map.get(act.symbol)
        if pos is None:
            continue
        itype = IntentType.CLOSE if act.action in ("CLOSE_POSITION", "EMERGENCY_FLATTEN") else IntentType.FORCE_REDUCE
        pos_lev = max(1, pos.leverage)
        safe_exit_sl = min(Decimal("0.015"), (Decimal("1") / Decimal(pos_lev)) * Decimal("0.5"))
        intent = _build_weekly_intent(
            plan_id=f"life-{now:%Y%m%d%H%M%S}",
            symbol=act.symbol,
            intent_type=itype,
            side=pos.side,
            leverage=pos_lev,
            stop_loss_pct=safe_exit_sl,
            take_profit_pct=Decimal("0.06"),
            risk_budget_pct=Decimal("0.01"),
            margin_pct_equity=Decimal("0.01"),
            target_notional_usdt=Decimal("0"),
            entry_price=pos.mark_price,
            maint_margin_rate=Decimal("0.005"),
            venue_max_leverage=max(1, pos.leverage),
            volatility_weekly_pct=0.1,
            liquidity_usdt=1_000_000.0,
            max_loss_usdt=snapshot.equity_usdt * Decimal("0.015"),
            confidence=0.95,
            thesis_summary=act.reason,
            valid_until=valid_until,
            reduce_quantity=act.reduce_quantity,
        )
        prop = pipeline.propose(intent, trace_id=trace_id or f"lifecycle-{now:%Y%m%d%H%M%S}")
        if prop.auto_result is not None:
            results.append(prop.auto_result)
        elif prop.approval is not None:
            results.append(pipeline.confirm_and_execute(prop.approval.approval_id, trace_id=trace_id))
        else:
            results.append(OrderResult(success=False, message="; ".join(prop.risk_reasons) or prop.message))
    return tuple(results)
