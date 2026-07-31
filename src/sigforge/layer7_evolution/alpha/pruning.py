# src/sigforge/layer7_evolution/alpha/pruning.py
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class GateSnapshot:
    """A single point-in-time gate judgement for one hypothesis."""

    hypothesis_id: str
    status: str  # "passed" | "killed" | "backlog"
    created_at: str  # ISO-8601 timestamp string; used only for ordering


@dataclass
class PruningConfig:
    """Rolling-window pruning thresholds. Defaults follow spec 4.2 conservatism."""

    window: int = 10
    min_kill_count: int = 6
    kill_ratio: float = 0.6


@dataclass
class PruningVerdict:
    """Per-hypothesis downgrade proposal (proposal only; never auto-applied)."""

    hypothesis_id: str
    should_downgrade: bool
    kill_count: int
    sample_in_window: int
    reason: str


def evaluate_pruning(
    snapshots_by_hypothesis: dict[str, list[GateSnapshot]],
    config: PruningConfig,
) -> list[PruningVerdict]:
    """Pure, deterministic rolling-window pruning evaluation.

    For each hypothesis:
      - Sort its snapshots by ``created_at`` ascending, take the most recent
        ``config.window`` entries.
      - Count how many have ``status == "killed"`` (kill_count) and compute the
        actual kill ratio over the window.
      - Propose a downgrade (should_downgrade=True) only when the window has at
        least ``config.min_kill_count`` samples AND either the absolute kill
        count reaches ``config.min_kill_count`` OR the actual kill ratio reaches
        ``config.kill_ratio``. Windows with too few samples never downgrade
        (avoids early judgement).

    No IO, no randomness, no wall-clock dependency.
    """
    verdicts: list[PruningVerdict] = []

    for hypothesis_id in snapshots_by_hypothesis:
        snapshots = snapshots_by_hypothesis[hypothesis_id]
        ordered = sorted(snapshots, key=lambda snap: snap.created_at)
        window = ordered[-config.window :] if config.window > 0 else []

        sample_in_window = len(window)
        kill_count = sum(1 for snap in window if snap.status == "killed")
        kill_ratio_actual = (kill_count / sample_in_window) if sample_in_window else 0.0

        enough_samples = sample_in_window >= config.min_kill_count
        count_trigger = kill_count >= config.min_kill_count
        ratio_trigger = kill_ratio_actual >= config.kill_ratio
        should_downgrade = enough_samples and (count_trigger or ratio_trigger)

        if not enough_samples:
            reason = (
                f"insufficient samples: {sample_in_window} < "
                f"min_kill_count {config.min_kill_count}, no downgrade"
            )
        elif should_downgrade:
            triggers: list[str] = []
            if count_trigger:
                triggers.append(f"count {kill_count} >= {config.min_kill_count}")
            if ratio_trigger:
                triggers.append(f"ratio {kill_ratio_actual:.2f} >= {config.kill_ratio:.2f}")
            reason = (
                f"{kill_count}/{sample_in_window} killed in window, "
                + " and ".join(triggers)
            )
        else:
            reason = (
                f"{kill_count}/{sample_in_window} killed in window, "
                f"count {kill_count} < {config.min_kill_count} and "
                f"ratio {kill_ratio_actual:.2f} < {config.kill_ratio:.2f}, no downgrade"
            )

        verdicts.append(
            PruningVerdict(
                hypothesis_id=hypothesis_id,
                should_downgrade=should_downgrade,
                kill_count=kill_count,
                sample_in_window=sample_in_window,
                reason=reason,
            )
        )

    return verdicts