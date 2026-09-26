"""Canonical StrategyDefinition registration caller (CORE-CONVERGENCE SG-02).

SG-02 makes the Canonical Strategy Definition the SOURCE of strategy_identity
and strategy_version. Every value must come from the human-authored file, so
these tests pin that nothing is inferred, that the catalog write is append-only
and idempotent, and that no authority is granted.
"""

from __future__ import annotations

import argparse
import json

import pytest

from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
from sigforge.cli import admin as admin_cli
from sigforge.cli.admin_alpha_commands import cmd_strategy_definition_register

DEFINITION = {
    "strategy_lineage_id": "lineage-human-spec",
    "strategy_version": "v1",
    "decision_definition": {"action": "directional_edge"},
    "parameters": {"horizon": 6, "symbol": "BTC/USDT"},
    "feature_dependency_identity": "features-human-spec-v1",
    "model_dependency_identity": "model-human-spec-v1",
    "source_hypothesis_ref": "hyp-human-spec",
}


def _args(tmp_path, *, file, registry=None):
    return argparse.Namespace(
        file=str(file),
        registry=str(registry or (tmp_path / "strategy_definitions.jsonl")),
        json=True,
    )


def _write(tmp_path, document) -> "object":
    path = tmp_path / "definition.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    admin = sub.add_parser("admin")
    admin_sub = admin.add_subparsers(dest="admin_command", required=True)
    admin_cli.register_admin_parsers(admin_sub)
    return parser


def test_parser_wires_the_command_with_a_required_file(tmp_path) -> None:
    args = _parser().parse_args(
        ["admin", "strategy-definition-register", "--file", "definition.json"]
    )
    assert args.registry == "config/production/strategy_definitions.jsonl"
    assert args.file == "definition.json"
    with pytest.raises(SystemExit):
        _parser().parse_args(["admin", "strategy-definition-register"])


def test_human_definition_is_registered_and_resolvable(tmp_path, capsys) -> None:
    source = _write(tmp_path, DEFINITION)
    registry_path = tmp_path / "strategy_definitions.jsonl"
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 0

    payload = json.loads(capsys.readouterr().out)
    registry = StrategyDefinitionRegistry(registry_path)
    stored = registry.resolve_identity_version(
        payload["strategy_identity"], "v1"
    )
    assert payload["strategy_identity"] == stored.strategy_identity
    assert payload["strategy_version"] == "v1"
    assert stored.source_hypothesis_ref == "hyp-human-spec"
    assert stored.parameters["symbol"] == "BTC/USDT"
    assert registry.resolve(payload["strategy_version_ref"]) == stored


def test_strategy_identity_tracks_definition_content(tmp_path, capsys) -> None:
    first = _write(tmp_path, DEFINITION)
    assert cmd_strategy_definition_register(_args(tmp_path, file=first)) == 0
    baseline = json.loads(capsys.readouterr().out)

    other_dir = tmp_path / "other"
    other_dir.mkdir()
    changed = _write(
        other_dir, {**DEFINITION, "parameters": {"horizon": 12, "symbol": "BTC/USDT"}}
    )
    assert (
        cmd_strategy_definition_register(_args(other_dir, file=changed)) == 0
    )
    changed_payload = json.loads(capsys.readouterr().out)

    assert changed_payload["strategy_identity"] != baseline["strategy_identity"]
    assert changed_payload["strategy_version_ref"] != baseline["strategy_version_ref"]


def test_registration_is_idempotent(tmp_path, capsys) -> None:
    source = _write(tmp_path, DEFINITION)
    registry_path = tmp_path / "strategy_definitions.jsonl"
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 0
    first = json.loads(capsys.readouterr().out)
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 0
    second = json.loads(capsys.readouterr().out)

    assert first == second
    rows = [
        line
        for line in registry_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 1


def test_each_canonical_version_ref_resolves_exactly_one_definition(
    tmp_path, capsys
) -> None:
    """SG-02: identity is content-derived, so a changed definition is a NEW
    canonical version even when the human version label is unchanged, and every
    strategy_version_ref keeps resolving to exactly one definition."""
    source = _write(tmp_path, DEFINITION)
    registry_path = tmp_path / "strategy_definitions.jsonl"
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 0
    first = json.loads(capsys.readouterr().out)

    changed = _write(
        tmp_path, {**DEFINITION, "decision_definition": {"action": "other"}}
    )
    assert cmd_strategy_definition_register(_args(tmp_path, file=changed)) == 0
    second = json.loads(capsys.readouterr().out)

    assert second["strategy_version"] == "v1"
    assert second["strategy_identity"] != first["strategy_identity"]
    assert second["strategy_version_ref"] != first["strategy_version_ref"]

    registry = StrategyDefinitionRegistry(registry_path)
    assert registry.resolve(first["strategy_version_ref"]).strategy_lineage_id == (
        "lineage-human-spec"
    )
    assert registry.resolve(second["strategy_version_ref"]).strategy_lineage_id == (
        "lineage-human-spec"
    )
    rows = [
        line
        for line in registry_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 2


def test_registration_never_writes_an_authority(tmp_path) -> None:
    source = _write(tmp_path, DEFINITION)
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 0
    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert written == {"definition.json", "strategy_definitions.jsonl"}


@pytest.mark.parametrize(
    "document",
    [
        {},
        {**DEFINITION, "decision_definition": {}},
        {**DEFINITION, "parameters": {}},
        "not-a-document",
    ],
)
def test_invalid_document_is_refused_without_writing(tmp_path, capsys, document) -> None:
    source = _write(tmp_path, document)
    assert cmd_strategy_definition_register(_args(tmp_path, file=source)) == 2
    assert "ERROR" in capsys.readouterr().out
    assert not (tmp_path / "strategy_definitions.jsonl").exists()


def test_unreadable_file_is_refused(tmp_path, capsys) -> None:
    assert (
        cmd_strategy_definition_register(
            _args(tmp_path, file=tmp_path / "missing.json")
        )
        == 2
    )
    assert "unreadable" in capsys.readouterr().out
