"""C4 — DB truth map: DB → environment classification (read-only, deterministic)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

# Production DB prefixes (verified against src/persistence + running configs).
PRODUCTION_PREFIXES = (
    "sigforge.db",
    "submission_ledger.db",
    "sigforge_decision_ledger.db",
    "sigforge_evaluation.db",
    "sigforge_events.db",
    "sigforge_forecasts.db",
    "sigforge_market_cache.db",
    "sigforge_signals.db",
    "alpha_lifecycle.db",
    "factor_panel.db",
    "ohlcv_history.db",
)


def classify_db(path: Path) -> dict[str, str]:
    name = path.name
    if name.startswith("_test") or "test" in name.lower():
        return {"path": path.as_posix(), "name": name, "environment": "test", "owner": "tests"}
    if any(name.startswith(p) for p in PRODUCTION_PREFIXES):
        return {"path": path.as_posix(), "name": name, "environment": "production", "owner": "production"}
    if "phase" in name:
        return {"path": path.as_posix(), "name": name, "environment": "historical", "owner": "research"}
    return {"path": path.as_posix(), "name": name, "environment": "other", "owner": "unknown"}


def db_truth_map(data_dir: Path) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for path in sorted(data_dir.glob("*.db")):
        entries.append(classify_db(path))
    return entries
