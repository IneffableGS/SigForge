"""Three-clock feature/label temporal causality and split isolation contract.

Enforces three distinct timestamps on research ML training/evaluation records:

    feature_available_ts_ms <= decision_ts_ms < label_realized_ts_ms

and validates train/test isolation against pre-test label overlap and
post-test embargo breaches without importing layer* or application modules.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import accumulate
from typing import Any


class FeatureLabelTimeViolationCode(StrEnum):
    """Violation codes for feature/label temporal causality and split hygiene."""

    INVALID_TIMESTAMP = "INVALID_TIMESTAMP"
    LOOKAHEAD_FEATURE = "LOOKAHEAD_FEATURE"
    NON_CAUSAL_LABEL = "NON_CAUSAL_LABEL"
    PRE_TEST_LABEL_OVERLAP = "PRE_TEST_LABEL_OVERLAP"
    POST_TEST_EMBARGO_BREACH = "POST_TEST_EMBARGO_BREACH"


@dataclass(frozen=True)
class FeatureLabelTimeRecord:
    """Three-clock temporal envelope for a single ML feature/label row."""

    feature_available_ts_ms: int
    decision_ts_ms: int
    label_realized_ts_ms: int
    record_id: str | None = None


@dataclass(frozen=True)
class FeatureLabelTimeValidation:
    """Deterministic result of validating feature/label temporal hygiene."""

    valid: bool
    checked_records: int
    violations: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "checked_records": self.checked_records,
            "violations": [dict(v) for v in self.violations],
        }


def _record_violations(records: Sequence[FeatureLabelTimeRecord], *, split: str) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        clocks = (rec.feature_available_ts_ms, rec.decision_ts_ms, rec.label_realized_ts_ms)
        if any(type(value) is not int for value in clocks):
            violations.append(
                {
                    "code": str(FeatureLabelTimeViolationCode.INVALID_TIMESTAMP),
                    "split": split,
                    "index": idx,
                    "record_id": rec.record_id,
                }
            )
            continue
        if rec.feature_available_ts_ms > rec.decision_ts_ms:
            violations.append(
                {
                    "code": str(FeatureLabelTimeViolationCode.LOOKAHEAD_FEATURE),
                    "split": split,
                    "index": idx,
                    "record_id": rec.record_id,
                    "feature_available_ts_ms": rec.feature_available_ts_ms,
                    "decision_ts_ms": rec.decision_ts_ms,
                }
            )
        if rec.label_realized_ts_ms <= rec.decision_ts_ms:
            violations.append(
                {
                    "code": str(FeatureLabelTimeViolationCode.NON_CAUSAL_LABEL),
                    "split": split,
                    "index": idx,
                    "record_id": rec.record_id,
                    "decision_ts_ms": rec.decision_ts_ms,
                    "label_realized_ts_ms": rec.label_realized_ts_ms,
                }
            )
    return violations


def validate_feature_label_times(
    records: Sequence[FeatureLabelTimeRecord],
) -> FeatureLabelTimeValidation:
    """Validate single-record causality across ``feature_available``, ``decision``, and ``label_realized``."""
    violations = _record_violations(records, split="all")
    return FeatureLabelTimeValidation(
        valid=not violations,
        checked_records=len(records),
        violations=tuple(violations),
    )


def validate_train_test_time_isolation(
    train_records: Sequence[FeatureLabelTimeRecord],
    test_records: Sequence[FeatureLabelTimeRecord],
    *,
    embargo_ms: int = 0,
) -> FeatureLabelTimeValidation:
    """Check half-open [decision, label) intervals, including disjoint test blocks.

    Training labels must finish by the next test decision. Training features
    must be available no earlier than every prior test label plus embargo.
    """
    if type(embargo_ms) is not int or embargo_ms < 0:
        raise ValueError("embargo_ms must be an integer >= 0")

    violations = _record_violations(train_records, split="train")
    violations.extend(_record_violations(test_records, split="test"))

    if train_records and test_records and not violations:
        ordered = sorted((rec.decision_ts_ms, rec.label_realized_ts_ms) for rec in test_records)
        starts = [start for start, _ in ordered]
        # A later decision may resolve sooner than an earlier one.
        latest_labels = list(accumulate((end for _, end in ordered), max))
        for idx, rec in enumerate(train_records):
            pos = bisect_right(starts, rec.decision_ts_ms)
            if pos < len(starts) and rec.label_realized_ts_ms > starts[pos]:
                violations.append(
                    {
                        "code": str(FeatureLabelTimeViolationCode.PRE_TEST_LABEL_OVERLAP),
                        "split": "train",
                        "index": idx,
                        "record_id": rec.record_id,
                        "label_realized_ts_ms": rec.label_realized_ts_ms,
                        "test_decision_start_ms": starts[pos],
                    }
                )
            if pos and rec.feature_available_ts_ms < latest_labels[pos - 1] + embargo_ms:
                violations.append(
                    {
                        "code": str(FeatureLabelTimeViolationCode.POST_TEST_EMBARGO_BREACH),
                        "split": "train",
                        "index": idx,
                        "record_id": rec.record_id,
                        "feature_available_ts_ms": rec.feature_available_ts_ms,
                        "required_after_ms": latest_labels[pos - 1] + embargo_ms,
                    }
                )

    return FeatureLabelTimeValidation(
        valid=not violations,
        checked_records=len(train_records) + len(test_records),
        violations=tuple(violations),
    )


__all__ = [
    "FeatureLabelTimeRecord",
    "FeatureLabelTimeValidation",
    "FeatureLabelTimeViolationCode",
    "validate_feature_label_times",
    "validate_train_test_time_isolation",
]
