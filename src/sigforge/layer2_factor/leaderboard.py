from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.layer2_factor.schema import FactorLeaderboard

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


def leaderboard_path(app: SigForgeApp) -> Path:
    rel = getattr(app.settings.factor_lab, "leaderboard_path", "factor_leaderboard.json")
    p = Path(rel)
    if p.is_absolute():
        return p
    return app.data_dir / rel


def save_leaderboard(app: SigForgeApp, board: FactorLeaderboard) -> Path:
    path = leaderboard_path(app)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(board.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_leaderboard(app: SigForgeApp) -> FactorLeaderboard | None:
    path = leaderboard_path(app)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return FactorLeaderboard.model_validate(data)
    except (OSError, json.JSONDecodeError, ValueError):
        return None
