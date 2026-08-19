from __future__ import annotations

from typing import Protocol

from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal


class AlphaProvider(Protocol):
    def __call__(
        self,
        symbol: str,
        horizon: int,
        regime: str,
    ) -> list[AlphaSignal]: ...
