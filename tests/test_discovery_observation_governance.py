"""Phase 8.1A-1: pre-LOCK discovery observation governance tests.

Observation/exploration layers are research-plane evidence ONLY. They must
never produce AlphaEvidence, HypothesisEvidence, CertificationDecision,
Candidate, StrategyAuthority, or any trading input. The certification and
execution planes stay untouched.
"""

from __future__ import annotations

import ast
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.discovery_observation import (
    DiscoveryObservation,
    build_discovery_observation,
    load_discovery_observation,
    write_discovery_observation,
)
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    ExplorationLockedError,
    append_exploration,
    build_multiplicity_status,
    exploration_summary,
)


def _facts(**overrides) -> dict:
    base = {
        "utc_day": "2026-09-07",
        "unit_id": "H-BBO-CD-BTCUSDT-H6",
        "symbol": "BTCUSDT",
        "source": "binance-official-ws",
        "window_start": "2026-09-07T00:00:00Z",
        "window_end": "2026-09-07T23:59:59.999Z",
        "raw_message_count": 1_300_000,
        "expected_coverage": 1.0,
        "observed_coverage": 1.0,
        "completeness": 1.0,
        "first_ts": "2026-09-07T00:00:00.100Z",
        "last_ts": "2026-09-07T23:59:59.900Z",
        "heartbeat_status": "HEALTHY",
        "reconnect_attempts": 0,
        "clock_status": "SYNCED",
        "data_integrity_status": "PASS",
        "source_config_contract_fingerprint": "8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8",
        "raw_evidence_ref": "manifests/2026-09-07.json",
        "descriptive_stats": {
            "spread_bps_mean": 0.18,
            "mid_price_mean": 100_000.0,
            "quote_imbalance_mean": 0.02,
        },
    }
    base.update(overrides)
    return base


def _exploration(**overrides) -> dict:
    base = {
        "exploration_id": "expl-1",
        "unit_id": "H-BBO-CD-BTCUSDT-H6",
        "utc_day": "2026-09-07",
        "description": "exploratory conditional forward-return check",
        "outcome": "SUCCESS",
        "tests_conducted": 1,
        "parameters": {
            "feature": "quote_imbalance_mean",
            "direction": "long",
            "horizon": "h6",
            "threshold": 0.01,
        },
        "exploratory_stat": {
            "estimate_bps": 12.3,
            "stat_kind": "EXPLORATORY",
        },
    }
    base.update(overrides)
    return base


def test_a_observation_can_be_recorded(tmp_path) -> None:
    record = build_discovery_observation(**_facts())
    assert record.status == "OBSERVATION"
    written = write_discovery_observation(record, tmp_path)
    assert written.exists()
    loaded = load_discovery_observation(written)
    assert loaded.utc_day == "2026-09-07"
    assert loaded.raw_message_count == 1_300_000


def test_a2_observation_fingerprint_is_content_deterministic() -> None:
    one = build_discovery_observation(**_facts())
    two = build_discovery_observation(**_facts())
    assert one.observation_fingerprint == two.observation_fingerprint


def test_a3_observation_is_immutable(tmp_path) -> None:
    record = build_discovery_observation(**_facts())
    write_discovery_observation(record, tmp_path)
    with pytest.raises(FileExistsError):
        write_discovery_observation(record, tmp_path)


def test_a4_tampered_observation_fails_closed(tmp_path) -> None:
    written = write_discovery_observation(
        build_discovery_observation(**_facts()), tmp_path
    )
    body = json.loads(written.read_text(encoding="utf-8"))
    body["observed_coverage"] = 0.99
    written.write_text(json.dumps(body, sort_keys=True), encoding="utf-8")
    with pytest.raises(ValueError):
        load_discovery_observation(written)


def test_b_observation_has_no_formal_alpha_semantics() -> None:
    record = build_discovery_observation(**_facts())
    dumped = record.to_dict()
    serialized = json.dumps(dumped, sort_keys=True)
    for forbidden in (
        "alpha",
        "net_edge",
        "ci_low",
        "ci_high",
        "direction",
        "certified",
        "candidate",
        "strategy_authority",
    ):
        assert forbidden not in serialized
    assert record.kind == "DISCOVERY_OBSERVATION"


def test_c_exploration_is_not_formal_alpha(tmp_path) -> None:
    record = ExplorationRecord.from_dict(_exploration())
    path = tmp_path / "multiplicity_ledger.jsonl"
    append_exploration(record, path)
    summary = exploration_summary(path)
    assert summary["tests_conducted"] == 1
    assert record.kind == "EXPLORATION"
    assert record.exploratory_stat["stat_kind"] == "EXPLORATORY"


