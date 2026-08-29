"""Independent verifier framework (runner-external recompute, field delta).

The verifier must never trust the producer's in-memory result: it recomputes
from independent inputs and compares field-by-field, reporting ``problems``.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence


def field_delta(runner_value: Any, verifier_value: Any, *, tol: float = 1e-9) -> float:
    if runner_value is None and verifier_value is None:
        return 0.0
    if runner_value is None or verifier_value is None:
        return math.inf
    return abs(float(runner_value) - float(verifier_value))


def compare_records(
    runner: dict[str, Any],
    verifier: dict[str, Any],
    keys: Sequence[str],
    *,
    tol: float = 1e-9,
) -> list[str]:
    """Return problem strings for keys whose field delta exceeds tolerance."""
    problems: list[str] = []
    for key in keys:
        if key not in runner or key not in verifier:
            problems.append(f"{key}: missing in one side")
            continue
        d = field_delta(runner[key], verifier[key], tol=tol)
        if d > tol:
            problems.append(f"{key}: delta={d} (runner={runner[key]} verifier={verifier[key]})")
    return problems


def run_independent(
    producer: Callable[[], dict[str, Any]],
    verify: Callable[[], dict[str, Any]],
    keys: Sequence[str],
    *,
    tol: float = 1e-9,
) -> dict[str, Any]:
    """Run both sides independently and compare field-by-field."""
    runner = producer()
    verifier = verify()
    problems = compare_records(runner, verifier, keys, tol=tol)
    return {
        "problems": problems,
        "verdict": "PASS" if not problems else "FAIL",
    }
