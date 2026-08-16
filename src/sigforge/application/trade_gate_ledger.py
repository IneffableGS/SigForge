from __future__ import annotations

from typing import Any


def record_gate_ledger(
    ledger: Any | None,
    *,
    correlation_id: str,
    gate: str,
    verdict: dict[str, Any],
) -> None:
    """Append a production gate verdict to the decision ledger.

    No-op when the ledger is unavailable. Ledger failures must never block
    trading, matching the existing projection semantics.
    """

    if ledger is None:
        return
    try:
        ledger.append(
            correlation_id=correlation_id,
            stage=gate,
            payload=dict(verdict),
        )
    except Exception:
        # Ledger projection is observational and must never break trading.
        return

