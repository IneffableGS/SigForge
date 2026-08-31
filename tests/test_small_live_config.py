"""Production Hardening Phase 3: small_live profile skeleton + isolation."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SMALL_LIVE = ROOT / "config" / "small_live"

REQUIRED_FLAGS = (
    "mode_runtime_v0",
    "oms_lifecycle_v0",
    "execution_quote_v0",
    "risk_guard_v0",
    "policy_spine_v1",
    "risk_rules_v0",
    "risk_halting_v0",
    "protector_stops_v0",
    "fill_immutable_v0",
    "outcome_lifecycle_v0",
    "approval_expired_v0",
    "kill_switch_v0",
    "adapter_idempotency_v0",
    "recovery_v0",
    "submission_ledger_v0",
    "native_alpha_projection_v0",
    "emergency_gate_v0",
    "ops_gate_phases_v0",
    "capital_thin_limits_v0",
)


def test_small_live_config_files_exist() -> None:
    for name in (
        "sigforge.yaml",
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        assert (SMALL_LIVE / name).is_file(), f"missing {name}"


def test_small_live_profile_fields() -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(SMALL_LIVE))
    assert settings.profile_role == "trading"
    assert settings.testnet is False
    assert settings.live_capital_min_usdt == 100.0
    assert settings.live_capital_max_usdt == 200.0
    assert list(settings.symbols) == ["SOL/USDT"]
    assert settings.execution.backend == "native"
    assert settings.execution.auto_confirm_modes == []
    assert settings.alpha.ops_gate.force_open is False
    assert settings.execution.ledger_reconcile_interval_sec >= 10
    for flag in REQUIRED_FLAGS:
        assert getattr(settings.execution, flag) is True, flag
    assert settings.execution.risk_check_interval_sec >= 10


def test_small_live_auxiliary_yamls_parse() -> None:
    for name in (
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        data = yaml.safe_load((SMALL_LIVE / name).read_text(encoding="utf-8"))
        assert isinstance(data, dict) and data


def _fake_provider():
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    return BinanceCredentialProvider(
        environ={
            "BINANCE_MAINNET_API_KEY": "small-live-key",
            "BINANCE_MAINNET_API_SECRET": "small-live-secret",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )


def test_build_live_app_uses_tmp_data_dir_only(tmp_path) -> None:
    from sigforge.application.data_isolation import (
        diff_isolation,
        snapshot_isolation,
    )
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment

    before = snapshot_isolation(ROOT)
    data_dir = tmp_path / "small_live"
    sf = build_app(
        "live",
        config_dir=str(SMALL_LIVE),
        data_dir=str(data_dir),
        with_execution=True,
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
        credential_provider=_fake_provider(),
    )
    after = snapshot_isolation(ROOT)

    assert sf.mode == "live"
    assert sf.binance_environment == BinanceEnvironment.MAINNET
    assert sf.pipeline is not None
    assert sf.data_dir.resolve() == data_dir.resolve()
    assert diff_isolation(before, after) == {
        "changed": [],
        "added": [],
        "removed": [],
    }
    # Runtime artifacts land in the isolated data dir, not the repo data/.
    assert (data_dir / "sigforge.db").exists()


def test_small_live_isolation_deltas() -> None:
    """Approved design §4/§5: CWD-relative providers must be disabled so a
    small_live runtime never writes outside data/small_live."""
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(SMALL_LIVE))
    dp = settings.data_providers
    assert dp.santiment.enabled is False
    assert dp.derivatives_extra_enabled is False
    assert settings.observability.analysis_trace.enabled is False


def test_build_live_app_uses_binance_adapter(tmp_path) -> None:
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.layer5_execution.exchange.binance import BinanceExchange

    sf = build_app(
        "live",
        config_dir=str(SMALL_LIVE),
        data_dir=str(tmp_path / "data2"),
        with_execution=True,
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
        credential_provider=_fake_provider(),
    )
    assert isinstance(sf.pipeline.exchange, BinanceExchange)
