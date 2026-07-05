from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class OfflineSizingPolicy:
    size_multiplier: float = 1.0
    sharpe: float | None = None
    max_drawdown_pct: float | None = None
    win_rate: float | None = None
    sample_n: int = 0
    message: str = ""


def _load_live_pnls(ledger: EvaluationLedger, *, min_samples: int = 10) -> list[float]:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT payload FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            """
        ).fetchall()
    pnls: list[float] = []
    for (payload_json,) in rows:
        payload = json.loads(payload_json)
        if payload.get("pnl_pct") is not None:
            pnls.append(float(payload["pnl_pct"]))
    return pnls


def train_offline_sizing_policy(
    ledger: EvaluationLedger,
    *,
    min_samples: int = 10,
    turnover_lambda: float = 0.1,
    drawdown_mu: float = 0.5,
) -> OfflineSizingPolicy:
    """Derive PM size multiplier from fill-ingest live_alpha (offline, no online RL)."""
    pnls = _load_live_pnls(ledger)
    n = len(pnls)
    if n < min_samples:
        return OfflineSizingPolicy(
            sample_n=n,
            message=f"need >= {min_samples} live_alpha fills with pnl_pct",
        )

    mean = sum(pnls) / n
    var = sum((p - mean) ** 2 for p in pnls) / max(n - 1, 1)
    std = math.sqrt(var) if var > 0 else 1e-9
    sharpe = mean / std if std > 1e-9 else 0.0

    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    turnover = sum(abs(pnls[i] - pnls[i - 1]) for i in range(1, n)) / max(n - 1, 1)
    for p in pnls:
        equity *= 1.0 + p
        peak = max(peak, equity)
        if peak > 0:
            max_dd = max(max_dd, (peak - equity) / peak)

    wins = sum(1 for p in pnls if p > 0)
    win_rate = wins / n
    reward = sharpe - turnover_lambda * turnover - drawdown_mu * max_dd

    multiplier = 1.0
    if reward > 0.15:
        multiplier = 1.15
    elif reward > 0.05:
        multiplier = 1.05
    elif reward < -0.05:
        multiplier = 0.85
    elif reward < -0.15:
        multiplier = 0.70
    multiplier = max(0.5, min(1.2, multiplier))

    return OfflineSizingPolicy(
        size_multiplier=multiplier,
        sharpe=sharpe,
        max_drawdown_pct=max_dd * 100.0,
        win_rate=win_rate,
        sample_n=n,
        message=f"reward={reward:.4f}",
    )


def save_offline_sizing_policy(path: str | Path, policy: OfflineSizingPolicy) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "size_multiplier": policy.size_multiplier,
                "sharpe": policy.sharpe,
                "max_drawdown_pct": policy.max_drawdown_pct,
                "win_rate": policy.win_rate,
                "sample_n": policy.sample_n,
                "message": policy.message,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return target


def load_offline_sizing_multiplier(path: str | Path) -> float:
    target = Path(path)
    if not target.exists():
        return 1.0
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return float(data.get("size_multiplier", 1.0))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return 1.0
