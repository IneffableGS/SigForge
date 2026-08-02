"""EvolutionService + config wiring for probabilistic regime updates."""

from __future__ import annotations

import pytest

from sigforge.core.config.settings import EvolutionSettings
from sigforge.layer7_evolution.service import EvolutionService


def test_evolution_settings_default_off():
    settings = EvolutionSettings()
    assert settings.optimizer_use_probabilities is False


@pytest.mark.asyncio
async def test_evolution_service_forwards_flag_to_optimizer(tmp_path):
    service = EvolutionService(
        config_dir=str(tmp_path),
        optimizer_use_probabilities=True,
        optimizer_min_trades=1,
    )
    assert service._optimizer._use_probabilities is True
    assert service._planner._optimizer._use_probabilities is True


@pytest.mark.asyncio
async def test_evolution_service_default_off(tmp_path):
    service = EvolutionService(config_dir=str(tmp_path), optimizer_min_trades=1)
    assert service._optimizer._use_probabilities is False
