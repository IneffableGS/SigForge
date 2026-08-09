from sigforge.application.factory import build_dry_run_app
from sigforge.core.config.settings import EnvSettings


def test_build_dry_run_app_mode_and_no_real_order(tmp_path, binance_fake_demo_credentials):
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
    )
    assert app.mode == "dry_run"


def test_build_dry_run_app_with_execution_sets_context(tmp_path, monkeypatch):
    """S2 patch: dry-run execution defaults to Binance DEMO environment;
    allow_real_order stays False (dry-run semantics unchanged)."""
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "dry-run-fake-demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "dry-run-fake-demo-secret")
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=True,
    )
    assert app.mode == "dry_run"
    assert app.mode_runtime is not None
    ctx = app.mode_runtime.context
    assert ctx.allow_real_order is False
    assert ctx.mode.value == "dry_run"
    # Default execution environment is DEMO (demo-fapi endpoint).
    urls = app.pipeline.exchange.raw.urls["api"]
    assert urls["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
