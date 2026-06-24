from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CalibrationReport:
    brier_score: float
    reliability_bins: list[dict] = field(default_factory=list)
    samples: int = 0

    def to_dict(self) -> dict:
        return {
            "brier_score": self.brier_score,
            "reliability_bins": self.reliability_bins,
            "samples": self.samples,
        }


def brier_score(y_true: list[int], y_prob: list[float]) -> float:
    if not y_true:
        return 0.0
    total = 0.0
    for yt, prob in zip(y_true, y_prob, strict=True):
        total += (prob - yt) ** 2
    return total / len(y_true)


def reliability_bins(
    y_true: list[int],
    y_prob: list[float],
    *,
    n_bins: int = 10,
) -> list[dict]:
    if not y_true:
        return []
    buckets: list[list[tuple[int, float]]] = [[] for _ in range(n_bins)]
    for yt, prob in zip(y_true, y_prob, strict=True):
        idx = min(int(prob * n_bins), n_bins - 1)
        if prob >= 1.0:
            idx = n_bins - 1
        buckets[idx].append((yt, prob))

    result: list[dict] = []
    for i, bucket in enumerate(buckets):
        if not bucket:
            continue
        actual_rate = sum(yt for yt, _ in bucket) / len(bucket)
        mean_pred = sum(p for _, p in bucket) / len(bucket)
        result.append(
            {
                "bin": i,
                "bin_low": i / n_bins,
                "bin_high": (i + 1) / n_bins,
                "count": len(bucket),
                "mean_predicted": round(mean_pred, 4),
                "actual_rate": round(actual_rate, 4),
            }
        )
    return result


def compute_calibration(y_true: list[int], y_prob: list[float]) -> CalibrationReport:
    return CalibrationReport(
        brier_score=brier_score(y_true, y_prob),
        reliability_bins=reliability_bins(y_true, y_prob),
        samples=len(y_true),
    )
