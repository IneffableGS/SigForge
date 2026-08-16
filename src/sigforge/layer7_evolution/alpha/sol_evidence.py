from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SolEvidenceStatus:
    ready: bool
    artifact_ready: bool
    artifact_paths: tuple[str, ...]
    reasons: tuple[str, ...]


def evaluate_sol_evidence_availability(
    data_dir: str | Path,
    *,
    symbol: str = "SOL/USDT",
    horizons: tuple[int, ...] = (6, 12, 24),
) -> SolEvidenceStatus:
    """Read-only SOL/USDT evidence availability check.

    This checker never fabricates evidence and never accepts BTC artifacts for
    SOL. It is intentionally strict: any missing horizon fails closed.
    """

    root = Path(data_dir)
    base = symbol.split(":", 1)[0].lower().replace("/", "_")
    model_dir = root / "data" / "models"
    paths: list[str] = []
    missing: list[str] = []
    for horizon in horizons:
        path = model_dir / f"{base}_h{horizon}.joblib"
        paths.append(str(path))
        if not path.exists():
            missing.append(f"missing artifact: {path}")

    artifact_ready = not missing
    reasons: list[str] = []
    if not artifact_ready:
        reasons.append("SOL/USDT ML artifacts are not complete")
    if missing:
        reasons.extend(missing)

    return SolEvidenceStatus(
        ready=artifact_ready,
        artifact_ready=artifact_ready,
        artifact_paths=tuple(paths),
        reasons=tuple(reasons),
    )

