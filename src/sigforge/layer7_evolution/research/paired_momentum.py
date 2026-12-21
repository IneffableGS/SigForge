"""Construct the registered four candidate instruction sets from one closed decision."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType

from sigforge.indicators.series import DAY_MS, MINUTE_MS

from .cross_sectional_momentum import Holding, generate_targets, paired_price_frame
from .market_snapshot import ContractState, MarketHistory
from .target_instructions import TargetInstruction, daily_instructions

# One joint design. Cost stress is a ledger derivation, never a fifth Alpha run.
CASES = ("A00-LO-D1", "A02-LS-D1", "A00-LO-D2", "A02-LS-D2")


@dataclass(frozen=True)
class PairedDecision:
    decision_ms: int
    common_snapshot_sha256: str
    symbols: tuple[str, ...]
    instructions: Mapping[str, tuple[TargetInstruction, ...]]

    @property
    def authorizes_orders(self) -> bool:
        return False


def prepare_pair_decision(
    histories: Mapping[str, MarketHistory],
    states: Sequence[ContractState],
    *,
    members: Sequence[str],
    decision_ms: int,
    final_open_decision_ms: int,
    holdings: Mapping[str, Mapping[str, Holding]],
) -> PairedDecision:
    """Use each account's own visible fills, with identical pre-ranking inputs.

    The final-open clock is compiled from the experiment segment. After it,
    existing holdings retain expiry and exit rules while new risk is suppressed.
    The strict account still owns fill capacity, limits and timestamp validation.
    """
    if type(final_open_decision_ms) is not int or final_open_decision_ms % DAY_MS != MINUTE_MS:
        raise ValueError("INVALID_PAIR_FINAL_OPEN_CLOCK")
    if set(holdings) != set(CASES):
        raise ValueError("INCOMPLETE_PAIR_ACCOUNT_SET")
    frame = paired_price_frame(histories, states, members=members, decision_ms=decision_ms)
    cases = {}
    for case in CASES:
        model, variant, _delay = case.split("-")
        held = holdings[case]
        targets = generate_targets(frame, model=model, variant=variant, holdings=held)
        if targets.status not in {"OK", "UNINFORMATIVE_CROSS_SECTION"}:
            raise ValueError(f"PAIR_TARGETS_UNAVAILABLE:{case}:{targets.status}")
        instructions = daily_instructions(frame, targets, horizon_hours=168)
        # The cutoff disables positive changes in absolute exposure, including
        # add-ons. Omitted targets keep their existing positions and expiry.
        cases[case] = tuple(
            replace(order, weight=0.08 * order.weight)
            for order in instructions if order.weight == 0 or decision_ms <= final_open_decision_ms
        )
    return PairedDecision(decision_ms, frame.data_sha256, tuple(sorted(frame.values)), MappingProxyType(cases))
