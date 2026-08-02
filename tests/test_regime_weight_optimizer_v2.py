from __future__ import annotations

import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import AgentAttribution, Evaluation


@pytest.fixture
def mock_config_center():
    '''Mock ConfigCenter for testing.'''
    with patch('sigforge.layer7_evolution.optimizer.ConfigCenter') as mock:
        mock_instance = Mock()
        mock_instance.load.return_value = {
            'trending': {'agent_1': 0.6, 'agent_2': 0.4},
            'ranging': {'agent_1': 0.7, 'agent_2': 0.3},
            'default': {'agent_1': 0.5, 'agent_2': 0.5}
        }
        mock_instance.reload.return_value = None
        mock.return_value = mock_instance
        yield mock


@pytest.fixture
def optimizer(tmp_path):
    '''Create RegimeWeightOptimizer with temporary config directory.'''
    return RegimeWeightOptimizer(
        config_dir=tmp_path,
        learning_rate=0.1,
        min_trades=1,
        use_probabilities=False
    )


@pytest.fixture
def sample_evaluations():
    '''Sample evaluation data for testing.'''
    return [
        Evaluation(
            trace_id='test-trace-1',
            symbol='BTC/USDT',
            hit=True,
            pnl_pct=2.5,
            success=True,
            agent_attributions=[
                AgentAttribution(
                    agent_id='agent_1',
                    aligned_trades=10,
                    aligned_wins=7,
                    contribution_score=0.8
                ),
                AgentAttribution(
                    agent_id='agent_2',
                    aligned_trades=8,
                    aligned_wins=6,
                    contribution_score=0.6
                )
            ]
        )
    ]


def test_optimizer_legacy_mode(optimizer, sample_evaluations):
    '''Test optimizer in legacy single-regime mode.'''
    config_patch = optimizer._compute_adjustments(sample_evaluations[0].agent_attributions)
    
    assert isinstance(config_patch, dict)
    assert 'agent_1' in config_patch
    assert 'agent_2' in config_patch
    
    # Check that adjustments are reasonable values
    for agent_id, delta in config_patch.items():
        assert -1.0 <= delta <= 1.0  # Should be reasonable adjustment range


def test_optimizer_probability_mode(tmp_path):
    '''Test optimizer in probability-weighted mode.'''
    optimizer = RegimeWeightOptimizer(
        config_dir=tmp_path,
        learning_rate=0.1,
        min_trades=1,
        use_probabilities=True
    )
    
    sample_attrs = [
        AgentAttribution(
            agent_id='agent_1',
            aligned_trades=10,
            aligned_wins=7,
            contribution_score=0.8
        )
    ]
    
    # Test probabilistic adjustments
    regime_probs = {'trending': 0.7, 'ranging': 0.3}
    adjustments = optimizer._compute_probabilistic_adjustments(
        sample_attrs, 
        regime_probs
    )
    
    assert isinstance(adjustments, dict)
    assert 'agent_1' in adjustments
    
    # Should have reduced learning rate due to probability weighting
    single_regime_adj = optimizer._compute_adjustments(sample_attrs)
    assert abs(adjustments['agent_1']) <= abs(single_regime_adj['agent_1'])


def test_optimizer_learning_rate_scaling():
    '''Test that learning rate is properly scaled for probability mode.'''
    optimizer_high_lr = RegimeWeightOptimizer(learning_rate=0.2, use_probabilities=True)
    optimizer_low_lr = RegimeWeightOptimizer(learning_rate=0.1, use_probabilities=True)
    
    # Create sample data
    sample_attrs = [
        AgentAttribution(
            agent_id='test_agent',
            aligned_trades=10,
            aligned_wins=8,
            contribution_score=0.9
        )
    ]
    
    regime_probs = {'trending': 0.8, 'ranging': 0.2}
    
    adj_high = optimizer_high_lr._compute_probabilistic_adjustments(sample_attrs, regime_probs)
    adj_low = optimizer_low_lr._compute_probabilistic_adjustments(sample_attrs, regime_probs)
    
    # Higher learning rate should produce larger adjustments
    assert abs(adj_high['test_agent']) >= abs(adj_low['test_agent'])


def test_optimizer_empty_adjustments(tmp_path):
    '''Test optimizer with no meaningful adjustments.'''
    optimizer = RegimeWeightOptimizer(config_dir=tmp_path)
    
    # Create attributions with no trades
    empty_attrs = [
        AgentAttribution(
            agent_id='agent_1',
            aligned_trades=0,
            aligned_wins=0,
            contribution_score=0.0
        )
    ]
    
    adjustments = optimizer._compute_adjustments(empty_attrs)
    assert adjustments == {}  # Should return empty dict when no meaningful adjustments


def test_filter_by_regime_exact_match():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    attrs = [
        AgentAttribution(agent_id="a", aligned_trades=3, aligned_wins=2, contribution_score=0.5, regime="trending"),
        AgentAttribution(agent_id="b", aligned_trades=3, aligned_wins=1, contribution_score=0.2, regime="ranging"),
    ]
    trending = optimizer._filter_by_regime(attrs, "trending")
    assert [a.agent_id for a in trending] == ["a"]
    ranging = optimizer._filter_by_regime(attrs, "ranging")
    assert [a.agent_id for a in ranging] == ["b"]


def test_filter_by_regime_empty_label_returns_all():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    attrs = [
        AgentAttribution(agent_id="a", aligned_trades=3, aligned_wins=2, contribution_score=0.5),
        AgentAttribution(agent_id="b", aligned_trades=3, aligned_wins=1, contribution_score=0.2),
    ]
    assert optimizer._filter_by_regime(attrs, "trending") == attrs


def test_regime_distribution_from_evaluations_prefers_carried():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    evs = [
        Evaluation(
            trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
            regime="trending",
            regime_probability={"trending": 0.7, "ranging": 0.3},
        ),
    ]
    dist = optimizer._regime_distribution_from_evaluations(evs, fallback="ranging")
    assert dist == {"trending": 0.7, "ranging": 0.3}


def test_regime_distribution_from_evaluations_falls_back_to_single_hot():
    optimizer = RegimeWeightOptimizer(min_trades=1)
    evs = [
        Evaluation(
            trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
            regime="trending",
        ),
    ]
    dist = optimizer._regime_distribution_from_evaluations(evs, fallback="trending")
    assert dist == {"trending": 1.0}


@pytest.mark.asyncio
async def test_propose_update_flag_on_builds_distribution(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        "ranging:\n  technical: 0.5\n  flow: 0.5\n",
        encoding="utf-8",
    )
    optimizer = RegimeWeightOptimizer(config_dir=config_dir, min_trades=1, use_probabilities=True)
    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(agent_id="technical", aligned_trades=2, aligned_wins=2, contribution_score=0.5, regime="trending"),
        ],
    )
    patch = await optimizer.propose_update([ev], regime="trending", dry_run=True)
    assert isinstance(patch.regime, str)
    assert "probability-weighted" in patch.message or "probability" in patch.message.lower()


@pytest.mark.asyncio
async def test_propose_update_flag_off_keeps_single_regime(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        "ranging:\n  technical: 0.5\n  flow: 0.5\n",
        encoding="utf-8",
    )
    optimizer = RegimeWeightOptimizer(config_dir=config_dir, min_trades=1, use_probabilities=False)
    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=True, pnl_pct=0.02, success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(agent_id="technical", aligned_trades=2, aligned_wins=2, contribution_score=0.5, regime="trending"),
        ],
    )
    patch = await optimizer.propose_update([ev], regime="trending", dry_run=True)
    assert patch.regime == "trending"
