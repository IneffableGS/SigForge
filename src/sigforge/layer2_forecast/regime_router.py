from __future__ import annotations

from typing import Literal
from pathlib import Path

from sigforge.core.config.center import ConfigCenter
from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2, detect_regime
from sigforge.layer1_data.models import MarketSnapshot


class RegimeRouter:
    '''Select forecast layer forecast model subset by market regime.'''

    def __init__(
        self,
        mapping: dict[str, list[str]] | None = None,
        *,
        config_dir: str | Path = "config",
        use_probabilities: bool = False,
    ) -> None:
        if mapping is None:
            center = ConfigCenter(config_dir)
            mapping = center.load("sigforge_regime_models")
        # Node 2: state-only regime space; event_risk keys are ignored even if
        # present in a (Frozen) config file, so the live profile is unaffected.
        self._mapping = {
            k: list(v)
            for k, v in mapping.items()
            if k != "event_risk"
        }
        self._use_probabilities = use_probabilities

    def models_for(
        self, 
        regime: str | dict[str, float], 
        *, 
        available: list[str] | None = None
    ) -> list[str]:
        '''Select models by regime (single label or probability distribution).'''
        if isinstance(regime, dict):
            # Probability-based model selection
            return self._models_for_probabilities(regime, available)
        elif isinstance(regime, str):
            # Legacy single-label selection
            return self._models_for_single_label(regime, available)
        else:
            raise TypeError(f'regime must be str or dict[str, float], got {type(regime).__name__}')
    
    def _models_for_single_label(self, regime: str, available: list[str] | None = None) -> list[str]:
        '''Legacy single-label model selection.'''
        candidates = self._mapping.get(regime) or self._mapping.get("default", [])
        if not available:
            return list(candidates)
        picked = [m for m in candidates if m in available]
        return picked or list(available)
    
    def _models_for_probabilities(self, regime_probs: dict[str, float], available: list[str] | None = None) -> list[str]:
        '''Probability-based model selection.'''
        # Handle empty probability distribution
        if not regime_probs:
            return self._models_for_single_label("default", available)
        
        model_scores = {}
        
        # Calculate model scores based on regime probabilities
        for regime, prob in regime_probs.items():
            candidates = self._mapping.get(regime) or self._mapping.get("default", [])
            for model in candidates:
                if model not in model_scores:
                    model_scores[model] = 0.0
                model_scores[model] += prob
        
        # Filter by availability
        if available:
            model_scores = {k: v for k, v in model_scores.items() if k in available}
        
        # Sort by score (descending) and return
        return sorted(model_scores, key=lambda x: model_scores[x], reverse=True)

    def route(self, snapshot: MarketSnapshot, *, available: list[str] | None = None) -> tuple[str, list[str]]:
        '''LEGACY/COMPAT route method (AR-01 Stage 4) - returns single regime
        and model list. NOT a production path: production forecast routing
        uses route_with_probabilities() (RegimeEngineV3). Retained only for
        legacy/parity tests and historical callers.'''
        regime = detect_regime(snapshot)
        return regime, self.models_for(regime, available=available)
    
    def route_with_probabilities(
        self, 
        snapshot: MarketSnapshot, 
        *, 
        available: list[str] | None = None
    ) -> tuple[dict[str, float], list[str]]:
        '''Probability-based route method - returns regime distribution and scored model list.'''
        from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

        assessment = RegimeEngineV3().assess(snapshot)
        model_scores = {}
        
        # Calculate weighted model scores
        for regime, prob in assessment.classes.items():
            candidates = self._mapping.get(regime) or self._mapping.get("default", [])
            for model in candidates:
                if model not in model_scores:
                    model_scores[model] = 0.0
                model_scores[model] += prob
        
        # Filter by availability
        if available:
            model_scores = {k: v for k, v in model_scores.items() if k in available}
        
        # Sort models by score
        selected_models = sorted(model_scores, key=lambda x: model_scores[x], reverse=True)
        
        return assessment.classes, selected_models
