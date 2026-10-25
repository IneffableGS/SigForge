"""Deterministic superseding-declaration writer (HG-1 r4).

The writer must inherit every identity field from the superseded declaration, take only
declaration-level values from the caller, fingerprint the canonical payload, verify the
result with the runner's own validation and never overwrite anything.

No network, no order endpoint, no attempt consumption.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/bm_edge_futures_declaration_write.py"
R3 = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json"
REGISTRY = REPO / "docs/registries"
UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
START = datetime(2026, 9, 26, 2, 0, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=24)
IN_WINDOW = START + timedelta(hours=3)


def _writer():
    spec = importlib.util.spec_from_file_location("bm_edge_declaration_write_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def writer(tmp_path, monkeypatch):
    module = _writer()
    # The remaining campaign budget is read from the measurement ledger; pin it to a
    # fixed state (5 consumed attempts, 1 valid sample -> 55 / 49 remaining) instead
    # of the machine's git-ignored data/futures_measurement ledger.
    ledger = tmp_path / "futures_measurement"
    ledger.mkdir()
    (ledger / "attempts.jsonl").write_text(
        "".join(json.dumps({"attempt_id": f"A{i}", "state": "COMPLETE"}) + "\n" for i in range(5)),
        encoding="utf-8",
    )
    (ledger / "evidence.jsonl").write_text(
        json.dumps({"status": "COMPLETE_SAMPLE", "economic_sample": {"net_bps": 1}}) + "\n", encoding="utf-8"
    )
    monkeypatch.setattr(module, "MEASUREMENT_DIR", ledger)
    return module


def _build(module, **overrides):
    params = {
        "superseded_document": json.loads(R3.read_text(encoding="utf-8")),
        "superseded_path": str(R3),
        "window_start": START.isoformat(),
        "window_end": END.isoformat(),
        "authorization_id": "HG-1-SOLUSDT-2",
        "direction": "LONG",
        "maximum_notional": "50",
        "maximum_capital": "50",
        "human_decision": "HG-1 ATTEMPT #2 AUTHORIZATION (test)",
        "dataset_human_decision": "HG-1 ATTEMPT #2 AUTHORIZATION (test)",
        "approved_by": "human-operator",
        "approved_at_utc": "2026-09-26T02:30:00Z",
        "supersedes_reason": "attempt #2 scope and window",
    }
    params.update(overrides)
    return module.build_r4_document(**params)


def test_new_declaration_inherits_identity_and_gets_a_new_fingerprint(writer):
    document, fingerprint = _build(writer)
    r3 = json.loads(R3.read_text(encoding="utf-8"))
    assert fingerprint != r3["t4_fingerprint"]
    assert document["t4_fingerprint"] == fingerprint
    assert document["supersedes"] == {
        "path": str(R3),
        "fingerprint": r3["t4_fingerprint"],
        "reason": "attempt #2 scope and window",
    }
    # inherited identity / governance bindings
    for key in (
        "research_unit_ref",
        "research_unit_lock_sha256",
        "research_unit_identity_sha256",
        "hypothesis_mapping_fingerprint",
        "procedure_identity",
        "inclusion_contract_identity",
        "exclusion_contract_identity",
        "economic_measurement_contract_identity",
        "economic_unit_version",
        "universe_binding_semantics",
        "procedure_contract_version",
    ):
        assert document[key] == r3[key], key
    assert document["canonical_scope"]["symbol_allowlist"] == ["SOLUSDT"]
    assert document["dataset_provenance"]["gate1_dataset_declaration_fingerprint"] == (
        r3["dataset_provenance"]["gate1_dataset_declaration_fingerprint"]
    )
    assert document["dataset_provenance"]["venue_minimum_notional"] == {"SOLUSDT": "5"}
    assert document["dataset_provenance"]["authorization_id"] == "HG-1-SOLUSDT-2"
    assert document["dataset_provenance"]["attempt_cap"] == 1
    assert document["measurement_direction"]["direction"] == "LONG"
    assert document["measurement_direction"]["created_by"] == "human-operator"


def test_written_declaration_passes_the_runner_validation(writer, tmp_path):
    document, fingerprint = _build(writer)
    target = tmp_path / "hg1-solusdt-roundtrip-4.json"
    summary = writer.write_declaration(
        document, path=target, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW, write=True
    )
    assert summary["written"] is True
    assert summary["fingerprint"] == fingerprint
    assert summary["symbol"] == "SOLUSDT"
    assert summary["authorization_id"] == "HG-1-SOLUSDT-2"
    assert summary["direction"] == "LONG"
    assert summary["attempt_cap"] == 1
    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk["t4_fingerprint"] == fingerprint
    # the canonical loader accepts it end to end
    from sigforge.application.futures_declaration_measurement import (
        load_and_validate_declaration,
    )

    scope = load_and_validate_declaration(
        target, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
    )
    assert scope.measurement_direction == "LONG"
    assert scope.authorization_id == "HG-1-SOLUSDT-2"


def test_dry_run_writes_nothing(writer, tmp_path):
    document, _ = _build(writer)
    target = tmp_path / "r4.json"
    summary = writer.write_declaration(
        document, path=target, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
    )
    assert summary["written"] is False
    assert not target.exists()


def test_writer_refuses_to_overwrite_an_existing_declaration(writer, tmp_path):
    document, _ = _build(writer)
    target = tmp_path / "r4.json"
    target.write_text("{}", encoding="utf-8")
    with pytest.raises(writer.DeclarationWriterError, match="DECLARATION_ALREADY_EXISTS"):
        writer.write_declaration(
            document, path=target, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
        )


@pytest.mark.parametrize(
    "override,code",
    [
        ({"window_end": (START + timedelta(hours=23)).isoformat()}, "WINDOW_MUST_BE_EXACTLY_24H"),
        ({"direction": "SIDEWAYS"}, "DIRECTION_INVALID"),
        ({"maximum_notional": "51"}, "MAXIMUM_NOTIONAL_OUT_OF_GOVERNED_RANGE"),
        ({"maximum_capital": "0"}, "MAXIMUM_CAPITAL_OUT_OF_GOVERNED_RANGE"),
        ({"authorization_id": ""}, "AUTHORIZATION_ID_MISSING"),
        ({"approved_by": ""}, "HUMAN_DECISION_OR_APPROVER_MISSING"),
        ({"supersedes_reason": ""}, "SUPERSEDES_REASON_MISSING"),
        # HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION: cap/target >= 1 are
        # legal but can never exceed the remaining unit campaign budget (55 / 49).
        ({"attempt_cap": 0}, "ATTEMPT_CAP_OR_SAMPLE_TARGET_BELOW_ONE"),
        ({"attempt_cap": 56}, "ATTEMPT_CAP_EXCEEDS_REMAINING_UNIT_BUDGET"),
        ({"valid_sample_target": 50}, "SAMPLE_TARGET_EXCEEDS_REMAINING_VALID_BUDGET"),
    ],
)
def test_writer_fails_closed_on_invalid_human_values(writer, override, code):
    with pytest.raises(writer.DeclarationWriterError, match=code):
        _build(writer, **override)


def test_writer_rejects_a_tampered_superseded_declaration(writer):
    r3 = json.loads(R3.read_text(encoding="utf-8"))
    r3["canonical_scope"]["maximum_notional"] = "49"
    with pytest.raises(
        writer.DeclarationWriterError, match="SUPERSEDED_DECLARATION_FINGERPRINT_MISMATCH"
    ):
        _build(writer, superseded_document=r3)


def test_a_not_yet_open_window_may_be_generated_but_is_not_executable(writer, tmp_path):
    """Human rule: a future window can be GENERATED, never quietly executed."""
    document, _ = _build(writer)
    target = tmp_path / "future.json"
    summary = writer.write_declaration(
        document,
        path=target,
        registry_root=REGISTRY,
        unit_dir=UNIT_DIR,
        now=START - timedelta(minutes=5),
        write=True,
    )
    assert summary["window_open"] is False
    assert summary["written"] is True
    assert summary["window_start"].startswith("2026-09-26T02:00:00")
    # ...and the runner still refuses to execute before the window opens
    from sigforge.application.futures_declaration_measurement import (
        DeclarationMeasurementError,
        load_and_validate_declaration,
    )

    with pytest.raises(DeclarationMeasurementError, match="WINDOW_INVALID:not_open"):
        load_and_validate_declaration(
            target,
            registry_root=REGISTRY,
            unit_dir=UNIT_DIR,
            now=START - timedelta(minutes=5),
        )


def test_an_expired_window_is_refused(writer, tmp_path):
    document, _ = _build(writer)
    with pytest.raises(writer.DeclarationWriterError, match="WINDOW_ALREADY_EXPIRED"):
        writer.write_declaration(
            document,
            path=tmp_path / "expired.json",
            registry_root=REGISTRY,
            unit_dir=UNIT_DIR,
            now=END + timedelta(minutes=1),
            write=True,
        )
