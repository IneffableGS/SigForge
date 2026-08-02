from __future__ import annotations

import math
import shutil
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml

from sigforge.core.config.center import ConfigCenter
from sigforge.layer7_evolution.schema import AgentAttribution, ConfigPatch, Evaluation


class RegimeWeightOptimizer:
    '''Propose regime weight updates with probability support (never touches hard risk limits).'''

    def __init__(
        self,
        config_dir: str | Path = 'config',
        *,
        learning_rate: float = 0.15,
        min_trades: int = 1,
        use_probabilities: bool = False,
    ) -> None:
        self._config_dir = Path(config_dir)
        self._learning_rate = learning_rate
        self._min_trades = min_trades
        self._use_probabilities = use_probabilities
        self._center = ConfigCenter(self._config_dir)

    async def propose_update(
        self,
        evaluations: list[Evaluation],
        *,
        regime: str | dict[str, float] = 'ranging',
        dry_run: bool = True,
    ) -> ConfigPatch:
        '''Propose weight updates for single regime or probability-weighted multiple regimes.'''
        if len(evaluations) < self._min_trades:
            return ConfigPatch(
                dry_run=dry_run,
                message=f'Evaluations count {len(evaluations)} less than minimum {self._min_trades}',
            )

        all_attrs: list[AgentAttribution] = []
        for ev in evaluations:
            all_attrs.extend(ev.agent_attributions)
        
        # Compute adjustments based on regime input type
        if isinstance(regime, dict):
            # Probability-weighted adjustments
            adjustments = self._compute_probabilistic_adjustments(all_attrs, regime)
            regime_summary = f'probability-weighted ({len(regime)} regimes)'
        else:
            # Legacy single-regime adjustments
            adjustments = self._compute_adjustments(all_attrs)
            regime_summary = f'single-regime ({regime})'
        
        if not adjustments:
            return ConfigPatch(dry_run=dry_run, message='No meaningful adjustments found')

        if dry_run:
            return ConfigPatch(
                regime=regime_summary if isinstance(regime, dict) else regime,
                adjustments=adjustments,
                dry_run=True,
                message='Simulation mode - no configuration changes',
            )

        current = self._center.load('sigforge_regime_weights')
        updated = self._apply_adjustments(current, adjustments, regime)
        source = self._config_dir / 'sigforge_regime_weights.yaml'
        ts = datetime.now().strftime("%Y%m%d%H%M%S")
        backup = self._config_dir / f"sigforge_regime_weights.{ts}.bak.yaml"
        shutil.copy(source, backup)
        with open(source, 'w', encoding='utf-8') as handle:
            yaml.safe_dump(updated, handle, allow_unicode=True, sort_keys=False)
        self._center.reload('sigforge_regime_weights')

        return ConfigPatch(
            regime=regime_summary if isinstance(regime, dict) else regime,
            adjustments=adjustments,
            dry_run=False,
            message=f'Config updated with backup {backup.name}',
        )

    def _compute_adjustments(self, attributions: list[AgentAttribution]) -> dict[str, float]:
        '''Legacy single-regime adjustment computation.'''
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

    def _compute_probabilistic_adjustments(
        self, 
        attributions: list[AgentAttribution], 
        regime_probs: dict[str, float]
    ) -> dict[str, float]:
        '''Compute probability-weighted adjustments across multiple regimes.'''
        # Compute adjustments for each regime
        regime_adjustments = {}
        for regime, prob in regime_probs.items():
            if prob <= 0:
                continue
                
            regime_attrs = self._filter_by_regime(attributions, regime)
            regime_adj = self._compute_adjustments(regime_attrs)
            
            # Weight adjustments by regime probability
            for agent_id, delta in regime_adj.items():
                if agent_id not in regime_adjustments:
                    regime_adjustments[agent_id] = 0.0
                regime_adjustments[agent_id] += delta * prob
        
        # Apply learning rate scaling for probabilistic approach
        final_adjustments = {}
        for agent_id, weighted_delta in regime_adjustments.items():
            # Reduce learning rate for probabilistic updates to prevent over-adjustment
            scaled_rate = self._learning_rate * 0.5  # Conservative scaling
            final_adjustments[agent_id] = round(weighted_delta * scaled_rate, 4)
        
        return final_adjustments

    def _filter_by_regime(self, attributions: list[AgentAttribution], regime: str) -> list[AgentAttribution]:
        '''Filter attributions by regime (simplified - in practice would need regime tracking).'''
        # For now, return all attributions with regime metadata in the future
        # This is a placeholder - real implementation would track which regime each attribution belongs to
        return attributions

    def _apply_adjustments(
        self,
        weights: dict[str, dict[str, float]],
        adjustments: dict[str, float],
        regime: str | dict[str, float],
    ) -> dict[str, dict[str, float]]:
        '''Apply adjustments to regime weights.'''
        updated = {k: dict(v) for k, v in weights.items()}
        
        if isinstance(regime, dict):
            # Probability-weighted application
            for regime_name, prob in regime.items():
                if prob > 0 and regime_name in updated:
                    self._apply_single_regime_adjustments(updated[regime_name], adjustments, prob)
        else:
            # Legacy single-regime application
            agents = updated.get(regime, updated.get('ranging', {}))
            self._apply_single_regime_adjustments(agents, adjustments, 1.0)
        
        # Normalize all regimes to sum to 1.0
        for regime_name, agents in updated.items():
            total = sum(agents.values()) or 1.0
            updated[regime_name] = {aid: round(w / total, 4) for aid, w in agents.items()}
        
        return updated

    def _apply_single_regime_adjustments(
        self, 
        agents: dict[str, float], 
        adjustments: dict[str, float], 
        regime_weight: float = 1.0
    ) -> None:
        '''Apply adjustments to a single regime's weights.'''
        for agent_id, delta in adjustments.items():
            if agent_id not in agents:
                agents[agent_id] = 0.10
            
            # Apply regime-weighted adjustment
            weighted_delta = delta * regime_weight
            agents[agent_id] = max(agents[agent_id] * (1.0 + weighted_delta), 0.01)
