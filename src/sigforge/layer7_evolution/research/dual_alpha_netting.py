"""Research-only net instruction and fill attribution in exact venue quantity steps."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from .planned_risk import Exposure, RiskBudget, limit_breach

BOOKS = ("CS", "INTRA")


@dataclass(frozen=True)
class NetInstruction:
    """Signed quantity steps and a virtual transfer from INTRA to CS."""

    internal_to_cs: int
    external_cs: int
    external_intra: int

    @property
    def external_steps(self) -> int:
        return self.external_cs + self.external_intra


def plan_net_instruction(
    *, targets: Mapping[str, int], virtual: Mapping[str, int], outstanding: Mapping[str, int],
    actual_steps: int, outstanding_steps: int,
) -> NetInstruction:
    """Subtract outstanding orders before offsetting the still-unfilled book targets."""
    for amounts in (targets, virtual, outstanding):
        if set(amounts) != set(BOOKS) or any(type(v) is not int for v in amounts.values()):
            raise ValueError("INVALID_BOOK_QUANTITY_STEPS")
    if type(actual_steps) is not int or type(outstanding_steps) is not int:
        raise ValueError("INVALID_ACCOUNT_QUANTITY_STEPS")
    if sum(virtual.values()) != actual_steps or sum(outstanding.values()) != outstanding_steps:
        raise ValueError("UNRECONCILED_ACCOUNT")
    if outstanding["CS"] * outstanding["INTRA"] < 0:
        raise ValueError("OPPOSING_EXTERNAL_RESERVATIONS")
    cs, intra = (targets[book] - virtual[book] - outstanding[book] for book in BOOKS)
    crossing = (min(abs(cs), abs(intra)) * (1 if cs > 0 else -1)) if cs * intra < 0 else 0
    net = NetInstruction(crossing, cs - crossing, intra + crossing)
    if net.external_steps * outstanding_steps < 0:
        raise ValueError("CANCEL_OPPOSITE_OUTSTANDING_FIRST")
    return net


def allocate_external_fill(plan: NetInstruction, *, filled_steps: int, previous_steps: int = 0) -> dict[str, int]:
    """Split a new fill using cumulative proportional rounding and a fixed tie rule."""
    total = plan.external_steps
    if (type(filled_steps) is not int or type(previous_steps) is not int
            or plan.external_cs * plan.external_intra < 0 or filled_steps * total < 0
            or previous_steps * total < 0 or abs(filled_steps + previous_steps) > abs(total)):
        raise ValueError("INVALID_EXTERNAL_FILL")
    if total == 0:
        return dict.fromkeys(BOOKS, 0)
    denom = abs(total)
    share = abs(plan.external_cs)

    def cs_at(steps: int) -> int:
        return (2 * abs(steps) * share + denom) // (2 * denom)

    cs = (cs_at(filled_steps + previous_steps) - cs_at(previous_steps)) * (1 if total > 0 else -1)
    return {"CS": cs, "INTRA": filled_steps - cs}


def split_fill_cost(cost: Decimal, allocation: Mapping[str, int]) -> dict[str, Decimal]:
    """Split a verified external fee or slippage. Decimal remainder goes to INTRA."""
    if (not isinstance(cost, Decimal) or not cost.is_finite() or cost < 0 or set(allocation) != set(BOOKS)
            or any(type(v) is not int for v in allocation.values())
            or allocation["CS"] * allocation["INTRA"] < 0):
        raise ValueError("INVALID_FILL_COST")
    total = abs(sum(allocation.values()))
    if not total and cost:
        raise ValueError("COST_WITHOUT_EXTERNAL_FILL")
    cs = cost * abs(allocation["CS"]) / total if total else Decimal(0)
    return {"CS": cs, "INTRA": cost - cs}


def allocate_settled_funding(
    cashflow: Decimal, *, virtual_steps: Mapping[str, int], actual_steps: int,
) -> dict[str, Decimal]:
    """Book only external funding on the pre-settlement net position.

    Opposite virtual quantities first offset. Only books contributing to
    the externally held direction bear funding. No fictitious external
    receipt is created for an internally offset position.
    """
    if (set(virtual_steps) != set(BOOKS) or any(type(q) is not int for q in virtual_steps.values())
            or type(actual_steps) is not int or sum(virtual_steps.values()) != actual_steps
            or not isinstance(cashflow, Decimal) or not cashflow.is_finite()):
        raise ValueError("UNRECONCILED_FUNDING_POSITION")
    if not actual_steps:
        if cashflow:
            raise ValueError("FUNDING_WITHOUT_EXTERNAL_POSITION")
        return dict.fromkeys(BOOKS, Decimal(0))
    sizes = {k: abs(q) if q * actual_steps > 0 else 0 for k, q in virtual_steps.items()}
    cs = cashflow * sizes["CS"] / sum(sizes.values())
    return {"CS": cs, "INTRA": cashflow - cs}

def joint_virtual_budget(
    current: Sequence[Exposure], pending: Sequence[Exposure], *, account_quantities: Mapping[str, Decimal],
    budget: RiskBudget, equity: float, free_cash: float,
) -> str | None:
    """Reconcile current positions before reserving joint and per-book limits.

    Virtual gross loss and reservations are conservative even when an external
    position nets to zero. Existing exit handling stays outside this guard.
    """
    import math
    from collections import defaultdict

    if (not budget.split_sleeves or not math.isfinite(equity) or not equity > 0
            or not math.isfinite(free_cash) or free_cash < 0
            or any(not isinstance(q, Decimal) or not q.is_finite() for q in account_quantities.values())):
        raise ValueError("INVALID_JOINT_BUDGET_INPUT")
    net: dict[str, Decimal] = defaultdict(Decimal)
    for lot in current:
        net[lot.symbol] += Decimal(str(lot.quantity))
    expected = {s: q for s, q in account_quantities.items() if q}
    if {s: q for s, q in net.items() if q} != expected:
        return "UNRECONCILED_VIRTUAL_EXPOSURE"
    lots = (*current, *pending)
    if (len({x.symbol for x in lots}) > budget.max_positions
            or len({x.symbol for x in lots if x.book == "INTRA"}) > budget.max_intra):
        return "JOINT_POSITION_LIMIT"
    return limit_breach(lots, budget, equity=equity, cash=free_cash)
