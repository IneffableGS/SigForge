from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DirectionConsistencyVerdict:
    allowed: bool
    reason: str


def evaluate_direction_consistency(
    action: str | None,
    alpha_direction: str | None,
) -> DirectionConsistencyVerdict:
    """Return whether a decision layer open action is consistent with Alpha direction."""

    normalized_action = (action or "").strip().lower()
    normalized_direction = (alpha_direction or "").strip().lower()

    if normalized_action == "hold":
        return DirectionConsistencyVerdict(
            allowed=False,
            reason="hold decision is not an open authorization",
        )

    if normalized_action == "open_long":
        expected = "long"
    elif normalized_action == "open_short":
        expected = "short"
    else:
        return DirectionConsistencyVerdict(
            allowed=False,
            reason=f"unsupported L4 action {normalized_action!r}",
        )

    if normalized_direction != expected:
        return DirectionConsistencyVerdict(
            allowed=False,
            reason=(
                "direction mismatch: "
                f"L4={normalized_action} alpha_direction={normalized_direction or 'missing'}"
            ),
        )

    return DirectionConsistencyVerdict(allowed=True, reason="")

