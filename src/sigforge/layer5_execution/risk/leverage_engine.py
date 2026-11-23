from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

ABSOLUTE_MAX_LEVERAGE = 37


@dataclass(frozen=True)
class LeverageInputs:
    equity_usdt: Decimal
    position_notional_usdt: Decimal
    entry_price: Decimal
    stop_price: Decimal
    maintenance_margin_rate: Decimal
    liquidation_buffer_pct: Decimal
    max_loss_usdt: Decimal | None = None
    max_portfolio_exposure_usdt: Decimal | None = None
    current_portfolio_exposure_usdt: Decimal = Decimal("0")
    margin_mode: Literal["isolated", "cross"] = "isolated"
    symbol_leverage: int | None = None


@dataclass(frozen=True)
class LeverageResult:
    effective_leverage: Decimal
    required_margin_usdt: Decimal
    maintenance_margin_usdt: Decimal
    liquidation_price: Decimal
    liquidation_buffer_pct: Decimal
    stress_loss_usdt: Decimal
    safe: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class VenueLeverageBracket:
    """One Binance USD-M Futures notional/leverage tier."""

    bracket_id: int
    notional_floor: Decimal
    notional_cap: Decimal
    max_leverage: int
    maint_margin_rate: Decimal
    maint_amount: Decimal = Decimal("0")


@dataclass(frozen=True)
class DynamicLeverageInputs:
    """Joint inputs for 1x..37x constrained dynamic leverage optimization."""

    symbol: str
    side: Literal["LONG", "SHORT"]
    equity_usdt: Decimal
    free_margin_usdt: Decimal
    position_notional_usdt: Decimal
    entry_price: Decimal
    stop_price: Decimal
    max_loss_usdt: Decimal
    volatility_weekly_pct: Decimal
    liquidity_score: Decimal = Decimal("1.0")
    portfolio_correlation_load: Decimal = Decimal("0")
    portfolio_risk_utilization: Decimal = Decimal("0")
    venue_brackets: tuple[VenueLeverageBracket, ...] = ()
    venue_max_leverage: int | None = None
    system_max_leverage: int = ABSOLUTE_MAX_LEVERAGE
    liquidation_buffer_pct: Decimal = Decimal("0.20")
    max_margin_utilization_pct: Decimal = Decimal("0.85")
    default_maint_margin_rate: Decimal = Decimal("0.005")


@dataclass(frozen=True)
class DynamicLeverageDecision:
    """Full optimization outcome and constraint attribution for one position."""

    symbol: str
    feasible: bool
    leverage: int
    position_notional_usdt: Decimal
    required_margin_usdt: Decimal
    maintenance_margin_usdt: Decimal
    potential_loss_usdt: Decimal
    stop_distance_pct: Decimal
    estimated_liquidation_price: Decimal
    liquidation_distance_pct: Decimal
    safety_margin_to_liquidation_pct: Decimal
    matched_bracket: VenueLeverageBracket
    caps: dict[str, int]
    binding_constraint: str
    next_leverage_blocker: str
    rationale: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "feasible": self.feasible,
            "leverage": self.leverage,
            "position_notional_usdt": float(self.position_notional_usdt),
            "required_margin_usdt": float(self.required_margin_usdt),
            "maintenance_margin_usdt": float(self.maintenance_margin_usdt),
            "potential_loss_usdt": float(self.potential_loss_usdt),
            "stop_distance_pct": float(self.stop_distance_pct),
            "estimated_liquidation_price": float(self.estimated_liquidation_price),
            "liquidation_distance_pct": float(self.liquidation_distance_pct),
            "safety_margin_to_liquidation_pct": float(self.safety_margin_to_liquidation_pct),
            "matched_bracket": {
                "bracket_id": self.matched_bracket.bracket_id,
                "notional_floor": float(self.matched_bracket.notional_floor),
                "notional_cap": float(self.matched_bracket.notional_cap),
                "max_leverage": self.matched_bracket.max_leverage,
                "maint_margin_rate": float(self.matched_bracket.maint_margin_rate),
                "maint_amount": float(self.matched_bracket.maint_amount),
            },
            "caps": dict(self.caps),
            "binding_constraint": self.binding_constraint,
            "next_leverage_blocker": self.next_leverage_blocker,
            "rationale": self.rationale,
            "reasons": list(self.reasons),
        }


