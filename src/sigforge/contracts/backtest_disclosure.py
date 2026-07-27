from __future__ import annotations
from dataclasses import dataclass


@dataclass
class BacktestDisclosure:
    assumptions: list[str]
    live_gap: str
    slippage_model: str
    funding_included: bool
    partial_fill_model: str
    data_period: str
    walk_forward_passed: bool | None = None
    live_comparison_available: bool = False

    def trust_label(self) -> str:
        filled = all([self.assumptions, self.live_gap, self.slippage_model,
                      self.data_period, self.partial_fill_model])
        if filled and self.walk_forward_passed:
            return 'TRUSTED'
        if filled:
            return 'INDICATIVE'
        return 'UNVERIFIED'

