"""Advisory eligibility: initial source set is EMPTY; paper-only defaults."""

from __future__ import annotations

import json
from pathlib import Path

# Binding constraint: the initial advisory source set is EMPTY. Adding any
# artifact requires an independent Human Gate; this plan adds none.
ADVISORY_ELIGIBLE_ARTIFACTS: frozenset[str] = frozenset()


def is_advisory_eligible(analysis_id: str) -> bool:
    return analysis_id in ADVISORY_ELIGIBLE_ARTIFACTS


def load_advisory_defaults(path: str | Path | None = None) -> dict:
    if path is None:
        path = Path(__file__).resolve().parents[3] / "config" / "research" / (
            "advisory_defaults.json"
        )
    return json.loads(Path(path).read_text(encoding="utf-8"))