def safe_max_leverage(
    *,
    stop_distance_pct: Decimal,
    maintenance_margin_rate: Decimal,
    liquidation_buffer_pct: Decimal,
) -> Decimal:
    """Theoretical max leverage where the stop still sits outside the
    liquidation buffer: leverage <= 1 / (stop_distance + maintenance*(1+buffer)).
    """
    denom = stop_distance_pct + maintenance_margin_rate * (Decimal("1") + liquidation_buffer_pct)
    if denom <= 0:
        return Decimal("1")
    return Decimal("1") / denom


def strict_stop_liquidation_max_leverage(
    *,
    stop_distance_pct: Decimal,
    maintenance_margin_rate: Decimal,
    liquidation_buffer_pct: Decimal,
) -> int:
    """Largest integer leverage where stop remains strictly inside liquidation safety buffer.

    Requires BOTH:
      1. ``stop_distance < (1/L - mmr) * (1 - buffer)`` (isolated liquidation physics)
      2. ``stop_distance <= (1/L) * (1 - buffer)`` (RiskEngine rules.py check)
    Returns 0 when even 1x cannot keep the stop outside the buffered liquidation threshold.
    """
    if stop_distance_pct <= 0 or liquidation_buffer_pct < 0 or liquidation_buffer_pct >= 1:
        return 0
    keep = Decimal("1") - liquidation_buffer_pct
    denom = stop_distance_pct + maintenance_margin_rate * keep
    if denom <= 0:
        return 0
    raw = int(keep / denom)
    if raw < 1:
        return 0
    while raw >= 1:
        liq_dist = (Decimal("1") / Decimal(raw)) - maintenance_margin_rate
        if liq_dist > 0 and stop_distance_pct < liq_dist * keep and stop_distance_pct <= (Decimal("1") / Decimal(raw)) * keep:
            return raw
        raw -= 1
    return 0


def resolve_binance_bracket(
    notional_usdt: Decimal,
    brackets: Sequence[VenueLeverageBracket],
    *,
    default_max_leverage: int = 20,
    default_mmr: Decimal = Decimal("0.005"),
) -> VenueLeverageBracket:
    """Select the active Binance notional bracket for ``notional_usdt``."""
    if not brackets:
        return VenueLeverageBracket(
            bracket_id=1,
            notional_floor=Decimal("0"),
            notional_cap=Decimal("50000"),
            max_leverage=max(1, int(default_max_leverage)),
            maint_margin_rate=default_mmr,
        )
    ordered = sorted(brackets, key=lambda b: (b.notional_floor, b.notional_cap))
    target = max(Decimal("0"), notional_usdt)
    for b in ordered:
        if target <= b.notional_cap:
            return b
    return ordered[-1]


def evaluate_leverage(inputs: LeverageInputs) -> LeverageResult:
    if inputs.equity_usdt <= 0 or inputs.position_notional_usdt <= 0 or inputs.entry_price <= 0:
        return LeverageResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            Decimal("0"), False, ("INVALID_INPUT",),
        )

    effective_lev = inputs.position_notional_usdt / inputs.equity_usdt
    margin_lev = (
        Decimal(max(1, int(inputs.symbol_leverage)))
        if inputs.symbol_leverage is not None
        else max(effective_lev, Decimal("1"))
    )
    required_margin = inputs.position_notional_usdt / margin_lev
    maintenance_margin = inputs.position_notional_usdt * inputs.maintenance_margin_rate

    liq_ref_lev = Decimal(int(inputs.symbol_leverage)) if inputs.symbol_leverage is not None else effective_lev
    liq_move = (Decimal("1") / liq_ref_lev) - inputs.maintenance_margin_rate if liq_ref_lev > 0 else Decimal("0")
    liq_price = inputs.entry_price * (Decimal("1") - max(Decimal("0"), liq_move))

    liq_buffer_pct = max(Decimal("0"), liq_move)
    stop_distance = abs(inputs.entry_price - inputs.stop_price) / inputs.entry_price

    reasons: list[str] = []
    if stop_distance <= 0:
        reasons.append("STOP_TOO_CLOSE")
    if liq_buffer_pct > 0 and stop_distance >= liq_buffer_pct * (Decimal("1") - inputs.liquidation_buffer_pct):
        reasons.append("STOP_INSIDE_LIQUIDATION_BUFFER")

    stress_loss = inputs.position_notional_usdt * (stop_distance + inputs.liquidation_buffer_pct * stop_distance)
    if inputs.max_loss_usdt is not None and stress_loss > inputs.max_loss_usdt:
        reasons.append("STRESS_LOSS_EXCEEDS_MAX_LOSS")

    exposure = inputs.current_portfolio_exposure_usdt + inputs.position_notional_usdt
    if inputs.max_portfolio_exposure_usdt is not None and exposure > inputs.max_portfolio_exposure_usdt:
        reasons.append("PORTFOLIO_EXPOSURE_EXCEEDED")

    return LeverageResult(
        effective_leverage=effective_lev,
        required_margin_usdt=required_margin,
        maintenance_margin_usdt=maintenance_margin,
        liquidation_price=liq_price,
        liquidation_buffer_pct=liq_buffer_pct,
        stress_loss_usdt=stress_loss,
        safe=not reasons,
        reasons=tuple(reasons),
    )


