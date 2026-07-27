"""Serializable RiskSnapshot (Phase 3B)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


def _d(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


@dataclass
class RiskSnapshot:
    """Unified risk snapshot — sole Risk Plane state blob for Phase 3B."""

    timestamp: str
    equity_usdt: Decimal
    balance_usdt: Decimal
    realized_pnl_usdt: Decimal  # lifetime / ledger total if available
    unrealized_pnl_usdt: Decimal
    realized_pnl_day_usdt: Decimal
    margin_used_usdt: Decimal | None
    margin_available_usdt: Decimal | None
    exposure: dict[str, str]  # symbol → signed venue size as str
    notional_exposure_usdt: Decimal
    daily_pnl_usdt: Decimal
    daily_pnl_pct: Decimal
    day_start_equity_usdt: Decimal
    peak_equity_usdt: Decimal
    drawdown_pct: Decimal
    trusted: bool
    degraded: bool
    mode: str
    sources: dict[str, str] = field(default_factory=dict)
    position_summary: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None
    schema_version: str = "1"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "timestamp": self.timestamp,
            "equity_usdt": str(self.equity_usdt),
            "balance_usdt": str(self.balance_usdt),
            "realized_pnl_usdt": str(self.realized_pnl_usdt),
            "unrealized_pnl_usdt": str(self.unrealized_pnl_usdt),
            "realized_pnl_day_usdt": str(self.realized_pnl_day_usdt),
            "margin_used_usdt": (
                str(self.margin_used_usdt) if self.margin_used_usdt is not None else None
            ),
            "margin_available_usdt": (
                str(self.margin_available_usdt)
                if self.margin_available_usdt is not None
                else None
            ),
            "exposure": dict(self.exposure),
            "notional_exposure_usdt": str(self.notional_exposure_usdt),
            "daily_pnl_usdt": str(self.daily_pnl_usdt),
            "daily_pnl_pct": str(self.daily_pnl_pct),
            "day_start_equity_usdt": str(self.day_start_equity_usdt),
            "peak_equity_usdt": str(self.peak_equity_usdt),
            "drawdown_pct": str(self.drawdown_pct),
            "trusted": self.trusted,
            "degraded": self.degraded,
            "mode": self.mode,
            "sources": dict(self.sources),
            "position_summary": list(self.position_summary),
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RiskSnapshot:
        return cls(
            timestamp=str(data.get("timestamp", "")),
            equity_usdt=_d(data.get("equity_usdt")),
            balance_usdt=_d(data.get("balance_usdt")),
            realized_pnl_usdt=_d(data.get("realized_pnl_usdt")),
            unrealized_pnl_usdt=_d(data.get("unrealized_pnl_usdt")),
            realized_pnl_day_usdt=_d(data.get("realized_pnl_day_usdt")),
            margin_used_usdt=(
                _d(data["margin_used_usdt"])
                if data.get("margin_used_usdt") is not None
                else None
            ),
            margin_available_usdt=(
                _d(data["margin_available_usdt"])
                if data.get("margin_available_usdt") is not None
                else None
            ),
            exposure={str(k): str(v) for k, v in (data.get("exposure") or {}).items()},
            notional_exposure_usdt=_d(data.get("notional_exposure_usdt")),
            daily_pnl_usdt=_d(data.get("daily_pnl_usdt")),
            daily_pnl_pct=_d(data.get("daily_pnl_pct")),
            day_start_equity_usdt=_d(data.get("day_start_equity_usdt")),
            peak_equity_usdt=_d(data.get("peak_equity_usdt")),
            drawdown_pct=_d(data.get("drawdown_pct")),
            trusted=bool(data.get("trusted", False)),
            degraded=bool(data.get("degraded", True)),
            mode=str(data.get("mode", "")),
            sources={str(k): str(v) for k, v in (data.get("sources") or {}).items()},
            position_summary=list(data.get("position_summary") or []),
            error=data.get("error"),
            schema_version=str(data.get("schema_version", "1")),
        )
