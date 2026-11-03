"""Canonical V3 regime version binding (DecisionProvenance, truth invariant T6).

Format: ``v3:<schema_version>:<sha256(canonical_json({k2, k3}))>``.

- schema version is pinned to the RegimeEngineV3 assessment version (state_v2).
- params fingerprint uses only the canonical effective k2/k3 (never pip freeze
  or other non-canonical inputs); deterministic and parameter-sensitive.
- missing/undeterminable params fail closed (raise / None), never fabricated.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sigforge.core.canonical_json import canonical_json

_REGIME_ENGINE = "v3"
_REGIME_SCHEMA_VERSION = "state_v2"


def build_regime_version(*, k2: float, k3: float) -> str:
    """Canonical regime version string for a V3 assessment with params k2/k3."""
    fp = hashlib.sha256(
        canonical_json({"k2": float(k2), "k3": float(k3)}).encode("utf-8")
    ).hexdigest()
    return f"{_REGIME_ENGINE}:{_REGIME_SCHEMA_VERSION}:{fp}"


def regime_version_from_settings(settings: Any) -> str | None:
    """Derive the canonical regime version from effective forecast settings.

    Returns None when settings/params are unavailable (fail-closed; the caller
    must keep the provenance field missing rather than fabricate a version).
    """
    try:
        forecast = getattr(settings, "forecast", None)
        if forecast is None:
            return None
        k2 = getattr(forecast, "regime_k2", None)
        k3 = getattr(forecast, "regime_k3", None)
        if k2 is None or k3 is None:
            return None
        return build_regime_version(k2=k2, k3=k3)
    except Exception:  # noqa: BLE001 - fail closed, never fabricate
        return None
