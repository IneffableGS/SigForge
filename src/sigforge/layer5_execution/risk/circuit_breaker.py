from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CircuitBreaker:
    max_api_failures: int = 5
    api_failure_count: int = 0
    trading_halted: bool = False
    halt_reasons: list[str] = field(default_factory=list)

    def record_api_success(self) -> None:
        self.api_failure_count = 0

    def record_api_failure(self, reason: str) -> None:
        self.api_failure_count += 1
        if self.api_failure_count >= self.max_api_failures:
            self.trading_halted = True
            self.halt_reasons.append(f"API 连续失败: {reason}")

    def halt(self, reason: str) -> None:
        self.trading_halted = True
        self.halt_reasons.append(reason)

    def reset(self) -> None:
        self.api_failure_count = 0
        self.trading_halted = False
        self.halt_reasons.clear()

    def should_escalate(self) -> bool:
        # Advisory: True when the venue-API failure guard has tripped. Ops plane
        # reads this to request a Safety HALT via the single auto:ops boundary;
        # CircuitBreaker itself stays Safety-free.
        return self.trading_halted
