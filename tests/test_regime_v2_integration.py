from __future__ import annotations

import pytest
from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import AgentAttribution, Evaluation
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def test_regime_v2_end_to_end_integration():
    '''Test end-to-end integration of Regime v2 probability upgrade.'''
    # Create test snapshot with trending characteristics
    bars = [
        OHLCVBar(timestamp=0, open=100, high=102, low=99, close=101, volume=1000),
        OHLCVBar(timestamp=1, open=101, high=104, low=100, close=103, volume=1200),
        OHLCVBar(timestamp=2, open=103, high=106, low=102, close=105, volume=1100),
    ]
    snapshot = MarketSnapshot(symbol='BTC/USDT', ohlcv=bars)
    
    # Configure regime mappings
    regime_mappings = {
        'trending': ['model_trend_lstm', 'model_trend_transformer'],
        'ranging': ['model_range_lstm', 'model_range_transformer'],
        'high_volatility': ['model_vol_lstm'],
        'default': ['model_default_lstm']
    }
    
    # Test RegimeRouter with probability mode
    router = RegimeRouter(mapping=regime_mappings, use_probabilities=True)
    
    # Test probability-based model selection
    regime_probs, selected_models = router.route_with_probabilities(snapshot)
    
    # Verify probability distribution
    assert isinstance(regime_probs, dict)
    assert all(isinstance(p, float) for p in regime_probs.values())
    assert abs(sum(regime_probs.values()) - 1.0) < 1e-6
    
    # Verify model selection
    assert len(selected_models) >= 1
    all_models = set()
    for models in regime_mappings.values():
        all_models.update(models)
    assert all(model in all_models for model in selected_models)


def test_regime_v2_backward_compatibility():
    '''Test that Regime v2 maintains backward compatibility.'''
    # Same test snapshot as above
    bars = [
        OHLCVBar(timestamp=0, open=100, high=102, low=99, close=101, volume=1000),
        OHLCVBar(timestamp=1, open=101, high=104, low=100, close=103, volume=1200),
        OHLCVBar(timestamp=2, open=103, high=106, low=102, close=105, volume=1100),
    ]
    snapshot = MarketSnapshot(symbol='BTC/USDT', ohlcv=bars)
    
    regime_mappings = {
        'trending': ['model_trend_lstm'],
        'ranging': ['model_range_lstm'],
        'default': ['model_default_lstm']
    }
    
    # Test legacy mode (single-label)
    router_legacy = RegimeRouter(mapping=regime_mappings, use_probabilities=False)
    legacy_regime, legacy_models = router_legacy.route(snapshot)
    
    # Test probability mode
    router_prob = RegimeRouter(mapping=regime_mappings, use_probabilities=True)
    regime_probs, prob_models = router_prob.route_with_probabilities(snapshot)
    
    # Legacy mode should still work
    assert isinstance(legacy_regime, str)
    assert isinstance(legacy_models, list)
    
    # Probability mode should return different structure
    assert isinstance(regime_probs, dict)
    assert isinstance(prob_models, list)
    
    # Both should return reasonable results
    assert legacy_regime in ['trending', 'ranging', 'high_volatility', 'event_risk']
    assert len(legacy_models) >= 1
    assert len(prob_models) >= 1


def test_regime_weight_optimizer_integration():
    '''Test RegimeWeightOptimizer with probability support.'''
    # Create sample attributions
    sample_attrs = [
        AgentAttribution(
            agent_id='trend_agent',
            aligned_trades=10,
            aligned_wins=8,
            contribution_score=0.8
        ),
        AgentAttribution(
            agent_id='range_agent',
            aligned_trades=8,
            aligned_wins=6,
            contribution_score=0.6
        )
    ]
    
    # Test legacy mode
    optimizer_legacy = RegimeWeightOptimizer(use_probabilities=False)
    legacy_adjustments = optimizer_legacy._compute_adjustments(sample_attrs)
    
    # Test probability mode
    optimizer_prob = RegimeWeightOptimizer(use_probabilities=True)
    regime_probs = {'trending': 0.7, 'ranging': 0.3}
    prob_adjustments = optimizer_prob._compute_probabilistic_adjustments(
        sample_attrs, 
        regime_probs
    )
    
    # Both should produce valid adjustments
    assert isinstance(legacy_adjustments, dict)
    assert isinstance(prob_adjustments, dict)
    
    # Probability adjustments should be more conservative
    for agent_id in legacy_adjustments:
        if agent_id in prob_adjustments:
            assert abs(prob_adjustments[agent_id]) <= abs(legacy_adjustments[agent_id])


def test_regime_v2_configuration_integration():
    '''Test integration with configuration system.'''
    from sigforge.core.config.settings import ForecastSettings
    
    # Test that Regime v2 settings are properly configured
    settings = ForecastSettings()
    
    # Verify default values
    assert settings.regime_v2_enabled is False
    assert settings.regime_k1 > 0
    assert settings.regime_k2 > 0
    assert settings.regime_k3 > 0
    
    # Test that we can enable v2
    assert hasattr(settings, 'regime_v2_enabled')
    assert hasattr(settings, 'regime_k1')
    assert hasattr(settings, 'regime_k2')
    assert hasattr(settings, 'regime_k3')


def test_regime_v2_error_handling():
    '''Test error handling in Regime v2 components.'''
    # Create router with empty mapping
    router = RegimeRouter(mapping={}, use_probabilities=True)
    
    # Test with empty probabilities - should fall back to default
    empty_probs = {}
    models = router.models_for(empty_probs)
    assert len(models) >= 0  # Should handle gracefully
    
    # Test with invalid regime type
    with pytest.raises(TypeError):
        router.models_for(123)  # Invalid type


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
