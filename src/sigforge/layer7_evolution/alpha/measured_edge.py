"""P0-A: resolve a REAL measured edge from OOS validation evidence.

The only certified source of ``expected_edge_bps`` in the production chain:
the mean of the aligned forward returns (ADR-0506 ``window_returns``) that the
H1/H07 OOS gate actually judged, converted to basis points. IC / forecast
accuracy / confidence / factor score are NEVER used as edge.

Every missing or degraded input fails closed by returning ``None``:
  - no record / unreadable ledger        -> None
  - measurement_source != "measured"     -> None (injected evidence rejected)
  - hypothesis mismatch                  -> None
  - window_returns missing / non-finite  -> None
  - window_returns_source missing        -> None (provenance incomplete)
  - insufficient OOS samples             -> None
  - stale evidence (older than max_age)  -> None
  - edge below min_edge_bps              -> None
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

EDGE_DERIVATION = "oos_window_returns_mean_v0.1"
EDGE_SOURCE = "alpha_validation"


@dataclass(frozen=True)
class MeasuredEdge:
    """One certified measured edge with full provenance (read-only)."""

    edge_bps: float
    hypothesis_id: str
    source: str
    derivation: str
    sample_n: int
    mean_return_pct: float
    validation_timestamp: str
    window_returns_source: str
    min_edge_bps: float
    provenance: dict[str, Any]
    direction: str | None = None
    horizon: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_bps": self.edge_bps,
            "hypothesis_id": self.hypothesis_id,
            "source": self.source,
            "derivation": self.derivation,
            "sample_n": self.sample_n,
            "mean_return_pct": self.mean_return_pct,
            "validation_timestamp": self.validation_timestamp,
            "window_returns_source": self.window_returns_source,
            "min_edge_bps": self.min_edge_bps,
            "provenance": dict(self.provenance),
            "direction": self.direction,
            "horizon": self.horizon,
        }


def _window_returns(record: dict[str, Any]) -> list[float] | None:
    raw = record.get("window_returns")
    if not isinstance(raw, list) or not raw:
        return None
    out: list[float] = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        out.append(number)
    return out


def resolve_measured_edge(
    record: dict[str, Any] | None,
    *,
    hypothesis_id: str,
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
    min_samples: int = 10,
    max_age_days: int = 30,
    require_direction: bool = False,
    require_horizon: bool = False,
) -> MeasuredEdge | None:
    """Resolve a certified measured edge from one alpha_validation record.

    Fail-closed: returns ``None`` (with no side effects) for any missing or
    degraded input. Edge = mean(window_returns) * 10000 bps.
    """
    if not record:
        return None
    if record.get("measurement_source") != "measured":
        return None
    if record.get("hypothesis_id") != hypothesis_id:
        return None

    returns = _window_returns(record)
    if returns is None:
        return None
    source = record.get("window_returns_source")
    if not isinstance(source, str) or not source.strip():
        return None
    try:
        sample_n = int(record.get("sample_n") or 0)
    except (TypeError, ValueError):
        sample_n = 0
    if sample_n < min_samples or len(returns) < min_samples:
        return None

    timestamp = record.get("timestamp")
    if not isinstance(timestamp, str) or not timestamp.strip():
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - parsed
    if age.total_seconds() > float(max_age_days) * 86400.0:
        return None

    direction = record.get("direction")
    if require_direction and direction not in {"long", "short"}:
        return None

    horizon = record.get("horizon")
    if require_horizon:
        if isinstance(horizon, bool) or not isinstance(horizon, (int, float)):
            return None
        horizon = int(horizon)
        if horizon <= 0:
            return None
    elif horizon is not None and not isinstance(horizon, bool):
        try:
            horizon = int(horizon)
        except (TypeError, ValueError):
            horizon = None

    mean_return = sum(returns) / len(returns)
    edge_bps = mean_return * 10000.0
    if (
        not math.isfinite(edge_bps)
        or edge_bps <= 0.0
        or edge_bps < float(min_edge_bps)
    ):
        return None

    return MeasuredEdge(
        edge_bps=round(edge_bps, 4),
        hypothesis_id=hypothesis_id,
        source=EDGE_SOURCE,
        derivation=EDGE_DERIVATION,
        sample_n=sample_n,
        mean_return_pct=round(mean_return * 100.0, 6),
        validation_timestamp=timestamp,
        window_returns_source=source,
        min_edge_bps=float(min_edge_bps),
        provenance={
            "record_kind": "alpha_validation",
            "measurement_source": "measured",
            "window_returns_count": len(returns),
            "window_returns_source": source,
            "validation_timestamp": timestamp,
            "derivation": EDGE_DERIVATION,
        },
        direction=str(direction) if direction in {"long", "short"} else None,
        horizon=horizon if isinstance(horizon, int) else None,
    )


def load_latest_measured_validation(
    eval_ledger: Any,
    hypothesis_id: str,
) -> dict[str, Any] | None:
    """Latest measured alpha_validation for a hypothesis (fail-closed).

    Enriches the payload with evidence trace/created-at provenance so the
    resolved edge is auditable back to the exact ledger row.
    """
    try:
        rows = eval_ledger.by_kind("alpha_validation") or []
    except Exception:  # noqa: BLE001 - fail-closed on ledger errors
        return None
    candidates: list[dict[str, Any]] = []
    for row in rows:
        payload = row.get("payload") or {}
        if (
            payload.get("measurement_source") == "measured"
            and payload.get("hypothesis_id") == hypothesis_id
        ):
            candidates.append(row)
    if not candidates:
        return None

    def _ts(row: dict[str, Any]) -> str:
        payload = row.get("payload") or {}
        return str(payload.get("timestamp") or row.get("created_at") or "")

    latest = max(candidates, key=_ts)
    payload = dict(latest.get("payload") or {})
    payload["_evidence_trace_id"] = latest.get("trace_id")
    payload["_evidence_created_at"] = latest.get("created_at")
    return payload
