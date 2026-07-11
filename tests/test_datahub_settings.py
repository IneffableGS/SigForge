from pathlib import Path

from sigforge.core.config.settings import SigForgeSettings, load_sigforge_settings


def test_data_cache_ttl_by_kind_defaults_empty():
    s = SigForgeSettings()
    assert s.data_cache_ttl_by_kind == {}


def test_data_cache_ttl_by_kind_roundtrip():
    s = SigForgeSettings(data_cache_ttl_by_kind={"news": 900, "orderbook": 15})
    assert s.data_cache_ttl_by_kind["news"] == 900
    assert s.data_cache_ttl_by_kind["orderbook"] == 15


def test_load_sigforge_settings_data_cache_ttl_by_kind():
    config_dir = Path(__file__).resolve().parents[1] / "config"
    s = load_sigforge_settings(config_dir=config_dir)
    assert s.data_cache_ttl_by_kind["news"] == 900
    assert s.data_cache_ttl_by_kind["orderbook"] == 15
    assert s.data_cache_ttl_by_kind["macro"] == 3600
