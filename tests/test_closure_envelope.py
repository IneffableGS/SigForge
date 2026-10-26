"""Universe layer Closure Envelope — executable evidence for the I-01 / I-04 / I-09 attacks.

The universe layer entry audit found three required attack items without executable
evidence. Each test below is the smallest thing that fails if the
corresponding universe layer contract breaks:

* filename substitution   — identity is recomputed from artifact bytes, so the
  file name may never decide which artifact a reference resolves to
* machine/environment     — no host information may leak into a canonical
  artifact's bytes or its identity
* clock authority         — the universe layer substrate normalizes given instants and
  never reads a clock of its own
"""

from __future__ import annotations

import inspect
import platform
from pathlib import Path

from sigforge.application.research_result_adapter import (
    research_result_from_validation_run,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts import canonical_serialization as l0
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import ResearchRun, SequenceRef
from sigforge.layer7_evolution.alpha.validation_runner import ValidationRun


def _run() -> ResearchRun:
    return ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="RU-L0",
        lock_sha256="b" * 64,
        dataset_identity=DatasetIdentity(
            dataset_ref="dataset-l0",
            files=(DatasetFileEntry(path="data/a.csv", sha256="a" * 64, bytes=1),),
            lock_sha256="b" * 64,
        ),
        hypothesis_identity=HypothesisIdentity(
            research_unit_ref="RU-L0",
            lock_sha256="b" * 64,
            research_hypothesis_ref="hyp-l0",
            production_hypothesis_id="prod-hyp-l0",
        ),
        economic_unit_version="economic-v1",
        sequence_ref=SequenceRef(sequence_id="c" * 64, sequence_fingerprint="c" * 64),
    )


def _result(run: ResearchRun):
    return research_result_from_validation_run(
        ValidationRun(
            hypothesis_id="hyp-l0",
            measured=1,
            gate_status="passed",
            judgment=None,
            ic_mean=None,
            normalized_ic_mean=None,
            sample_n=0,
            status_after=None,
            reason_primary=None,
            window_returns_source="",
            skipped_reason="",
        ),
        research_run=run,
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-l0",),
        producer_identity="test",
    )


def test_artifact_identity_is_resolved_by_content_not_filename(tmp_path: Path) -> None:
    """I-01/I-04: the store file name is derived from identity, never its source."""
    result = _result(_run())
    store = ResearchResultStore([tmp_path])

    path = store.save(result)
    assert path.name == f"{result.research_result_id}.json"

    substituted = tmp_path / "an-arbitrary-unrelated-name.json"
    path.rename(substituted)
    assert not path.exists()

    resolved = store.find_by_id(result.research_result_id)
    assert resolved.research_result_id == result.research_result_id


def test_canonical_artifact_bytes_ignore_the_host_environment(
    tmp_path: Path, monkeypatch
) -> None:
    """I-04: machine/environment substitution must not reach bytes or identity."""
    monkeypatch.setenv("SIGFORGE_L0_HOST_TAG", "host-a")
    monkeypatch.setattr(platform, "platform", lambda *a, **k: "Host-A")
    monkeypatch.setattr(platform, "node", lambda *a, **k: "node-a")
    first = ResearchResultStore([tmp_path / "first"]).save(_result(_run()))

    monkeypatch.setenv("SIGFORGE_L0_HOST_TAG", "host-b")
    monkeypatch.setattr(platform, "platform", lambda *a, **k: "Host-B")
    monkeypatch.setattr(platform, "node", lambda *a, **k: "node-b")
    second = ResearchResultStore([tmp_path / "second"]).save(_result(_run()))

    assert first.name == second.name
    assert first.read_bytes() == second.read_bytes()


def test_l0_substrate_provides_no_clock_authority() -> None:
    """I-09: universe layer normalizes supplied instants; it never reads a clock itself."""
    source = inspect.getsource(l0)
    for forbidden in ("datetime.now", "datetime.utcnow", "time.time(", "time.monotonic"):
        assert forbidden not in source, forbidden


def test_fingerprint_target_separates_namespaces() -> None:
    """I-03: the same payload body in two namespaces never shares a fingerprint."""
    body = {"research_unit_ref": "RU-L0", "horizon": 1}
    assert l0.fingerprint({**body, "fingerprint_target": "namespace_a_v1"}) != l0.fingerprint(
        {**body, "fingerprint_target": "namespace_b_v1"}
    )
