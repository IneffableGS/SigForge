"""Authority isolation audit: pilot never touches certification/promotion."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.pilot.context import PilotPhase


_PILOT_DIR = Path("src/sigforge/pilot")

# Modules the pilot package must never import (certification/promotion domain).
_FORBIDDEN_IMPORTS = (
    "trade_service",
    "strategy_engine.engine",
    "strategy_candidate",
    "first_order_authorization",
    "small_live_readiness",
    "promotion",
    "opportunity_service",
    "candidate_lifecycle",
    "candidate_authorization",
)

# Frozen domain dirs that must never import the pilot.
_FROZEN_DIRS = (
    Path("src/sigforge/application"),
    Path("src/sigforge/layer5_execution"),
    Path("src/sigforge/contracts"),
    Path("src/sigforge/layer7_evolution"),
)


def _iter_py_files(root: Path):
    for path in root.rglob("*.py"):
        yield path


def test_pilot_package_never_imports_certification_promotion_domain():
    for path in _iter_py_files(_PILOT_DIR):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if not (stripped.startswith("import ") or stripped.startswith("from ")):
                continue
            for forbidden in _FORBIDDEN_IMPORTS:
                assert forbidden not in stripped, (
                    f"{path}: forbidden import {forbidden!r}: {stripped}"
                )


def test_frozen_domains_never_import_pilot():
    for root in _FROZEN_DIRS:
        for path in _iter_py_files(root):
            text = path.read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                if "sigforge.pilot" in line or "from sigforge import pilot" in line:
                    raise AssertionError(f"{path}: frozen domain imports pilot: {line}")


def test_pilot_evidence_isolation_scan():
    evidence_file = _PILOT_DIR / "evidence.py"
    evidence_text = evidence_file.read_text(encoding="utf-8")
    assert "promotion_stage" in evidence_text  # rejected key, never a write
    assert "promotion_state" in evidence_text
    assert "FORBIDDEN_KEYS" in evidence_text
    # Outside evidence.py, the word "promotion" must never appear at all.
    for path in _iter_py_files(_PILOT_DIR):
        if path.name == "evidence.py":
            continue
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            assert "promotion" not in line.lower(), (
                f"{path}: promotion must not appear outside evidence.py: {line}"
            )


def test_pilot_has_no_candidate_or_authorization_authority():
    for path in _iter_py_files(_PILOT_DIR):
        text = path.read_text(encoding="utf-8")
        assert "CERTIFIED_CANDIDATE" not in text
        assert "REAL_TRADING_ELIGIBLE" not in text
        assert "force_open=True" not in text


def test_pilot_phase_enum_has_no_certification_states():
    values = {p.value for p in PilotPhase}
    assert "certified" not in " ".join(values)
    assert "real_trading" not in " ".join(values)


@pytest.mark.parametrize(
    "flag",
    [
        "--auto-confirm",
        "--force",
        "--skip-risk",
        "--skip-hitl",
        "--bypass-readiness",
        "--synthetic-candidate",
    ],
)
def test_cli_has_no_forbidden_flags(flag):
    import argparse

    from sigforge.cli.pilot import register_parsers

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command")
    register_parsers(sub)
    with pytest.raises(SystemExit):
        parser.parse_args(["pilot", "request", flag])


def test_cli_register_and_dispatch_exist():
    import argparse

    from sigforge.cli.pilot import dispatch, register_parsers

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command")
    register_parsers(sub)
    args = parser.parse_args(["pilot", "status", "--json"])
    assert args.command == "pilot"
    assert args.pilot_command == "status"
    assert callable(dispatch)
