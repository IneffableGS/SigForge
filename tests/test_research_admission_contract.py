from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    canonical_research_entry,
    resolve_research_requirement,
)
from sigforge.application.hg13_research_run_builder import validate_canonical_entry
from sigforge.application.research_run_store import (
    ResearchRunStore,
    ResearchRunStoreError,
    verify_run_binding,
)
from sigforge.contracts.research_eligibility import EligibilityStatus, EligibilityVerdict
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource


def _bars(count: int = 120) -> list[dict[str, float | int]]:
    return [
        {
            "timestamp": 1_700_000_000_000 + index * 3_600_000,
            "open": 30_000.0 + index,
            "high": 30_002.0 + index,
            "low": 29_999.0 + index,
            "close": 30_001.0 + index,
            "volume": 10.0,
        }
        for index in range(count)
    ]


def _requirements_file(path: Path) -> Path:
    record = {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "research-admission-test",
        "declared_at": "2026-09-29",
        "declared_reason": "isolated test requirement",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    return path


def _admitted_entry(tmp_path: Path):
    requirements_path = _requirements_file(tmp_path / "requirements.jsonl")
    intent = ResearchIntent(
        hypothesis_id="H03",
        symbol="BTC/USDT",
        timeframe="1h",
        bars=120,
        run_root=tmp_path / "entry",
        producer_identity="research-admission-test",
    )
    entry = asyncio.run(
        canonical_research_entry(
            intent,
            source=StaticOHLCVSource(bars=_bars()),
            requirements_path=requirements_path,
        )
    )
    requirement = resolve_research_requirement(
        intent, requirements_path=requirements_path
    )
    return entry, requirement


def test_admitted_run_persists_and_reloads_admission_and_replay_binding(
    tmp_path: Path,
) -> None:
    entry, requirement = _admitted_entry(tmp_path)
    assert entry.admission.admitted
    assert entry.run.replay_manifest_ref == entry.manifest.replay_ref

    store = ResearchRunStore.from_root(entry.run_root / "research_runs")
    loaded = store.find_run(
        entry.run.research_run_id,
        admission=entry.admission,
        requirement=requirement,
        replay_manifest=entry.manifest,
    )

    assert loaded.research_run_id == entry.run.research_run_id
    assert loaded.run_fingerprint == entry.run.run_fingerprint
    assert loaded.admission == entry.admission
    assert loaded.replay_manifest_ref == entry.manifest.replay_ref
    assert loaded.admission_dataset_ref == entry.admission.dataset_ref
    assert loaded.admission_requirement_id == requirement.requirement_id
    assert (
        store.load_sequence(
            entry.sequence.sequence_id,
            requirement=requirement,
            replay_manifest=entry.manifest,
        ).sequence_id
        == entry.sequence.sequence_id
    )


def test_admission_and_replay_bindings_do_not_change_run_identity(
    tmp_path: Path,
) -> None:
    entry, _requirement = _admitted_entry(tmp_path)
    changed_refs = entry.run.model_copy(
        update={
            "admission_dataset_ref": "other-dataset",
            "admission_requirement_id": "other-requirement",
            "replay_manifest_ref": "other-replay",
        }
    )

    assert changed_refs.research_run_id == entry.run.research_run_id
    assert changed_refs.run_fingerprint == entry.run.run_fingerprint
    assert ResearchRun.model_validate(entry.run.model_dump(mode="json"))


def test_duplicate_inputs_follow_existing_run_and_replay_identity(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_root.mkdir()
    second_root.mkdir()
    first, _ = _admitted_entry(first_root)
    second, _ = _admitted_entry(second_root)

    assert second.dataset_identity.dataset_identity_fingerprint == (
        first.dataset_identity.dataset_identity_fingerprint
    )
    assert second.manifest.replay_ref == first.manifest.replay_ref
    assert second.run.research_run_id == first.run.research_run_id
    assert second.run.run_fingerprint == first.run.run_fingerprint


def test_binding_rejects_dataset_requirement_and_replay_mismatches(
    tmp_path: Path,
) -> None:
    entry, requirement = _admitted_entry(tmp_path)
    checks = (
        (
            entry.admission.model_copy(update={"dataset_ref": "other-dataset"}),
            requirement,
            entry.manifest,
        ),
        (
            entry.admission,
            requirement.model_copy(update={"requirement_id": "other-requirement"}),
            entry.manifest,
        ),
        (
            entry.admission.model_copy(update={"replay_manifest_ref": "other-replay"}),
            requirement,
            entry.manifest,
        ),
        (
            entry.admission,
            requirement,
            entry.manifest.model_copy(update={"replay_ref": "other-replay"}),
        ),
        (
            entry.admission,
            requirement,
            entry.manifest.model_copy(update={"dataset_ref": "other-dataset"}),
        ),
        (
            entry.admission,
            requirement.model_copy(update={"required_replay_semantics": False}),
            entry.manifest,
        ),
    )

    for admission, changed_requirement, manifest in checks:
        ok, reasons = verify_run_binding(
            entry.run,
            entry.sequence,
            admission=admission,
            requirement=changed_requirement,
            replay_manifest=manifest,
        )
        assert not ok
        assert reasons


def test_rejected_admission_and_incomplete_new_binding_are_not_canonical(
    tmp_path: Path,
) -> None:
    entry, requirement = _admitted_entry(tmp_path)
    rejected_verdict = EligibilityVerdict(
        dataset_ref=entry.admission.dataset_ref,
        requirement_id=entry.admission.requirement_id,
        status=EligibilityStatus.INELIGIBLE,
        reasons=("TEST_REJECTED",),
    )
    rejected_admission = entry.admission.model_copy(
        update={"verdict": rejected_verdict}
    )

    ok, reasons = verify_run_binding(
        entry.run,
        entry.sequence,
        admission=rejected_admission,
        requirement=requirement,
        replay_manifest=entry.manifest,
    )
    assert not ok
    assert "ADMISSION_NOT_ADMITTED" in reasons

    missing_replay = entry.run.model_copy(update={"replay_manifest_ref": ""})
    ok, reasons = verify_run_binding(
        missing_replay,
        entry.sequence,
        admission=entry.admission,
        requirement=requirement,
        replay_manifest=entry.manifest,
    )
    assert not ok
    assert reasons

    missing_all = entry.run.model_copy(
        update={
            "admission": None,
            "admission_dataset_ref": "",
            "admission_requirement_id": "",
            "replay_manifest_ref": "",
        }
    )
    ok, reasons = verify_run_binding(
        missing_all,
        entry.sequence,
        admission=entry.admission,
        requirement=requirement,
        replay_manifest=entry.manifest,
    )
    assert not ok
    assert reasons

    ok, reasons = validate_canonical_entry(
        request=None,  # type: ignore[arg-type]
        admission=None,  # type: ignore[arg-type]
        requirement=requirement,
        replay_manifest=entry.manifest,
    )
    assert not ok
    assert "ADMISSION_MISSING" in reasons

    ok, reasons = validate_canonical_entry(
        request=None,  # type: ignore[arg-type]
        admission=entry.admission,
        requirement=requirement,
        replay_manifest=None,  # type: ignore[arg-type]
    )
    assert not ok
    assert "REPLAY_MANIFEST_INVALID" in reasons


@pytest.mark.parametrize(
    "tampered",
    (
        {"replay_manifest_ref": "tampered-replay"},
        {"admission_requirement_id": "tampered-requirement"},
        {
            "admission_dataset_ref": "",
            "admission_requirement_id": "",
            "replay_manifest_ref": "",
        },
    ),
)
def test_reload_rejects_tampered_persisted_bindings(
    tmp_path: Path, tampered: dict[str, str]
) -> None:
    entry, requirement = _admitted_entry(tmp_path)
    path = Path(entry.persisted_path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["run"].update(tampered)
    path.write_text(json.dumps(document), encoding="utf-8")

    store = ResearchRunStore.from_root(entry.run_root / "research_runs")
    with pytest.raises(ResearchRunStoreError):
        store.find_run(
            entry.run.research_run_id,
            admission=entry.admission,
            requirement=requirement,
            replay_manifest=entry.manifest,
        )


def test_legacy_unbound_run_stays_readable_and_binding_is_immutable(
    tmp_path: Path,
) -> None:
    entry, requirement = _admitted_entry(tmp_path)
    unbound = entry.run.model_copy(
        update={
            "admission": None,
            "admission_dataset_ref": "",
            "admission_requirement_id": "",
            "replay_manifest_ref": "",
        }
    )
    legacy_store = ResearchRunStore.from_root(tmp_path / "legacy")
    legacy_store.save_run(unbound, entry.sequence)
    assert not legacy_store.find_run(unbound.research_run_id).has_admission_binding
    legacy_path = legacy_store.files()[0]
    legacy_document = json.loads(legacy_path.read_text(encoding="utf-8"))
    legacy_document["run"]["admission_dataset_ref"] = entry.admission.dataset_ref
    legacy_document["run"]["admission_requirement_id"] = requirement.requirement_id
    legacy_path.write_text(json.dumps(legacy_document), encoding="utf-8")
    old_reference_only = legacy_store.find_run(unbound.research_run_id)
    assert not old_reference_only.has_admission_binding

    store = ResearchRunStore.from_root(entry.run_root / "research_runs")
    unchanged = store.save_run(
        entry.run,
        entry.sequence,
        admission=entry.admission,
        requirement=requirement,
        replay_manifest=entry.manifest,
    )
    assert unchanged == Path(entry.persisted_path)

    changed = entry.run.model_copy(update={"replay_manifest_ref": "other-replay"})
    with pytest.raises(ResearchRunStoreError):
        store.save_run(
            changed,
            entry.sequence,
            admission=entry.admission,
            requirement=requirement,
            replay_manifest=entry.manifest,
        )


def test_contract_adds_no_identity_namespace() -> None:
    fields = set(ResearchRun.model_fields)
    assert (
        not {
            "research_intent_id",
            "admission_id",
            "replay_identity",
        }
        & fields
    )
