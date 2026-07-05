from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass

from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class AlphaAnalyzers:
    sharpe_ratio: float | None = None
    max_drawdown_pct: float | None = None
    sqn: float | None = None
    sample_n: int = 0
    message: str = ""


def _live_returns_bps(ledger: EvaluationLedger, *, limit: int = 500) -> list[float]:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT payload FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    returns: list[float] = []
    for (payload_json,) in rows:
        payload = json.loads(payload_json)
        if payload.get("pnl_pct") is not None:
            returns.append(float(payload["pnl_pct"]) * 100.0)
        elif payload.get("alpha_bps") is not None:
            returns.append(float(payload["alpha_bps"]))
    return returns


def compute_alpha_analyzers(ledger: EvaluationLedger, *, limit: int = 500) -> AlphaAnalyzers:
    series = _live_returns_bps(ledger, limit=limit)
    n = len(series)
    if n < 3:
        return AlphaAnalyzers(sample_n=n, message="need >= 3 live_alpha samples with returns")

    mean = sum(series) / n
    var = sum((x - mean) ** 2 for x in series) / max(n - 1, 1)
    std = math.sqrt(var) if var > 0 else 0.0
    sharpe = (mean / std) * math.sqrt(n) if std > 1e-9 else None

    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in series:
        equity *= 1.0 + r / 10000.0
        peak = max(peak, equity)
        if peak > 0:
            dd = (peak - equity) / peak
            max_dd = max(max_dd, dd)

    wins = sum(1 for x in series if x > 0)
    losses = sum(1 for x in series if x < 0)
    win_rate = wins / n
    avg_win = sum(x for x in series if x > 0) / wins if wins else 0.0
    avg_loss = abs(sum(x for x in series if x < 0) / losses) if losses else 1.0
    sqn = (win_rate - (1 - win_rate)) / (avg_loss / max(avg_win, 1e-9)) * math.sqrt(n) if losses else None

    return AlphaAnalyzers(
        sharpe_ratio=sharpe,
        max_drawdown_pct=max_dd * 100.0,
        sqn=sqn,
        sample_n=n,
    )


def analyzers_to_dict(report: AlphaAnalyzers) -> dict:
    return {
        "sharpe_ratio": report.sharpe_ratio,
        "max_drawdown_pct": report.max_drawdown_pct,
        "sqn": report.sqn,
        "sample_n": report.sample_n,
        "message": report.message,
    }
