from __future__ import annotations

from types import SimpleNamespace

from sigforge.application import hitl_gate


def test_default_preflight_uses_canonical_config_and_data_dirs(monkeypatch):
    captured = {}

    def fake_run_live_preflight(*, config_dir, data_dir, **kwargs):
        captured["config_dir"] = config_dir
        captured["data_dir"] = data_dir
        return SimpleNamespace(ok=True)

    monkeypatch.setattr(
        "sigforge.application.live_preflight.run_live_preflight",
        fake_run_live_preflight,
    )
    app = SimpleNamespace(config_dir="config/small_live", data_dir="data/small_live")

    result = hitl_gate._default_preflight(app, "SOL/USDT", "live_credible")

    assert captured["config_dir"] == "config/small_live"
    assert captured["data_dir"] == "data/small_live"
    assert result.ok is True

