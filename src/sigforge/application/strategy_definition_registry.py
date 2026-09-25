"""Immutable canonical Strategy Definition catalog (F01)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class StrategyDefinitionRegistryError(RuntimeError):
    """Fail-closed canonical definition registry error."""


class StrategyDefinitionRegistry:
    """Append-only catalog, intentionally distinct from production authority."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def _rows(self) -> list[dict]:
        if not self._path.is_file():
            return []
        rows: list[dict] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if row.get("kind") != "strategy_definition":
                    raise ValueError
                definition = CanonicalStrategyDefinition.model_validate(row["definition"])
                stored_ref = row.get("strategy_version_ref") or definition.strategy_version_ref
            except Exception as exc:  # noqa: BLE001
                raise StrategyDefinitionRegistryError(
                    "STRATEGY_DEFINITION_STORE_CORRUPT"
                ) from exc
            rows.append(
                {
                    "strategy_version_ref": stored_ref,
                    "definition": definition,
                }
            )
        return rows

    def register(
        self, definition: CanonicalStrategyDefinition
    ) -> CanonicalStrategyDefinition:
        ref = definition.strategy_version_ref
        matches = [row for row in self._rows() if row["strategy_version_ref"] == ref]
        if matches:
            if len(matches) > 1:
                payloads = {
                    json.dumps(row["definition"].canonical_payload(), sort_keys=True)
                    for row in matches
                }
                raise StrategyDefinitionRegistryError(
                    "STRATEGY_DEFINITION_REF_COLLISION"
                    if len(payloads) > 1
                    else "STRATEGY_DEFINITION_REF_AMBIGUOUS"
                )
            existing = matches[0]["definition"]
            if existing.strategy_version_ref != ref:
                raise StrategyDefinitionRegistryError(
                    "STRATEGY_DEFINITION_REF_TAMPERED"
                )
            if existing.canonical_payload() == definition.canonical_payload():
                return existing
            raise StrategyDefinitionRegistryError(
                "STRATEGY_DEFINITION_REF_COLLISION"
            )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "kind": "strategy_definition",
                        "strategy_version_ref": ref,
                        "definition": definition.model_dump(mode="json"),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        return definition

    def resolve(self, strategy_version_ref: str) -> CanonicalStrategyDefinition:
        if not strategy_version_ref or not strategy_version_ref.strip():
            raise StrategyDefinitionRegistryError(
                "STRATEGY_DEFINITION_REF_MISSING"
            )
        matches = [
            row
            for row in self._rows()
            if row["strategy_version_ref"] == strategy_version_ref
        ]
        if not matches:
            raise StrategyDefinitionRegistryError(
                "STRATEGY_DEFINITION_NOT_FOUND"
            )
        if len(matches) != 1:
            raise StrategyDefinitionRegistryError(
                "STRATEGY_DEFINITION_REF_AMBIGUOUS"
            )
        if matches[0]["definition"].strategy_version_ref != strategy_version_ref:
            raise StrategyDefinitionRegistryError("STRATEGY_DEFINITION_REF_TAMPERED")
        return matches[0]["definition"]

    def resolve_identity_version(
        self, strategy_identity: str, strategy_version: str
    ) -> CanonicalStrategyDefinition:
        matches = [
            row
            for row in self._rows()
            if row["definition"].strategy_identity == strategy_identity
            and row["definition"].strategy_version == strategy_version
        ]
        if not matches:
            raise StrategyDefinitionRegistryError("STRATEGY_DEFINITION_NOT_FOUND")
        if len(matches) != 1:
            raise StrategyDefinitionRegistryError(
                "STRATEGY_DEFINITION_REF_AMBIGUOUS"
            )
        row = matches[0]
        if row["strategy_version_ref"] != row["definition"].strategy_version_ref:
            raise StrategyDefinitionRegistryError("STRATEGY_DEFINITION_REF_TAMPERED")
        return row["definition"]
