"""S4: config/soak_demo profile (retire classic testnet migration)."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOAK_DEMO = ROOT / "config" / "soak_demo"


def test_soak_demo_config_files_exist() -> None:
    for name in (
        "sigforge.yaml",
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        assert (SOAK_DEMO / name).is_file(), name


def test_soak_demo_aux_yamls_parse() -> None:
    for name in (
        "sigforge_risk.yaml",
        "sigforge_regime_weights.yaml",
        "sigforge_regime_models.yaml",
    ):
        data = yaml.safe_load((SOAK_DEMO / name).read_text(encoding="utf-8"))
        assert isinstance(data, dict) and data, name


def test_soak_demo_risk_rule_limits_finite_positive() -> None:
    data = yaml.safe_load((SOAK_DEMO / "sigforge_risk.yaml").read_text(encoding="utf-8"))
    daily = data["max_daily_loss_pct"]
    drawdown = data["max_drawdown_pct"]
    assert isinstance(daily, (int, float)) and daily > 0
    assert isinstance(drawdown, (int, float)) and drawdown > 0


def test_soak_demo_profile_fields() -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(SOAK_DEMO))
    assert settings.profile_role == "trading"
    assert settings.testnet is False
    assert settings.data_market_mode == "mainnet"
    assert settings.execution.ledger_reconcile_interval_sec >= 10
    assert settings.execution.recovery_v0 is True
    assert settings.execution.oms_lifecycle_v0 is True
    assert settings.execution.policy_spine_v1 is True
    assert settings.execution.risk_rules_v0 is True
    assert settings.execution.risk_halting_v0 is True
    assert settings.execution.protector_stops_v0 is True
    assert settings.execution.risk_check_interval_sec >= 10


def test_soak_demo_council_agents_present() -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(SOAK_DEMO))
    seats = settings.council.json_seats
    assert seats
    agents_dir = SOAK_DEMO / settings.council.json_agents_dir
    for seat in seats:
        assert (agents_dir / f"{seat}.json").is_file(), seat


def test_soak_demo_agent_definitions_load() -> None:
    from sigforge.layer4_decision.json_agents.loader import load_agent_definition

    for seat in ("trend_follower", "funding_carry", "onchain_flow"):
        definition = load_agent_definition(
            seat, agents_dir=str(SOAK_DEMO / "agents")
        )
        assert definition.id == seat


def test_soak_demo_build_app_uses_demo_endpoint(tmp_path) -> None:
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.core.secrets.provider import BinanceCredential

    class _FakeProvider:
        def get_credentials(self, environment: BinanceEnvironment):
            assert environment is BinanceEnvironment.DEMO
            return BinanceCredential(
                api_key="soak-demo-key",
                api_secret="soak-demo-secret",
                environment=environment,
                source="BINANCE_DEMO_API_KEY",
            )

    sf = build_app(
        "testnet",
        config_dir=str(SOAK_DEMO),
        data_dir=str(tmp_path / "data"),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
        credential_provider=_FakeProvider(),
    )
    assert sf.pipeline is not None
    urls = sf.pipeline.exchange.raw.urls["api"]
    assert urls["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"


def _parse_admin(argv: list[str]) -> argparse.Namespace:
    from sigforge.cli import admin

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin_group = sub.add_parser("admin")
    admin_sub = admin_group.add_subparsers(dest="admin_command", required=True)
    admin.register_admin_parsers(admin_sub)
    return parser.parse_args(["admin"] + argv)


def test_admin_config_defaults_use_soak_demo() -> None:
    ledger = _parse_admin(["ledger-reconcile"])
    assert ledger.config_dir == "config/soak_demo"
    assert ledger.data_dir == "data/soak_testnet_v2"
    fill = _parse_admin(["fill-correction", "--fill-id", "f", "--reason", "r", "--source", "s"])
    assert fill.config_dir == "config/soak_demo"
    tick = _parse_admin(["online-adaptation-tick"])
    assert tick.config_dir == "config/soak_demo"


def test_integrations_marks_testnet_retired() -> None:
    text = (ROOT / "config" / "integrations.yaml").read_text(encoding="utf-8")
    assert "BINANCE_TESTNET_API_KEY" in text
    assert "RETIRED" in text or "retired" in text


def test_env_example_no_active_testnet_credential_section() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "BINANCE_TESTNET_API_KEY=" not in text
