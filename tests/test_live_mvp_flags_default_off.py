from __future__ import annotations

from sigforge.core.config.settings import ExecutionSettings, SigForgeSettings
from tests.integration.flags import LIVE_MVP_EXECUTION_FLAGS


def test_live_mvp_execution_flags_default_off_on_execution_settings() -> None:
    execution = ExecutionSettings()
    for name in LIVE_MVP_EXECUTION_FLAGS:
        assert getattr(execution, name) is False


def test_live_mvp_execution_flags_default_off_on_sigforge_settings() -> None:
    settings = SigForgeSettings()
    for name in LIVE_MVP_EXECUTION_FLAGS:
        assert getattr(settings.execution, name) is False
