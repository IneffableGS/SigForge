from sigforge.core.config.settings import AlertSettings, load_sigforge_settings


def test_alert_settings_defaults():
    s = AlertSettings()
    assert s.enabled is True
    assert s.min_confidence == 0.60
    assert s.cooldown_minutes == 30
    assert s.poll_interval_sec == 1800
    assert s.run_on_serve is True
    assert s.scan_mode == "lite"


def test_sigforge_yaml_loads_alerts(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sigforge.yaml").write_text(
        "alerts:\n  min_confidence: 0.7\nui:\n  debounce_ms: 1500\n",
        encoding="utf-8",
    )
    raw = load_sigforge_settings(config_dir=cfg)
    assert raw.alerts.min_confidence == 0.7
    assert raw.ui.debounce_ms == 1500
