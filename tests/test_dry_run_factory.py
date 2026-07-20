from sigforge.application.factory import build_dry_run_app
from sigforge.core.config.settings import EnvSettings


def test_build_dry_run_app_mode_and_no_real_order(tmp_path):
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
    )
    assert app.mode == "dry_run"


def test_build_dry_run_app_with_execution_sets_context(tmp_path, monkeypatch):
    # When with_execution=True and keys present, mode_runtime.context.allow_real_order is False
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=True,
        env=EnvSettings(api_key="k", api_secret="s"),
    )
    assert app.mode == "dry_run"
    assert app.mode_runtime is not None
    ctx = app.mode_runtime.context
    assert ctx.allow_real_order is False
    assert ctx.mode.value == "dry_run"
