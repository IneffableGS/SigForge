"""P0: Pilot configuration domain (isolated, no certification semantics)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import uuid4


class PilotConfigError(ValueError):
    """Invalid pilot configuration (fail-closed)."""


class PilotPhase(str, Enum):
    P0_ARCHITECTURE_READY = "p0_architecture_ready"
    P1_PAPER = "p1_paper"
    P2_DEMO = "p2_demo"
    P3_MAINNET_50 = "p3_mainnet_50"
    P4_MAINNET_200 = "p4_mainnet_200"
    HALTED = "pilot_halted"
    STOPPED = "pilot_stopped"


# Phases that can reach a real-order-capable pipeline (demo/testnet/live).
REAL_CAPABLE_PHASES: frozenset[PilotPhase] = frozenset(
    {
        PilotPhase.P2_DEMO,
        PilotPhase.P3_MAINNET_50,
        PilotPhase.P4_MAINNET_200,
    }
)


@dataclass(frozen=True)
class PilotStopConditions:
    """Explicit pilot stop conditions (duplicated nowhere in risk engine)."""

    max_daily_loss_pct: Decimal = Decimal("0.03")
    max_drawdown_pct: Decimal = Decimal("0.10")
    max_position_notional_usdt: Decimal = Decimal("60")
    max_open_positions: int = 1


@dataclass(frozen=True)
class PilotConfig:
    """Frozen pilot configuration; validation happens at construction.

    Never carries certification fields. ``run_id`` is the pilot evidence
    namespace key.
    """

    phase: PilotPhase
    symbol: str = "SOL/USDT"
    allowed_symbols: frozenset[str] = frozenset({"SOL/USDT", "BTC/USDT"})
    side: Literal["long", "short"] = "long"
    leverage: int = 1
    notional_cap_usdt: Decimal = Decimal("60")
    default_notional_usdt: Decimal = Decimal("10")
    force_open: bool = False
    auto_confirm_modes: tuple[str, ...] = ()
    capital_min_usdt: Decimal = Decimal("100")
    capital_max_usdt: Decimal = Decimal("200")
    stop_loss_pct: Decimal = Decimal("0.03")
    take_profit_pct: Decimal = Decimal("0.06")
    max_daily_loss_pct: Decimal = Decimal("0.03")
    max_drawdown_pct: Decimal = Decimal("0.10")
    max_position_pct: Decimal = Decimal("0.10")
    max_open_positions: int = 1
    evidence_namespace: str = "pilot"
    run_id: str = field(default_factory=lambda: f"pilot-{uuid4().hex[:12]}")

    def __post_init__(self) -> None:
        problems: list[str] = []
        if self.leverage != 1:
            problems.append(f"leverage={self.leverage} (must be 1)")
        if self.side not in {"long", "short"}:
            problems.append(f"side={self.side!r} (must be long|short)")
        if self.symbol not in self.allowed_symbols:
            problems.append(f"symbol={self.symbol!r} not in allowlist")
        cap = Decimal(self.notional_cap_usdt)
        if cap <= 0:
            problems.append("notional_cap_usdt must be > 0")
        if self.phase == PilotPhase.P3_MAINNET_50 and cap > Decimal("60"):
            problems.append("P3 notional cap must be <= 60 USDT")
        if self.phase == PilotPhase.P2_DEMO and cap > Decimal("60"):
            problems.append("P2 notional cap must be <= 60 USDT")
        if self.phase == PilotPhase.P4_MAINNET_200 and cap > Decimal("200"):
            problems.append("P4 notional cap must be <= 200 USDT")
        if self.force_open is not False:
            problems.append(f"force_open={self.force_open!r} (must be False)")
        if self.auto_confirm_modes:
            problems.append(
                f"auto_confirm_modes={self.auto_confirm_modes!r} (must be empty)"
            )
        if Decimal(self.capital_min_usdt) < 100:
            problems.append("capital_min_usdt must be >= 100")
        if Decimal(self.capital_max_usdt) > 200:
            problems.append("capital_max_usdt must be <= 200")
        if Decimal(self.capital_min_usdt) >= Decimal(self.capital_max_usdt):
            problems.append("capital_min_usdt must be < capital_max_usdt")
        if Decimal(self.stop_loss_pct) <= 0 or Decimal(self.take_profit_pct) <= 0:
            problems.append("stop_loss_pct and take_profit_pct must be > 0")
        if Decimal(self.max_daily_loss_pct) <= 0:
            problems.append("max_daily_loss_pct must be > 0")
        if Decimal(self.max_position_pct) <= 0:
            problems.append("max_position_pct must be > 0")
        if problems:
            raise PilotConfigError("; ".join(problems))

    @classmethod
    def for_phase(
        cls,
        phase: PilotPhase,
        **overrides: object,
    ) -> "PilotConfig":
        cap = {
            PilotPhase.P0_ARCHITECTURE_READY: "50",
            PilotPhase.P1_PAPER: "50",
            PilotPhase.P2_DEMO: "60",
            PilotPhase.P3_MAINNET_50: "60",
            PilotPhase.P4_MAINNET_200: "200",
        }.get(phase, "60")
        values: dict[str, object] = {
            "phase": phase,
            "notional_cap_usdt": Decimal(cap),
        }
        values.update(overrides)
        return cls(**values)

    def stop_conditions(self) -> PilotStopConditions:
        return PilotStopConditions(
            max_daily_loss_pct=Decimal(self.max_daily_loss_pct),
            max_drawdown_pct=Decimal(self.max_drawdown_pct),
            max_position_notional_usdt=Decimal(self.notional_cap_usdt),
            max_open_positions=self.max_open_positions,
        )

    def requires_consent(self) -> bool:
        """True when a real-order-capable phase needs explicit human consent."""
        return self.phase in REAL_CAPABLE_PHASES
