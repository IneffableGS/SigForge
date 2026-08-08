"""Production Hardening P1-3: soak profile council agents present and loadable."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = ROOT / "config" / "soak_testnet" / "agents"


def test_soak_agents_dir_exists() -> None:
    assert AGENTS_DIR.is_dir()


def test_all_council_seats_have_agent_definitions() -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(ROOT / "config" / "soak_testnet"))
    seats = settings.council.json_seats
    assert seats, "soak profile must declare council seats"
    for seat in seats:
        path = AGENTS_DIR / f"{seat}.json"
        assert path.is_file(), f"missing agent definition: {path}"


def test_agent_definitions_load() -> None:
    from sigforge.layer4_decision.json_agents.loader import load_agent_definition

    for seat in ("trend_follower", "funding_carry", "onchain_flow"):
        definition = load_agent_definition(seat, agents_dir=str(AGENTS_DIR))
        assert definition.id == seat


def test_soak_ledger_reconcile_interval_configured() -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(str(ROOT / "config" / "soak_testnet"))
    assert settings.execution.ledger_reconcile_interval_sec >= 10
