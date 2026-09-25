"""Append-only canonical StrategyDecision persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.application.strategy_engine.contract import StrategyDecision


class StrategyDecisionStoreError(RuntimeError):
    """Fail-closed StrategyDecision store error."""


class StrategyDecisionStore:
    def __init__(
        self,
        path: Path | str,
        provenance_resolver: Any | None = None,
    ) -> None:
        self._path = Path(path)
        self._provenance_resolver = provenance_resolver

    def _rows(self) -> list[dict]:
        if not self._path.is_file():
            return []
        rows = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception as exc:  # noqa: BLE001
                raise StrategyDecisionStoreError("STRATEGY_DECISION_STORE_CORRUPT") from exc
            if not isinstance(row, dict) or row.get("kind") != "strategy_decision":
                raise StrategyDecisionStoreError("STRATEGY_DECISION_NON_CANONICAL")
            rows.append(row)
        return rows

    def write(self, decision: StrategyDecision) -> StrategyDecision:
        if not decision.strategy_decision_id:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_ID_MISSING")
        computed_id = fingerprint(decision.canonical_payload())
        if computed_id != decision.strategy_decision_id:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_ID_TAMPERED")
        if decision.strategy_decision_fingerprint != computed_id:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_FINGERPRINT_TAMPERED")
        if not decision.authority_id or not decision.strategy_identity or not decision.strategy_version:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_PROVENANCE_INCOMPLETE")
        if self._provenance_resolver is not None:
            try:
                resolved = (
                    self._provenance_resolver(decision)
                    if callable(self._provenance_resolver)
                    else self._provenance_resolver.resolve(decision)
                )
            except Exception as exc:  # noqa: BLE001 - reverse provenance is fail-closed
                raise StrategyDecisionStoreError(
                    "STRATEGY_DECISION_PROVENANCE_UNRESOLVABLE"
                ) from exc
            if resolved is None or getattr(resolved, "ok", True) is False:
                raise StrategyDecisionStoreError(
                    "STRATEGY_DECISION_PROVENANCE_INCOMPLETE"
                )
        rows = self._rows()
        for row in rows:
            existing = StrategyDecision.from_dict(row["decision"])
            if existing.strategy_decision_id != decision.strategy_decision_id:
                continue
            if existing.canonical_payload() == decision.canonical_payload():
                return existing
            raise StrategyDecisionStoreError("STRATEGY_DECISION_ID_COLLISION")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {"kind": "strategy_decision", "decision": decision.to_dict()},
                    sort_keys=True,
                )
                + "\n"
            )
        return decision

    def find_by_id(self, decision_id: str) -> StrategyDecision:
        matches = [
            StrategyDecision.from_dict(row["decision"])
            for row in self._rows()
            if row["decision"].get("strategy_decision_id") == decision_id
        ]
        if not matches:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_NOT_FOUND")
        if len(matches) > 1:
            raise StrategyDecisionStoreError("STRATEGY_DECISION_AMBIGUOUS")
        return matches[0]
