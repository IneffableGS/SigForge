"""Native live_alpha sample quality assessor (Task B3).

Assesses the quality of rows in the live_alpha ledger kind.
Hard-invalid rows are never counted toward the 50-sample Phase-2 gate.

Rules (Hard invalid):
- Missing or empty fill_id
- oms_fill not True  (no fill-loop closure marker)
- fee_usdt key absent (explicit 0.0 is valid)
- mode not in {testnet, live}
- duplicate fill_id within the batch

Warning (not a blocker on its own):
- valid_ratio < 0.95
"""

from __future__ import annotations

from dataclasses import dataclass, field

_PROMOTION_MODES = frozenset({"testnet", "live"})
_VALID_RATIO_WARN_THRESHOLD = 0.95


@dataclass
class SampleQualityReport:
    total: int
    valid: int
    invalid: int
    valid_ratio: float
    warnings: list[str] = field(default_factory=list)


def assess_live_alpha_row(payload: dict, *, mode: str | None) -> tuple[bool, str]:
    """Return (ok, reason).

    ok=True means the row is valid and counts toward Phase-2 sample gate.
    ok=False with a non-empty reason string means the row is hard-invalid.
    """
    # 1. fill_id must be present and non-empty
    fill_id = payload.get("fill_id")
    if not fill_id:
        return False, "missing or empty fill_id"

    # 2. oms_fill must be explicitly True (fill-loop closure marker)
    if not payload.get("oms_fill"):
        return False, "oms_fill marker absent or False (orphan row)"

    # 3. fee_usdt key must be present (explicit 0.0 is acceptable)
    if "fee_usdt" not in payload:
        return False, "fee_usdt key missing"

    # 4. mode must be testnet or live
    row_mode = payload.get("mode") if mode is None else mode
    if row_mode not in _PROMOTION_MODES:
        return False, f"mode '{row_mode}' not in promotion modes {{testnet, live}}"

    return True, ""


def summarize_sample_quality(rows: list[dict]) -> SampleQualityReport:
    """Assess all rows; detect duplicates; emit ratio warning when < 0.95."""
    total = len(rows)
    if total == 0:
        return SampleQualityReport(total=0, valid=0, invalid=0, valid_ratio=0.0)

    seen_fill_ids: set[str] = set()
    valid = 0
    invalid = 0

    for row in rows:
        # Check for duplicate fill_id before per-row quality check
        fill_id = row.get("fill_id")
        if fill_id and fill_id in seen_fill_ids:
            invalid += 1
            continue

        mode = row.get("mode")
        ok, _reason = assess_live_alpha_row(row, mode=mode)
        if ok:
            valid += 1
            if fill_id:
                seen_fill_ids.add(fill_id)
        else:
            invalid += 1

    valid_ratio = valid / total if total else 0.0
    warnings: list[str] = []
    if total > 0 and valid_ratio < _VALID_RATIO_WARN_THRESHOLD:
        warnings.append(
            f"valid_ratio {valid_ratio:.3f} < {_VALID_RATIO_WARN_THRESHOLD} "
            f"({valid}/{total} valid samples)"
        )

    return SampleQualityReport(
        total=total,
        valid=valid,
        invalid=invalid,
        valid_ratio=valid_ratio,
        warnings=warnings,
    )
