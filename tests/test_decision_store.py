"""K4/K13/K14: DecisionStore append-only semantics + canonical-only parsing."""

from __future__ import annotations

import json

import pytest

from sigforge.application.decision_store import (
    DecisionStore,
    DecisionStoreError,
)
from sigforge.application.research_certification import evaluate_certification
from tests.certauth_helpers import valid_authority_package


def _store(tmp_path):
    return DecisionStore([tmp_path])


def _decision():
    return evaluate_certification(valid_authority_package())


def test_write_then_find_by_ref(tmp_path) -> None:
    store = _store(tmp_path)
    decision = _decision()
    target = tmp_path / "certification_decision.json"
    store.write(decision, target)
    found = store.find_by_ref(decision.decision_id)
    assert found.decision_id == decision.decision_id


def test_missing_artifact_fails_closed(tmp_path) -> None:
    store = _store(tmp_path)
    with pytest.raises(DecisionStoreError) as exc:
        store.find_by_ref("f" * 64)
    assert "NOT_FOUND" in str(exc.value)


def test_same_decision_id_is_idempotent(tmp_path) -> None:
    """K13: re-running the same decision must never overwrite or duplicate."""
    store = _store(tmp_path)
    decision = _decision()
    target = tmp_path / "certification_decision.json"
    store.write(decision, target)
    first = target.read_text(encoding="utf-8")
    store.write(decision, target)  # idempotent
    assert target.read_text(encoding="utf-8") == first


def test_different_decision_id_refused(tmp_path) -> None:
    """K13: append-only violation - never overwrite a different decision."""
    store = _store(tmp_path)
    target = tmp_path / "certification_decision.json"
    store.write(_decision(), target)
    other = evaluate_certification(
        valid_authority_package(hypothesis_id="H-OTHER")
    )
    with pytest.raises(FileExistsError):
        store.write(other, target)


def test_private_schema_artifact_is_invisible(tmp_path) -> None:
    """K14: legacy/private decision reports are NOT canonical decisions."""
    legacy = {
        "certified_candidate": True,
        "final_state": "CERTIFIED_CANDIDATE",
        "decision_tree": [{"case": "A", "result": "PASS"}],
        "evidence_chain_recheck": {"1": True},
        "execution_blocked": False,
        "real_trading_eligible": False,
    }
    (tmp_path / "certification_decision.json").write_text(
        json.dumps(legacy, indent=2), encoding="utf-8"
    )
    store = _store(tmp_path)
    with pytest.raises(DecisionStoreError) as exc:
        store.find_by_ref("f" * 64)
    assert "NOT_FOUND" in str(exc.value)


def test_malformed_json_is_invisible(tmp_path) -> None:
    (tmp_path / "certification_decision.json").write_text("not json", encoding="utf-8")
    store = _store(tmp_path)
    with pytest.raises(DecisionStoreError):
        store.find_by_ref("f" * 64)


def test_empty_store_rejected() -> None:
    with pytest.raises(DecisionStoreError):
        DecisionStore([])
