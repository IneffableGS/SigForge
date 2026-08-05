"""small_live profile content + build + data isolation (approved design spec)."""
from __future__ import annotations

from pathlib import Path

from sigforge.application.factory import build_live_app
from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

REPO_ROOT = Path(__file__).resolve().parents[1]
SMALL_LIVE_CONFIG = REPO_ROOT / "config" / "small_live"

SAFETY_FLAGS = (
    "mode_runtime_v0",
    "oms_lifecycle_v0",
    "execution_quote_v0",
    "risk_guard_v0",
    "fill_immutable_v0",
    "outcome_lifecycle_v0",
    "approval_expired_v0",
    "kill_switch_v0",
    "adapter_idempotency_v0",
    "recovery_v0",
    "native_alpha_projection_v0",
    "emergency_gate_v0",
    "ops_gate_phases_v0",
    "capital_thin_limits_v0",
)


def _tree(path: Path) -> dict[str, int]:
    return {
        str(p.relative_to(path)): p.stat().st_size
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


def test_small_live_four_yaml_files_exist():
    for name in (
        "sigforge.yaml",
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        assert (SMALL_LIVE_CONFIG / name).is_file(), name


def test_small_live_profile_safety_deltas():
    settings = load_sigforge_settings(SMALL_LIVE_CONFIG)
    exec_cfg = settings.execution
    assert exec_cfg.backend == "native"
    assert exec_cfg.auto_confirm_modes == []
    for flag in SAFETY_FLAGS:
        assert getattr(exec_cfg, flag) is True, flag
    assert settings.testnet is False
    assert settings.live_capital_min_usdt == 100.0
    assert settings.live_capital_max_usdt == 200.0
    assert settings.symbols == ["BTC/USDT"]
    ops = settings.alpha.ops_gate
    assert ops.enabled is True
    assert ops.force_open is False
    assert ops.require_ft_health is False
    assert ops.soft_block_modes == ["live"]


def test_small_live_profile_isolation_deltas():
    settings = load_sigforge_settings(SMALL_LIVE_CONFIG)
    dp = settings.data_providers
    assert dp.santiment.enabled is False
    assert dp.derivatives_extra_enabled is False
    assert settings.observability.analysis_trace.enabled is False


def test_build_live_app_uses_small_live_profile(tmp_path):
    data_dir = tmp_path / "small_live_data"
    app = build_live_app(
        config_dir=str(SMALL_LIVE_CONFIG),
        data_dir=str(data_dir),
        env=EnvSettings(api_key="k", api_secret="s", testnet=True),
    )
    assert app.mode == "live"
    assert app.settings.execution.backend == "native"
    assert app.pipeline is not None
    assert app.pipeline.signal_bridge is None
    assert type(app.pipeline.oms.exchange).__name__ == "BinanceExchange"


def test_small_live_build_confinement(tmp_path):
    config_before = _tree(SMALL_LIVE_CONFIG)
    data_dir = tmp_path / "small_live_data"
    build_live_app(
        config_dir=str(SMALL_LIVE_CONFIG),
        data_dir=str(data_dir),
        env=EnvSettings(api_key="k", api_secret="s", testnet=True),
    )
    assert _tree(SMALL_LIVE_CONFIG) == config_before
    assert data_dir.is_dir()
    outside = [
        str(p) for p in tmp_path.rglob("*") if "small_live_data" not in str(p)
    ]
    assert outside == []
