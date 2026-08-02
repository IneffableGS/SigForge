from __future__ import annotations

import pytest

from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def test_router_legacy_mode():
    '''Test RegimeRouter in legacy single-label mode.'''
    mapping = {
        'trending': ['model_trend_1', 'model_trend_2'],
        'ranging': ['model_range_1'],
        'default': ['model_default']
    }
    
    router = RegimeRouter(mapping=mapping, use_probabilities=False)
    
    # Test single-label model selection
    models = router.models_for('trending', available=['model_trend_1', 'model_trend_2', 'model_range_1'])
    assert set(models) == {'model_trend_1', 'model_trend_2'}
    
    # Test default fallback
    models = router.models_for('unknown', available=['model_default'])
    assert models == ['model_default']


def test_router_probability_mode():
    '''Test RegimeRouter in probability-based mode.'''
    mapping = {
        'trending': ['model_trend_1', 'model_trend_2'],
        'ranging': ['model_range_1'],
        'high_volatility': ['model_vol_1'],
        'default': ['model_default']
    }
    
    router = RegimeRouter(mapping=mapping, use_probabilities=True)
    
    # Test probability-based model selection
    regime_probs = {
        'trending': 0.6,
        'ranging': 0.3,
        'high_volatility': 0.1
    }
    
    models = router.models_for(regime_probs, available=['model_trend_1', 'model_trend_2', 'model_range_1', 'model_vol_1'])
    
    # Should return models sorted by expected score
    assert len(models) >= 2  # Should return at least some models
    assert 'model_trend_1' in models or 'model_trend_2' in models


def test_router_probabilities_with_availability_filter():
    '''Test probability mode with availability filtering.'''
    mapping = {
        'trending': ['model_trend_1', 'model_trend_2'],
        'ranging': ['model_range_1', 'model_range_2'],
        'high_volatility': ['model_vol_1']
    }
    
    router = RegimeRouter(mapping=mapping, use_probabilities=True)
    
    regime_probs = {
        'trending': 0.7,
        'ranging': 0.2,
        'high_volatility': 0.1
    }
    
    # Only allow specific models
    available = ['model_trend_1', 'model_range_1']
    models = router.models_for(regime_probs, available=available)
    
    # Should only return available models
    assert all(m in available for m in models)
    assert 'model_trend_1' in models or 'model_range_1' in models


def test_route_with_probabilities():
    '''Test new route_with_probabilities method.'''
    from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2
    
    # Create test snapshot
    bars = [
        OHLCVBar(timestamp=0, open=100, high=105, low=95, close=102, volume=1000),
        OHLCVBar(timestamp=1, open=102, high=108, low=98, close=107, volume=1200),
    ]
    snapshot = MarketSnapshot(symbol='BTC/USDT', ohlcv=bars)
    
    mapping = {
        'trending': ['model_trend_1'],
        'ranging': ['model_range_1'],
        'default': ['model_default']
    }
    
    router = RegimeRouter(mapping=mapping)
    
    # Test probability-based routing
    regime_probs, models = router.route_with_probabilities(snapshot)
    
    assert isinstance(regime_probs, dict)
    assert all(isinstance(p, float) for p in regime_probs.values())
    assert abs(sum(regime_probs.values()) - 1.0) < 1e-6  # Should sum to 1.0
    assert len(models) >= 1


def test_router_fallback_to_default():
    '''Test that router falls back to default when no regime matches.'''
    mapping = {
        'trending': ['model_trend_1'],
        'default': ['model_default']
    }
    
    router = RegimeRouter(mapping=mapping, use_probabilities=True)
    
    # Empty probabilities should trigger default
    empty_probs = {}
    models = router.models_for(empty_probs)
    assert 'model_default' in models
