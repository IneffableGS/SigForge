import pytest

from sigforge.core.config.center import ConfigCenter


@pytest.fixture()
def config_dir(tmp_path):
    (tmp_path / "app.yaml").write_text("max_leverage: 3\nsymbols:\n  - BTC/USDT\n", encoding="utf-8")
    return tmp_path


def test_load_returns_parsed_yaml(config_dir):
    center = ConfigCenter(config_dir)
    data = center.load("app")
    assert data["max_leverage"] == 3
    assert data["symbols"] == ["BTC/USDT"]


def test_load_is_cached(config_dir):
    center = ConfigCenter(config_dir)
    first = center.load("app")
    (config_dir / "app.yaml").write_text("max_leverage: 99\n", encoding="utf-8")
    second = center.load("app")
    assert second["max_leverage"] == 3  # served from cache
    assert first is second


def test_reload_invalidates_cache(config_dir):
    center = ConfigCenter(config_dir)
    center.load("app")
    (config_dir / "app.yaml").write_text("max_leverage: 99\n", encoding="utf-8")
    center.reload("app")
    assert center.load("app")["max_leverage"] == 99


def test_missing_file_raises(config_dir):
    center = ConfigCenter(config_dir)
    with pytest.raises(FileNotFoundError):
        center.load("does_not_exist")
