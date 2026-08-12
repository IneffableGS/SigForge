"""Shared canonical JSON serialization (D-series structural unification).

Byte-identical to the former per-module ``_canonical_json`` helpers: stable,
sorted, compact, non-ASCII-preserving JSON with ``str`` fallback.
"""

from __future__ import annotations

import json
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
