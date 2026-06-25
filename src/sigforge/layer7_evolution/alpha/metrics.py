from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.signal_store import SignalStore

ALPHA_KINDS = (
    "research_alpha",
    "signal_alpha",
    "paper_alpha",
    "live_alpha",
    "execution_gap",
)


@dataclass
class LayerMetrics:
    kind: str
    count: int = 0
    mean_alpha_bps: float | None = None
    latest_created_at: str | None = None
    rejected_count: int = 0


@dataclass
class SignalHitRate:
    total_evaluated: int = 0
    correct: int = 0
    hit_rate: float = 0.0


@dataclass
class AlphaMetrics:
    layers: dict[str, LayerMetrics] = field(default_factory=dict)
    signal_hit_rate: SignalHitRate | None = None


def aggregate_from_ledger(
    ledger: EvaluationLedger,
) -> tuple[dict[str, LayerMetrics], list[dict]]:
    """Aggregate per-kind counts, mean alpha_bps, and recent signal_alpha rejections."""
    placeholders = ",".join("?" * len(ALPHA_KINDS))
    query = f"""
        SELECT kind, payload, created_at
        FROM evaluation_entries
        WHERE kind IN ({placeholders})
        ORDER BY created_at ASC
    """
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(query, ALPHA_KINDS).fetchall()

    layers = {kind: LayerMetrics(kind=kind) for kind in ALPHA_KINDS}
    alpha_values: dict[str, list[float]] = {kind: [] for kind in ALPHA_KINDS}
    rejections: list[dict] = []

    for kind, payload_json, created_at in rows:
        payload = json.loads(payload_json)
        layer = layers[kind]
        layer.count += 1
        layer.latest_created_at = created_at
        if "alpha_bps" in payload:
            alpha_values[kind].append(float(payload["alpha_bps"]))
        if kind == "signal_alpha" and payload.get("status") == "rejected":
            layer.rejected_count += 1
            rejections.append(
                {
                    "created_at": created_at,
                    "reason": payload.get("reason", ""),
                    "payload": payload,
                }
            )

    for kind in ALPHA_KINDS:
        values = alpha_values[kind]
        if values:
            layers[kind].mean_alpha_bps = sum(values) / len(values)

    rejections.sort(key=lambda row: row["created_at"], reverse=True)
    return layers, rejections[:5]


def aggregate_signal_hit_rate(store: SignalStore | None) -> SignalHitRate | None:
    if store is None:
        return None
    summary = store.accuracy_summary()
    total = int(summary["total_evaluated"])
    correct = int(summary["correct"])
    return SignalHitRate(
        total_evaluated=total,
        correct=correct,
        hit_rate=float(summary["accuracy"]) if total else 0.0,
    )


def build_alpha_metrics(
    *,
    ledger: EvaluationLedger,
    signal_store: SignalStore | None = None,
) -> AlphaMetrics:
    layers, _ = aggregate_from_ledger(ledger)
    return AlphaMetrics(
        layers=layers,
        signal_hit_rate=aggregate_signal_hit_rate(signal_store),
    )
