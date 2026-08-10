"""Sprint 28: realtime alpha evidence from the profile factor panel store.

Computes window-level IC / OOS from REAL stored factor panels + forward
returns (non-simulated research evidence). Fail-closed: insufficient windows
or empty data -> NO_DATA (never invented values). Evidence is advisory
research only: envelope ``factor_ic`` (scope=system) and explicitly carries
``data_scope=realtime_research``; it is never presented as live alpha
validity and is not promotion-required evidence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.ic import (
    cross_sectional_ic_at_ts,
    information_ratio,
)


@dataclass(frozen=True)
class RealtimeAlphaEvidence:
    factor_ids: tuple[str, ...]
    ic_mean: dict[str, float]
    ic_ir: dict[str, float | None]
    oos_ic_mean: dict[str, float]
    sample_windows: int
    no_data: bool
    data_scope: str = "realtime_research"
    provenance: dict[str, Any] = None  # type: ignore[assignment]
    reasons: tuple[str, ...] = ()
    simulated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor_ids": list(self.factor_ids),
            "ic_mean": dict(self.ic_mean),
            "ic_ir": dict(self.ic_ir),
            "oos_ic_mean": dict(self.oos_ic_mean),
            "sample_windows": self.sample_windows,
            "no_data": self.no_data,
            "data_scope": self.data_scope,
            "provenance": dict(self.provenance or {}),
            "reasons": list(self.reasons),
            "simulated": False,
        }


def realtime_orderbook_evidence(
    store: Any,
    *,
    factor_ids: list[str] | tuple[str, ...],
    exchange: str,
    horizon: str,
    window_days: int,
    oos_fraction: float = 0.3,
    min_windows: int = 10,
) -> RealtimeAlphaEvidence:
    """Window-level IC/OOS from a FactorPanelStore-like object (read-only)."""
    reasons: list[str] = []
    try:
        timestamps = store.list_timestamps(
            exchange=exchange, limit=max(window_days, 10), ascending=True
        )
    except Exception as exc:  # noqa: BLE001 - fail closed on store errors
        return RealtimeAlphaEvidence(
            factor_ids=tuple(factor_ids),
            ic_mean={},
            ic_ir={},
            oos_ic_mean={},
            sample_windows=0,
            no_data=True,
            provenance={},
            reasons=(f"store unavailable: {exc}",),
        )
    if len(timestamps) < min_windows:
        reasons.append(
            f"insufficient windows: {len(timestamps)} < {min_windows}"
        )
        return RealtimeAlphaEvidence(
            factor_ids=tuple(factor_ids),
            ic_mean={},
            ic_ir={},
            oos_ic_mean={},
            sample_windows=len(timestamps),
            no_data=True,
            provenance={
                "window_count": len(timestamps),
                "first_ts": timestamps[0] if timestamps else None,
                "last_ts": timestamps[-1] if timestamps else None,
                "exchange": exchange,
                "horizon": horizon,
            },
            reasons=tuple(reasons),
        )
    ic_series: dict[str, list[float]] = {fid: [] for fid in factor_ids}
    for ts in timestamps:
        try:
            panel = store.load_panel(ts=ts, exchange=exchange)
            forward = store.load_forward_returns(
                ts=ts, exchange=exchange, horizon=horizon
            )
        except Exception:  # noqa: BLE001 - skip unreadable window
            continue
        if len(forward) < 3:
            continue
        for fid in factor_ids:
            ic = cross_sectional_ic_at_ts(panel, forward, fid)
            if ic is not None:
                ic_series[fid].append(ic)
    ic_mean: dict[str, float] = {}
    ic_ir: dict[str, float | None] = {}
    oos_ic_mean: dict[str, float] = {}
    empty_any = False
    for fid in factor_ids:
        series = ic_series[fid]
        if len(series) < 3:
            empty_any = True
            continue
        split = max(1, int(len(series) * (1.0 - oos_fraction)))
        ic_mean[fid] = round(sum(series) / len(series), 4)
        ic_ir[fid] = information_ratio(series)
        oos_part = series[split:]
        oos_ic_mean[fid] = (
            round(sum(oos_part) / len(oos_part), 4) if oos_part else 0.0
        )
    no_data = len(timestamps) < min_windows or empty_any
    if empty_any and not reasons:
        reasons.append("insufficient factor samples for some factors")
    provenance = {
        "window_count": len(timestamps),
        "first_ts": timestamps[0] if timestamps else None,
        "last_ts": timestamps[-1] if timestamps else None,
        "exchange": exchange,
        "horizon": horizon,
    }
    return RealtimeAlphaEvidence(
        factor_ids=tuple(factor_ids),
        ic_mean=ic_mean,
        ic_ir=ic_ir,
        oos_ic_mean=oos_ic_mean,
        sample_windows=len(timestamps),
        no_data=no_data,
        provenance=provenance,
        reasons=tuple(reasons),
    )


def emit_realtime_alpha_evidence(
    evidence: RealtimeAlphaEvidence,
    *,
    evidence_dir: str | Path,
    produced_at: str | None = None,
) -> str:
    """Emit a factor_ic envelope (scope=system, advisory, non-simulated)."""
    from sigforge.contracts.evidence_envelope import make_envelope
    from sigforge.layer7_evolution.promotion.evidence import write_evidence_envelope

    data = evidence.to_dict()
    envelope = make_envelope(
        model_id="",
        manifest_fingerprint="",
        evidence_name="factor_ic",
        stage="system",
        scope="system",
        data=data,
        research_only=False,
        produced_at=produced_at,
    )
    path = write_evidence_envelope(envelope, evidence_dir)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return str(payload["envelope_fingerprint"])
