"""Decision-time snapshot input identity (deterministic, canonical; truth invariant T6).

``snapshot_input_hash`` hashes the semantic decision inputs actually consumed
at decision creation (symbol/timeframe/market snapshot payloads). Runtime-only
metadata (``captured_at``, derived ``metadata``) is excluded so the identity is
deterministic and reproducible from the same real inputs.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sigforge.core.canonical_json import canonical_json


def snapshot_input_hash(snapshot: Any) -> str | None:
    """sha256 over canonical decision-input fields; None when no snapshot."""
    if snapshot is None:
        return None
    try:
        payload = snapshot.model_dump(
            mode="json", exclude={"metadata", "captured_at"}
        )
    except Exception:  # noqa: BLE001 - non-pydantic snapshot degrades to None
        return None
    return hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()
