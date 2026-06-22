from __future__ import annotations

import sqlite3
from pathlib import Path

from pydantic import BaseModel, Field


class AgentLeaderboardEntry(BaseModel):
    agent_id: str
    regime: str = "all"
    total: int = 0
    correct: int = 0
    accuracy: float = Field(ge=0.0, le=1.0, default=0.0)


class AgentLeaderboard:
    """Alpha Arena / Nof1-style agent win-rate by regime."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)

    def compute(self, regime: str | None = None) -> list[AgentLeaderboardEntry]:
        if not self._path.exists():
            return []
        query = """
            SELECT ao.agent_id, s.regime, COUNT(*) AS total,
                   SUM(CASE WHEN ao.correct = 1 THEN 1 ELSE 0 END) AS correct
            FROM agent_outcomes ao
            JOIN analysis_signals s ON s.id = ao.signal_id
            WHERE ao.correct IS NOT NULL
        """
        params: list = []
        if regime:
            query += " AND s.regime = ?"
            params.append(regime)
        query += " GROUP BY ao.agent_id, s.regime ORDER BY correct * 1.0 / total DESC"

        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(query, params).fetchall()

        entries = []
        for agent_id, reg, total, correct in rows:
            c = correct or 0
            entries.append(
                AgentLeaderboardEntry(
                    agent_id=agent_id,
                    regime=reg or "unknown",
                    total=total,
                    correct=c,
                    accuracy=c / total if total else 0.0,
                )
            )
        return entries

    def render_markdown(self, regime: str | None = None) -> str:
        entries = self.compute(regime)
        if not entries:
            return "# Agent 排行榜\n\n暂无已评估信号数据。先运行 `sig-forge analyze` 再 `sig-forge outcomes`。"
        lines = ["# Agent 排行榜 (Alpha Arena 风格)", ""]
        if regime:
            lines.append(f"Regime: `{regime}`")
            lines.append("")
        lines.append("| Agent | Regime | 胜率 | 样本 |")
        lines.append("|-------|--------|------|------|")
        for e in entries[:20]:
            lines.append(
                f"| {e.agent_id} | {e.regime} | {e.accuracy:.0%} | {e.correct}/{e.total} |"
            )
        return "\n".join(lines)
