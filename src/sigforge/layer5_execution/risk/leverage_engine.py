from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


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


def evaluate_leverage(inputs: LeverageInputs) -> LeverageResult:
    if inputs.equity_usdt <= 0 or inputs.position_notional_usdt <= 0 or inputs.entry_price <= 0:
        return LeverageResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            Decimal("0"), False, ("INVALID_INPUT",),
        )

    leverage = inputs.position_notional_usdt / inputs.equity_usdt
    required_margin = inputs.position_notional_usdt / max(leverage, Decimal("1"))
    maintenance_margin = inputs.position_notional_usdt * inputs.maintenance_margin_rate

    # Long liquidation price under isolated margin:
    # liq = entry * (1 - 1/leverage + maintenance_margin_rate)
    liq_move = (Decimal("1") / leverage) - inputs.maintenance_margin_rate if leverage > 0 else Decimal("0")
    liq_price = inputs.entry_price * (Decimal("1") - max(Decimal("0"), liq_move))

    liq_buffer_pct = max(Decimal("0"), liq_move)
    stop_distance = abs(inputs.entry_price - inputs.stop_price) / inputs.entry_price

    reasons: list[str] = []
    # The stop must be outside the liquidation buffer (plus explicit buffer).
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
        effective_leverage=leverage,
        required_margin_usdt=required_margin,
        maintenance_margin_usdt=maintenance_margin,
        liquidation_price=liq_price,
        liquidation_buffer_pct=liq_buffer_pct,
        stress_loss_usdt=stress_loss,
        safe=not reasons,
        reasons=tuple(reasons),
    )
