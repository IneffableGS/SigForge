"""T6 Wave A — Decision-Level Provenance v2 contract tests (ADR-0515)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.layer4_decision.provenance import build_provenance_v2
from sigforge.persistence.dependency_fingerprint import declared_dependency_fingerprint
from sigforge.persistence.manifest import build_run_manifest
from sigforge.application.provenance_env import decision_environment_stamp


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        confidence=0.5,
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _v1_block() -> DecisionProvenance:
    return DecisionProvenance(
        decision_id="d-1",
        alpha_ref="ar-1",
        regime="trending",
    )


V2_FIELDS = (
    "dataset_identity",
    "feature_version",
    "model_artifact_hash",
    "regime_version",
    "config_hash",
    "code_version",
    "dependency_fingerprint",
    "random_seed",
    "input_snapshot_hash",
)


def test_decision_provenance_v2_schema_is_additive() -> None:
    block = DecisionProvenance()
    assert block.version == "1"
    for field in V2_FIELDS:
        assert getattr(block, field) is None


def test_build_provenance_v2_preserves_v1_fields() -> None:
    intent = _intent().model_copy(update={"decision_provenance": _v1_block()})
    upgraded = build_provenance_v2(intent)
    block = upgraded.decision_provenance
    assert block is not None
    assert block.version == "2"
    assert block.decision_id == "d-1"
    assert block.alpha_ref == "ar-1"
    assert block.regime == "trending"
    assert block.timezone == "UTC"


def test_build_provenance_v2_marks_missing_fields() -> None:
    intent = _intent().model_copy(update={"decision_provenance": _v1_block()})
    block = build_provenance_v2(intent).decision_provenance
    assert block is not None
    assert block.version == "2"
    missing = set(block.missing_fields)
    assert missing == set(V2_FIELDS)


def test_build_provenance_v2_fills_provided_fields() -> None:
    intent = _intent().model_copy(update={"decision_provenance": _v1_block()})
    block = build_provenance_v2(
        intent,
        dataset_identity={"source": "binance", "window": "2026-08", "fingerprint": "f1"},
        feature_version="fv-1",
        model_artifact_hash="mhash-1",
        regime_version="rv-1",
        config_hash="chash-1",
        code_version="cv-1",
        dependency_fingerprint="dep-1",
        random_seed=42,
        input_snapshot_hash="snap-1",
    ).decision_provenance
    assert block is not None
    assert block.dataset_identity == {"source": "binance", "window": "2026-08", "fingerprint": "f1"}
    assert block.feature_version == "fv-1"
    assert block.model_artifact_hash == "mhash-1"
    assert block.regime_version == "rv-1"
    assert block.config_hash == "chash-1"
    assert block.code_version == "cv-1"
    assert block.dependency_fingerprint == "dep-1"
    assert block.random_seed == 42
    assert block.input_snapshot_hash == "snap-1"
    assert block.missing_fields == []


def test_build_provenance_v2_on_bare_intent() -> None:
    intent = build_provenance_v2(_intent())
    block = intent.decision_provenance
    assert block is not None
    assert block.version == "2"
    assert block.timezone == "UTC"


def test_trade_intent_payload_carries_v2_provenance() -> None:
    intent = build_provenance_v2(
        _intent().model_copy(update={"decision_provenance": _v1_block()}),
        code_version="cv-1",
        dependency_fingerprint="dep-1",
    )
    payload = intent.model_dump(mode="json")
    prov = payload["decision_provenance"]
    assert prov["version"] == "2"
    assert prov["code_version"] == "cv-1"
    assert prov["timezone"] == "UTC"


def test_declared_dependency_fingerprint_deterministic(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname="x"\ndependencies=["pydantic>=2.0"]\n',
        encoding="utf-8",
    )
    a = declared_dependency_fingerprint(pyproject)
    b = declared_dependency_fingerprint(pyproject)
    assert a == b
    assert len(a) == 64

    pyproject.write_text(
        '[project]\nname="x"\ndependencies=["pydantic>=2.0", "requests>=2.0"]\n',
        encoding="utf-8",
    )
    c = declared_dependency_fingerprint(pyproject)
    assert c != a


def test_dependency_fingerprint_missing_pyproject_is_empty(tmp_path: Path) -> None:
    assert declared_dependency_fingerprint(tmp_path / "nope.toml") == ""


def test_manifest_includes_declared_dependency_fingerprint(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "sigforge.yaml").write_text("a: 1\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="x"\ndependencies=["pydantic>=2.0"]\n',
        encoding="utf-8",
    )
    m1 = build_run_manifest(
        root=tmp_path,
        config_files=("config/sigforge.yaml",),
        model_artifact_dir="models",
        schema_files=(),
        mode="paper",
    )
    assert m1["dependency"] == declared_dependency_fingerprint(tmp_path / "pyproject.toml")

    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="x"\ndependencies=["pydantic>=2.1"]\n',
        encoding="utf-8",
    )
    m2 = build_run_manifest(
        root=tmp_path,
        config_files=("config/sigforge.yaml",),
        model_artifact_dir="models",
        schema_files=(),
        mode="paper",
    )
    assert m2["dependency"] != m1["dependency"]
    assert m2["reproducible_hash"] != m1["reproducible_hash"]


def test_decision_environment_stamp_is_utc_with_dependency() -> None:
    stamp = decision_environment_stamp()
    assert stamp["timezone"] == "UTC"
    assert isinstance(stamp.get("dependency_fingerprint"), str)
    assert isinstance(stamp.get("code_version"), str)