def _ceil_div(num: Decimal, den: Decimal) -> int:
    if den <= 0:
        return 999
    q, rem = divmod(num, den)
    return int(q) + (1 if rem > 0 else 0)


def _estimated_liquidation_price(
    *,
    side: Literal["LONG", "SHORT"],
    entry_price: Decimal,
    leverage: int,
    mmr: Decimal,
    maint_amount: Decimal = Decimal("0"),
    notional_usdt: Decimal = Decimal("0"),
) -> tuple[Decimal, Decimal]:
    if leverage <= 0 or entry_price <= 0:
        return Decimal("0"), Decimal("0")
    # Isolated initial margin ratio = 1/L; maint_amount shifts effective mmr slightly downward in tiered brackets
    eff_mmr = mmr
    if maint_amount > 0 and notional_usdt > 0:
        eff_mmr = max(Decimal("0"), mmr - (maint_amount / notional_usdt))
    liq_dist = max(Decimal("0"), (Decimal("1") / Decimal(leverage)) - eff_mmr)
    if side == "LONG":
        liq_price = max(Decimal("0"), entry_price * (Decimal("1") - liq_dist))
    else:
        liq_price = entry_price * (Decimal("1") + liq_dist)
    return liq_price, liq_dist


def optimize_symbol_leverage(inputs: DynamicLeverageInputs) -> DynamicLeverageDecision:
    """Optimize per-symbol isolated leverage in ``1..37`` under joint risk constraints.

    Always enforces:
      - System absolute hard ceiling ``ABSOLUTE_MAX_LEVERAGE = 37``
      - Binance symbol & notional tier ``leverageBracket`` limit
      - Stop-loss vs. estimated liquidation price safety distance
      - Asset weekly volatility regime ceiling
      - Microstructure/liquidity ceiling
      - Portfolio correlation & risk-budget load ceiling
      - Account free-margin floor vs. safe ceiling consistency
    """
    bracket = resolve_binance_bracket(
        inputs.position_notional_usdt,
        inputs.venue_brackets,
        default_max_leverage=inputs.venue_max_leverage or 20,
        default_mmr=inputs.default_maint_margin_rate,
    )
    if (
        inputs.equity_usdt <= 0
        or inputs.position_notional_usdt <= 0
        or inputs.entry_price <= 0
        or inputs.stop_price <= 0
    ):
        return DynamicLeverageDecision(
            symbol=inputs.symbol,
            feasible=False,
            leverage=0,
            position_notional_usdt=max(Decimal("0"), inputs.position_notional_usdt),
            required_margin_usdt=Decimal("0"),
            maintenance_margin_usdt=Decimal("0"),
            potential_loss_usdt=Decimal("0"),
            stop_distance_pct=Decimal("0"),
            estimated_liquidation_price=Decimal("0"),
            liquidation_distance_pct=Decimal("0"),
            safety_margin_to_liquidation_pct=Decimal("0"),
            matched_bracket=bracket,
            caps={},
            binding_constraint="INVALID_INPUT",
            next_leverage_blocker="输入参数（权益、名义仓位、入场价或止损价）无效",
            rationale="输入数值缺失或非正，无法优化杠杆",
            reasons=("INVALID_INPUT",),
        )

    wrong_side = (inputs.side == "LONG" and inputs.stop_price >= inputs.entry_price) or (
        inputs.side == "SHORT" and inputs.stop_price <= inputs.entry_price
    )
    stop_dist = abs(inputs.entry_price - inputs.stop_price) / inputs.entry_price
    if wrong_side or stop_dist <= 0:
        return DynamicLeverageDecision(
            symbol=inputs.symbol,
            feasible=False,
            leverage=0,
            position_notional_usdt=inputs.position_notional_usdt,
            required_margin_usdt=Decimal("0"),
            maintenance_margin_usdt=Decimal("0"),
            potential_loss_usdt=Decimal("0"),
            stop_distance_pct=stop_dist,
            estimated_liquidation_price=Decimal("0"),
            liquidation_distance_pct=Decimal("0"),
            safety_margin_to_liquidation_pct=Decimal("0"),
            matched_bracket=bracket,
            caps={},
            binding_constraint="INVALID_STOP_PRICE",
            next_leverage_blocker="止损方向或距离设置不合法，禁止开仓",
            rationale=f"{inputs.symbol} ({inputs.side}) 止损价 {inputs.stop_price} 相对入场价 {inputs.entry_price} 方向无效",
            reasons=("INVALID_STOP_PRICE",),
        )

    mmr = bracket.maint_margin_rate
    potential_loss = inputs.position_notional_usdt * stop_dist
    maintenance_margin = max(
        Decimal("0"),
        inputs.position_notional_usdt * mmr - bracket.maint_amount,
    )

    system_cap = min(max(1, int(inputs.system_max_leverage)), ABSOLUTE_MAX_LEVERAGE)
    binance_cap = bracket.max_leverage
    if inputs.venue_max_leverage is not None:
        binance_cap = min(binance_cap, max(1, int(inputs.venue_max_leverage)))

    stop_liq_cap = strict_stop_liquidation_max_leverage(
        stop_distance_pct=stop_dist,
        maintenance_margin_rate=mmr,
        liquidation_buffer_pct=inputs.liquidation_buffer_pct,
    )

    vol_w = max(Decimal("0.01"), inputs.volatility_weekly_pct)
    vol_cap = max(1, int(Decimal("1.60") / vol_w))

    liq_score = max(Decimal("0.05"), min(Decimal("1.0"), inputs.liquidity_score))
    liq_cap = (
        ABSOLUTE_MAX_LEVERAGE + 1
        if liq_score >= Decimal("0.85")
        else max(1, int(Decimal(ABSOLUTE_MAX_LEVERAGE) * liq_score))
    )

    corr_load = max(Decimal("0"), min(Decimal("1.0"), inputs.portfolio_correlation_load))
    risk_util = max(Decimal("0"), min(Decimal("1.0"), inputs.portfolio_risk_utilization))
    excess_util = max(Decimal("0"), risk_util - Decimal("0.50"))
    port_denom = Decimal("1") + corr_load * Decimal("1.5") + excess_util * Decimal("1.6")
    portfolio_cap = (
        ABSOLUTE_MAX_LEVERAGE + 1
        if port_denom <= Decimal("1")
        else max(1, int(Decimal(ABSOLUTE_MAX_LEVERAGE) / port_denom))
    )

    usable_free = max(Decimal("0"), inputs.free_margin_usdt * inputs.max_margin_utilization_pct)
    min_req_lev = _ceil_div(inputs.position_notional_usdt, usable_free)

    caps = {
        "system_cap": system_cap,
        "binance_bracket_cap": binance_cap,
        "stop_liquidation_cap": stop_liq_cap,
        "volatility_cap": min(ABSOLUTE_MAX_LEVERAGE, vol_cap),
        "liquidity_cap": min(ABSOLUTE_MAX_LEVERAGE, liq_cap),
        "portfolio_risk_cap": min(ABSOLUTE_MAX_LEVERAGE, portfolio_cap),
        "min_required_for_margin": min_req_lev,
    }

    cap_order = (
        ("BINANCE_NOTIONAL_BRACKET", binance_cap),
        ("STOP_LIQUIDATION_BUFFER", stop_liq_cap),
        ("VOLATILITY_REGIME_CAP", vol_cap),
        ("LIQUIDITY_DEPTH_CAP", liq_cap),
        ("PORTFOLIO_RISK_CAP", portfolio_cap),
        ("SYSTEM_MAX_37X", system_cap),
    )
    max_safe = min(v for _, v in cap_order)

    reasons: list[str] = []
    if potential_loss > inputs.max_loss_usdt * Decimal("1.0005"):
        reasons.append("MAX_LOSS_EXCEEDED")
    if max_safe < 1:
        reasons.append("STOP_LIQUIDATION_BUFFER_UNSAFE")
    if min_req_lev > max_safe:
        reasons.append("MARGIN_FLOOR_EXCEEDS_SAFE_LEVERAGE")

    if reasons:
        first_blocker = next((k for k, v in cap_order if v <= max_safe), reasons[0])
        return DynamicLeverageDecision(
            symbol=inputs.symbol,
            feasible=False,
            leverage=0,
            position_notional_usdt=inputs.position_notional_usdt,
            required_margin_usdt=(inputs.position_notional_usdt / Decimal(max(1, max_safe))),
            maintenance_margin_usdt=maintenance_margin,
            potential_loss_usdt=potential_loss,
            stop_distance_pct=stop_dist,
            estimated_liquidation_price=Decimal("0"),
            liquidation_distance_pct=Decimal("0"),
            safety_margin_to_liquidation_pct=Decimal("0"),
            matched_bracket=bracket,
            caps=caps,
            binding_constraint=reasons[0] if "MAX_LOSS_EXCEEDED" in reasons else first_blocker,
            next_leverage_blocker=(
                f"当前最低需要 {min_req_lev}x 杠杆以满足保证金，但安全上限仅允许 {max_safe}x（受限于 {first_blocker}）；"
                f"止损潜在亏损 {potential_loss:.2f} USDT / 预算上限 {inputs.max_loss_usdt:.2f} USDT"
            ),
            rationale=(
                f"{inputs.symbol} 未能通过联合杠杆与保证金检验（原因：{', '.join(reasons)}；最大安全杠杆 {max_safe}x，保证金需求最低 {min_req_lev}x）"
            ),
            reasons=tuple(reasons),
        )

    chosen = max(1, min(max_safe, ABSOLUTE_MAX_LEVERAGE))
    required_margin = inputs.position_notional_usdt / Decimal(chosen)
    liq_price, liq_dist = _estimated_liquidation_price(
        side=inputs.side,
        entry_price=inputs.entry_price,
        leverage=chosen,
        mmr=mmr,
        maint_amount=bracket.maint_amount,
        notional_usdt=inputs.position_notional_usdt,
    )
    safety_gap = liq_dist - stop_dist

    binding_names = [name for name, val in cap_order if val == chosen]
    binding = binding_names[0]

    next_lev = chosen + 1
    next_breaks: list[str] = []
    if next_lev > ABSOLUTE_MAX_LEVERAGE or chosen >= system_cap:
        next_breaks.append(f"触及系统绝对杠杆硬上限 ({system_cap}x <= 37x)")
    if next_lev > binance_cap:
        next_breaks.append(
            f"超过 Binance 档位 {bracket.bracket_id} 名义限额 ({float(bracket.notional_cap):,.0f} USDT 对应上限 {binance_cap}x)"
        )
    if next_lev > stop_liq_cap:
        _, next_liq_dist = _estimated_liquidation_price(
            side=inputs.side,
            entry_price=inputs.entry_price,
            leverage=next_lev,
            mmr=mmr,
            maint_amount=bracket.maint_amount,
            notional_usdt=inputs.position_notional_usdt,
        )
        next_breaks.append(
            f"提高至 {next_lev}x 将使强平距离缩窄至 {float(next_liq_dist):.2%}，压缩止损 {float(stop_dist):.2%} 的 {float(inputs.liquidation_buffer_pct):.0%} 安全缓冲"
        )
    if next_lev > vol_cap:
        next_breaks.append(f"超过周波动率 {float(vol_w):.1%} 对应的波动率约束上限 ({vol_cap}x)")
    if next_lev > liq_cap:
        next_breaks.append(f"超过流动性评分 {float(liq_score):.2f} 对应的流动性上限 ({liq_cap}x)")
    if next_lev > portfolio_cap:
        next_breaks.append(f"超过组合相关性/风险占用上限 ({portfolio_cap}x)")

    next_blocker_text = "；".join(next_breaks) if next_breaks else f"已达到约束集合最优解 ({chosen}x)"
    rationale = (
        f"{inputs.symbol} ({inputs.side}) 目标名义 {float(inputs.position_notional_usdt):.2f} USDT，"
        f"最优杠杆 {chosen}x（所需保证金 {float(required_margin):.2f} USDT，潜在止损亏损 {float(potential_loss):.2f} USDT），"
        f"止损距离 {float(stop_dist):.2%}，预估强平价 {float(liq_price):.4f}（强平距离 {float(liq_dist):.2%}，领先止损 {float(safety_gap):.2%}）；"
        f"当前瓶颈约束：{binding}。"
    )
    return DynamicLeverageDecision(
        symbol=inputs.symbol,
        feasible=True,
        leverage=chosen,
        position_notional_usdt=inputs.position_notional_usdt,
        required_margin_usdt=required_margin,
        maintenance_margin_usdt=maintenance_margin,
        potential_loss_usdt=potential_loss,
        stop_distance_pct=stop_dist,
        estimated_liquidation_price=liq_price,
        liquidation_distance_pct=liq_dist,
        safety_margin_to_liquidation_pct=safety_gap,
        matched_bracket=bracket,
        caps=caps,
        binding_constraint=binding,
        next_leverage_blocker=next_blocker_text,
        rationale=rationale,
    )