def test_d_multiplicity_counts_all_attempts_including_failures(tmp_path) -> None:
    path = tmp_path / "multiplicity_ledger.jsonl"
    append_exploration(
        ExplorationRecord.from_dict(_exploration(exploration_id="a", outcome="SUCCESS")),
        path,
    )
    append_exploration(
        ExplorationRecord.from_dict(
            _exploration(exploration_id="b", outcome="FAILED", tests_conducted=2)
        ),
        path,
    )
    summary = exploration_summary(path)
    assert summary["tests_conducted"] == 3
    assert summary["successes"] == 1
    assert summary["failures"] == 1
    status = build_multiplicity_status(path)
    assert status.tests_conducted == 3


def test_e_no_formal_ci_pre_lock_inside_exploration(tmp_path) -> None:
    with pytest.raises(ValueError):
        ExplorationRecord.from_dict(
            _exploration(
                exploratory_stat={
                    "estimate_bps": 1.0,
                    "stat_kind": "C9-R",
                }
            )
        )
    record = ExplorationRecord.from_dict(_exploration())
    assert "ci_low" not in record.exploratory_stat
    assert "ci_high" not in record.exploratory_stat


def test_f_direction_only_allowed_inside_exploration(tmp_path) -> None:
    record = ExplorationRecord.from_dict(
        _exploration(parameters={"feature": "x", "direction": "short"})
    )
    assert record.parameters["direction"] == "short"
    # Observation layer has no direction field at all.
    obs = build_discovery_observation(**_facts())
    assert "direction" not in obs.to_dict()


def test_g_no_formal_net_edge_pre_lock(tmp_path) -> None:
    with pytest.raises(ValueError):
        ExplorationRecord.from_dict(
            _exploration(
                exploratory_stat={
                    "net_edge": 1.0,
                }
            )
        )
    record = ExplorationRecord.from_dict(_exploration())
    assert "net_edge" not in record.exploratory_stat


def test_h_lock_boundary_closes_exploration(tmp_path) -> None:
    path = tmp_path / "multiplicity_ledger.jsonl"
    append_exploration(
        ExplorationRecord.from_dict(_exploration(exploration_id="pre")), path
    )
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"locked": True}), encoding="utf-8")
    with pytest.raises(ExplorationLockedError):
        append_exploration(
            ExplorationRecord.from_dict(_exploration(exploration_id="post")),
            path,
            lock_marker=lock,
        )
    assert exploration_summary(path)["tests_conducted"] == 1


def test_forbidden_formal_names_rejected_in_exploration() -> None:
    for key in ("net_edge", "ci_low", "ci_high", "alpha", "certified"):
        with pytest.raises(ValueError):
            ExplorationRecord.from_dict(
                _exploration(exploratory_stat={key: 1.0})
            )


def test_invalid_observation_day_rejected() -> None:
    with pytest.raises(ValueError):
        build_discovery_observation(**_facts(utc_day="09-07-2026"))


def test_observation_and_exploration_modules_are_isolated() -> None:
    repo_root = Path(__file__).resolve().parents[1] / "src"
    forbidden_modules = (
        "certification_decision",
        "research_certification",
        "strategy_engine",
        "layer5_execution",
        "trade_service",
        "evidence_envelope",
        "decision_ledger",
        "EvaluationLedger",
        "first_strategy_round_trip",
    )
    for rel in (
        "sigforge/layer7_evolution/research/discovery_observation.py",
        "sigforge/layer7_evolution/research/exploration_accounting.py",
    ):
        tree = ast.parse((repo_root / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for name in forbidden_modules:
                    assert name not in node.module, (
                        f"{rel} must not import {node.module}"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for name in forbidden_modules:
                        assert name not in alias.name


def test_contract_document_has_section_7a() -> None:
    contract = Path(
        __file__  # noqa: F821
    ).resolve().parents[1] / "docs/research/2026-09-05-btc-only-current-data-contract-draft.md"
    text = contract.read_text(encoding="utf-8")
    assert "## 7A. Discovery Observation Semantics" in text
    for marker in ("7A.1", "7A.2", "7A.3", "7A.4"):
        assert marker in text


def test_validation_boundary_contract_text_unchanged() -> None:
    contract = (
        Path(__file__).resolve().parents[1]
        / "docs/research/2026-09-05-btc-only-current-data-contract-draft.md"
    )
    text = contract.read_text(encoding="utf-8")
    assert "Validation 数据 = LOCK 之后的新 clean UTC days" in text


def test_observation_created_at_utc_is_utc() -> None:
    record = build_discovery_observation(**_facts())
    parsed = datetime.fromisoformat(record.created_at_utc)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0
