from pathlib import Path

from sigforge.application.factory import _resolve_signal_bridge_path
from sigforge.core.config.settings import ExecutionFreqtradeSettings, SigForgeSettings


def _settings(signal_bridge: str) -> SigForgeSettings:
    return SigForgeSettings(
        execution={
            "backend": "freqtrade",
            "freqtrade": ExecutionFreqtradeSettings(signal_bridge=signal_bridge),
        }
    )


def test_resolve_signal_bridge_path_repo_relative():
    data_dir = Path("data")
    settings = _settings("data/sigforge_signals.db")
    assert _resolve_signal_bridge_path(settings, data_dir) == Path("data/sigforge_signals.db")


def test_resolve_signal_bridge_path_basename_under_data_dir():
    data_dir = Path("data")
    settings = _settings("sigforge_signals.db")
    assert _resolve_signal_bridge_path(settings, data_dir) == Path("data/sigforge_signals.db")


def test_resolve_signal_bridge_path_absolute_unchanged(tmp_path):
    abs_path = tmp_path / "bridge.db"
    settings = _settings(str(abs_path))
    assert _resolve_signal_bridge_path(settings, Path("data")) == abs_path


def test_get_bridge_path_matches_factory_resolver():
    from sigforge.application.freqtrade_worker import get_bridge_path

    settings = _settings("data/sigforge_signals.db")
    assert get_bridge_path(settings) == Path("data/sigforge_signals.db")
