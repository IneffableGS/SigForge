from __future__ import annotations

import math
import shutil
from datetime import datetime
from pathlib import Path

import yaml

from sigforge.core.config.center import ConfigCenter
from sigforge.layer7_evolution.schema import AgentAttribution, ConfigPatch, Evaluation


class RegimeWeightOptimizer:
    """Propose regime weight updates — never touches hard risk limits."""

    def __init__(
        self,
        config_dir: str | Path = "config",
        *,
        learning_rate: float = 0.15,
        min_trades: int = 1,
    ) -> None:
        self._config_dir = Path(config_dir)
        self._learning_rate = learning_rate
        self._min_trades = min_trades
        self._center = ConfigCenter(self._config_dir)

    async def propose_update(
        self,
        evaluations: list[Evaluation],
        *,
        regime: str = "ranging",
        dry_run: bool = True,
    ) -> ConfigPatch:
        if len(evaluations) < self._min_trades:
            return ConfigPatch(
                dry_run=dry_run,
                message=f"评估数 {len(evaluations)} 不足最低 {self._min_trades}",
            )

        all_attrs: list[AgentAttribution] = []
        for ev in evaluations:
            all_attrs.extend(ev.agent_attributions)
        adjustments = self._compute_adjustments(all_attrs)
        if not adjustments:
            return ConfigPatch(dry_run=dry_run, message="无可用权重调整")

        if dry_run:
            return ConfigPatch(
                regime=regime,
                adjustments=adjustments,
                dry_run=True,
                message="预览模式，未写入配置",
            )

        current = self._center.load("sigforge_regime_weights")
        updated = self._apply_adjustments(current, adjustments, regime)
        source = self._config_dir / "sigforge_regime_weights.yaml"
        backup = self._config_dir / f"sigforge_regime_weights.{datetime.now().strftime('%Y%m%d%H%M%S')}.bak.yaml"
        shutil.copy(source, backup)
        with open(source, "w", encoding="utf-8") as handle:
            yaml.safe_dump(updated, handle, allow_unicode=True, sort_keys=False)
        self._center.reload("sigforge_regime_weights")

        return ConfigPatch(
            regime=regime,
            adjustments=adjustments,
            dry_run=False,
            message=f"已更新权重，备份 {backup.name}",
        )

    def _compute_adjustments(self, attributions: list[AgentAttribution]) -> dict[str, float]:
        merged: dict[str, AgentAttribution] = {}
        for item in attributions:
            if item.agent_id not in merged:
                merged[item.agent_id] = AgentAttribution(agent_id=item.agent_id)
            m = merged[item.agent_id]
            m.aligned_trades += item.aligned_trades
            m.aligned_wins += item.aligned_wins
            m.contribution_score += item.contribution_score

        adjustments: dict[str, float] = {}
        for agent_id, item in merged.items():
            if item.aligned_trades == 0:
                continue
            win_rate = item.aligned_wins / item.aligned_trades
            score_signal = math.tanh(item.contribution_score * 10.0)
            delta = self._learning_rate * (score_signal + (win_rate - 0.5))
            adjustments[agent_id] = round(delta, 4)
        return adjustments

    def _apply_adjustments(
        self,
        weights: dict[str, dict[str, float]],
        adjustments: dict[str, float],
        regime: str,
    ) -> dict[str, dict[str, float]]:
        updated = {k: dict(v) for k, v in weights.items()}
        agents = updated.get(regime, updated.get("ranging", {}))
        new_agents: dict[str, float] = dict(agents)
        for agent_id, delta in adjustments.items():
            if agent_id not in new_agents:
                new_agents[agent_id] = 0.10
        for agent_id, weight in list(new_agents.items()):
            delta = adjustments.get(agent_id, 0.0)
            new_agents[agent_id] = max(weight * (1.0 + delta), 0.01)
        total = sum(new_agents.values()) or 1.0
        updated[regime] = {aid: round(w / total, 4) for aid, w in new_agents.items()}
        return updated
