"""Wave F3: strategy selector shadow runtime (advisory, no deployment).

Consumes offline bandit selection evaluation results and produces a shadow
champion recommendation. Fail-closed: no data or insufficient samples -> None.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ShadowSelection:
    champion_id: str
    win_rate: float
    baseline_win_rate: float
    lift: float
    samples: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "champion_id": self.champion_id,
            "win_rate": self.win_rate,
            "baseline_win_rate": self.baseline_win_rate,
            "lift": self.lift,
            "samples": self.samples,
            "reasons": list(self.reasons),
        }


def select_shadow_champion(
    eval_results: dict[str, dict[str, Any]],
    *,
    min_samples: int = 50,
) -> ShadowSelection | None:
    eligible = {
        sid: data
        for sid, data in eval_results.items()
        if int(data.get("samples", 0)) >= min_samples
    }
    if not eligible:
        return None
    champion_id = max(eligible, key=lambda sid: float(eligible[sid].get("win_rate", 0.0)))
    data = eligible[champion_id]
    win_rate = float(data.get("win_rate", 0.0))
    baseline = float(data.get("baseline_win_rate", 0.0))
    return ShadowSelection(
        champion_id=champion_id,
        win_rate=win_rate,
        baseline_win_rate=baseline,
        lift=round(win_rate - baseline, 4),
        samples=int(data.get("samples", 0)),
    )
