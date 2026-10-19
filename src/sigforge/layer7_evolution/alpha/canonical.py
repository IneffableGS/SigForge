# src/sigforge/layer7_evolution/alpha/canonical.py
"""Canonical evaluation layer (ADR-EP1 #2 / AD-2).

Direction normalization does NOT modify the original IC. It produces a
canonical view (normalized_IC) on which the Gate judges uniformly; the
original IC evidence is preserved alongside for Alpha Memory, so the memory
can always answer both "what was judged" and "what was the raw evidence".
"""
from __future__ import annotations

import hashlib
import json

from typing import Literal

Direction = Literal["long", "short", "neutral", "both"]
VALID_DIRECTIONS = frozenset({"long", "short", "neutral", "both"})


def content_hash(payload: dict) -> str:
    """Deterministic content hash: canonical JSON -> sha256[:16].

    Single home for the canonical-json + sha256(...).hexdigest()[:16]
    idiom shared by directive hashing, input digests and dedup claim keys.
    """
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def regimes_overlap(a: str, b: str) -> bool:
    """Regime overlap: equal, or either side is the wildcard "all"."""
    return a == b or a == "all" or b == "all"


def canonical_ic_value(ic: float, expected_direction: Direction) -> float:
    """Map one IC value into the canonical domain by expected_direction.

    - long: unchanged
    - short: negated (strong negative IC becomes strong positive evidence)
    - neutral: unchanged
    - both: unchanged (MOM-1 / HG-MOM-1-IC-FALSIFIABILITY: the signal carries
      its own long/short direction per observation, so the raw directional IC
      is already canonical; no hypothesis-level sign normalization is applied)

    Only ``short`` carries a sign transformation. ``long`` / ``neutral`` /
    ``both`` are identity mappings, so adding ``both`` changes no existing
    value's normalization.
    """
    if expected_direction not in VALID_DIRECTIONS:
        raise ValueError(f"invalid expected_direction: {expected_direction!r}")
    if expected_direction == "short":
        return -ic
    return ic


def canonicalize_ic_series(
    ics: list[float],
    expected_direction: Direction,
) -> list[float]:
    """Canonical view of an IC series. Original list is not mutated."""
    if expected_direction not in VALID_DIRECTIONS:
        raise ValueError(f"invalid expected_direction: {expected_direction!r}")
    return [canonical_ic_value(x, expected_direction) for x in ics]
