"""VS-02B: real research foundation (H03 MA-crossover on real Binance klines).

Static bars below are labeled SYNTHETIC and exist ONLY for logic tests.
The real-data path is proven by ``test_t1_real_data_*`` (live public klines)
and by the persisted run at data/foundation_runs/vs02b-h03. No orders,
no venue writes, no synthetic qualification/candidate/certification.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.research_foundation_run import (
    EVIDENCE_TYPE_DECLARED,
    HYPOTHESIS_ID,
    FoundationRunConfig,
    FoundationRunError,
    fetch_bars,
    run_foundation,
)
from sigforge.application.canonical_research_entry import CanonicalResearchEntryError
from sigforge.application.dataset_manifest import verify_dataset_identity
from sigforge.application.evidence_binding import (
    build_canonical_economic_binding,
    verify_canonical_economic_binding,
)
from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource, StaticOHLCVSource


def _synthetic_bars(n: int = 120, *, seed: float = 30000.0) -> list[dict]:
    """SYNTHETIC test-only bars (never production input)."""
    bars = []
    price = seed
    for i in range(n):
        drift = 8.0 if (i // 30) % 2 == 0 else -6.0
        price = max(1000.0, price + drift)
        bars.append({
            "timestamp": 1700000000000 + i * 3600000,
            "open": price - 1.0, "high": price + 2.0,
            "low": price - 2.0, "close": price, "volume": 10.0,
        })
    return bars


def _small_config(tmp_path: Path, *, bars: int = 120) -> FoundationRunConfig:
    return FoundationRunConfig(
        bars=bars, run_root=tmp_path / "run",
        producer_identity="vs02b-test-v1",
    )


def _static_source(bars: list[dict]) -> StaticOHLCVSource:
    return StaticOHLCVSource(bars=bars)


def _req(parent: Path) -> Path:
    """Test-only static requirement record (never production)."""
    import json as _json
    Path(parent).mkdir(parents=True, exist_ok=True)
    path = Path(parent) / 'req.jsonl'
    record = {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "vs02b-test",
        "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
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
    path.write_text(_json.dumps(record, sort_keys=True) + chr(10), encoding="utf-8")
    return path


def _run(config, **kw):
    from pathlib import Path as _P
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    kw.setdefault("source", StaticOHLCVSource(bars=kw.get("bars") or []))
    return asyncio.run(run_foundation(config, requirements_path=_req(_P(config.run_root).parent), **kw))


# T1 — real Binance data -> DatasetIdentity (live, small window)

@pytest.mark.network
def test_t1_real_data_dataset_identity(tmp_path) -> None:
    from sigforge.application.dataset_manifest import build_dataset_identity
    from sigforge.application.research_foundation_run import persist_dataset
    from sigforge.application.canonical_research_entry import (
        ResearchIntent as _RI, fetch_bars as _fetch,
    )
    config = _small_config(tmp_path, bars=60)
    bars = asyncio.run(_fetch(_RI(hypothesis_id="H03", symbol=config.symbol,
                                   timeframe=config.timeframe, bars=60,
                                   run_root=tmp_path / "run")))
    assert len(bars) == 60
    assert all(set(b) >= {"timestamp", "open", "high", "low", "close", "volume"} for b in bars)
    from sigforge.application.canonical_research_entry import ResearchIntent
    intent = ResearchIntent(hypothesis_id="H03", symbol=config.symbol,
                           timeframe=config.timeframe, bars=60,
                           run_root=tmp_path / "run")
    dataset = persist_dataset(bars, run_root=tmp_path / "run", intent=intent)
    identity = build_dataset_identity(dataset_ref=dataset["dataset_ref"], files=[dataset["bars_path"].name], lock_sha256="a" * 64, root=dataset["bars_path"].parent, dataset_window={"first": "2026-01-01T00:00:00+00:00", "last": "2026-02-01T00:00:00+00:00"}, rows=60)
    assert len(identity.dataset_identity_fingerprint) == 64


# T2/T3 — ReplayManifest + ResearchRun from real data

@pytest.mark.network
def test_t2_replay_and_run_from_real_data(tmp_path) -> None:
    config = FoundationRunConfig(bars=60, ma_fast=5, ma_slow=10, run_root=tmp_path / "run", producer_identity="vs02b-test-v1")
    # Real data through the canonical entry: it fetches the live public klines
    # itself and binds the ccxt provider id that the registered H03
    # requirement pins. Passing pre-fetched bars without their source loses
    # the provider binding and admission fails closed (PROVIDER_UNKNOWN).
    out = asyncio.run(run_foundation(config))
    assert (tmp_path / "run" / "replay_manifest.json").is_file()
    assert out["run"]["run"].research_run_id
    assert out["run"]["sequence"].is_canonical is True
    assert out["manifest"]["qualification_status"] == "INSUFFICIENT"


# T4 — ResearchRun -> AlphaEvidence (static logic path)

def test_t4_run_to_evidence_static(tmp_path) -> None:
    config = _small_config(tmp_path)
    out = _run(config, bars=_synthetic_bars())
    evidence = out["evidence"]["evidence"]
    assert evidence.sample_count > 0
    assert evidence.hypothesis_id == HYPOTHESIS_ID
    assert out["evidence"]["identity"].sample_n == evidence.sample_count


# T5 — EvidenceIdentityV1 linkage

def test_t5_evidence_identity_linkage(tmp_path) -> None:
    config = _small_config(tmp_path)
    out = _run(config, bars=_synthetic_bars())
    identity = out["evidence"]["identity"]
    assert identity.research_run_id == out["run"]["run"].research_run_id
    assert identity.dataset_identity_fingerprint == (
        out["run"]["dataset_identity"].dataset_identity_fingerprint
    )
    assert identity.evidence_type == EVIDENCE_TYPE_DECLARED
    assert EVIDENCE_TYPE_DECLARED != "DIRECTIONAL_TRADE_EDGE"


# T6/T7 — criterion artifacts real producer + provenance

def test_t6_criterion_artifacts(tmp_path) -> None:
    config = _small_config(tmp_path)
    out = _run(config, bars=_synthetic_bars())
    for name in ("oos", "robustness", "replication", "multiplicity"):
        path = tmp_path / "run" / "criterion" / f"{name}.json"
        assert path.is_file()
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["research_run_id"] == out["run"]["run"].research_run_id
        assert doc["method"].endswith("-v1")
        assert "stats" in doc
    robustness = json.loads((tmp_path / "run" / "criterion" / "robustness.json").read_text())
    assert set(robustness["stats"]["per_regime"]) >= {"ranging"}


# T8 — Qualification consumes real artifacts (honest INSUFFICIENT)

def test_t8_qualification_insufficient_honest(tmp_path) -> None:
    config = _small_config(tmp_path)
    out = _run(config, bars=_synthetic_bars())
    qualification = out["qualification"]
    assert qualification.qualification_status == "INSUFFICIENT"
    # VS-02M wiring policy (DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01):
    # `oos` is owned by the claim verdict (INSUFFICIENT here) and the other
    # criteria need a declared verdict plus a positive verification record,
    # none of which this run produces -> every criterion is honestly NOT_RUN
    # and no criterion artifact is resolved.
    assert all(v == "NOT_RUN" for v in qualification.criterion_results.values())
    assert qualification.criterion_artifacts == {}
    assert (tmp_path / "run" / "claim_insufficiency.json").is_file()


# T9/T10 — no Candidate without QUALIFIED

def test_t9_no_candidate_without_qualified(tmp_path) -> None:
    config = _small_config(tmp_path)
    _run(config, bars=_synthetic_bars())
    assert not (tmp_path / "run" / "candidate.json").exists()
    assert not (tmp_path / "run" / "evidence_package.json").exists()
    assert out_manifest(tmp_path)["certification"].startswith("NOT_RUN")


def out_manifest(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "run" / "run_manifest.json").read_text(encoding="utf-8"))


# T11 — no-fill EconomicBinding rejection (existing code, test-only proof)

def test_t11_no_fill_binding_rejected() -> None:
    assert build_canonical_economic_binding(package=None, run=None, sequence=None) is None
    verdict = verify_canonical_economic_binding(
        binding=None, package=None, run=None, sequence=None
    )
    assert verdict.ok is False


# T12 — certification honestly not reached (no package => no decision)

def test_t12_certification_not_reached(tmp_path) -> None:
    config = _small_config(tmp_path)
    _run(config, bars=_synthetic_bars())
    assert out_manifest(tmp_path)["certification"].startswith("NOT_RUN")


# T13 — legacy isolation (import edges)

def test_t13_no_legacy_imports() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    tree = ast.parse((root / "application" / "research_foundation_run.py").read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    forbidden = ("analyze", "trade_service", "workflow", "freqtrade", "shadow",
                 "legacy_adapter", "intent_adapter", "paper", "serve")
    hits = [m for m in modules if any(t in m for t in forbidden)]
    assert hits == []


# T14 — deterministic replay from same dataset

def test_t14_deterministic_replay(tmp_path) -> None:
    bars = _synthetic_bars()
    first = _run(_small_config(tmp_path / "a"), bars=bars)
    second = _run(_small_config(tmp_path / "b"), bars=bars)
    assert (first["run"]["dataset_identity"].dataset_identity_fingerprint
            == second["run"]["dataset_identity"].dataset_identity_fingerprint)
    assert first["run"]["run"].research_run_id == second["run"]["run"].research_run_id
    assert (first["evidence"]["evidence"].net_edge_bps
            == second["evidence"]["evidence"].net_edge_bps)


# T15 — full provenance chain walkable from manifest

def test_t15_provenance_chain(tmp_path) -> None:
    config = _small_config(tmp_path)
    _run(config, bars=_synthetic_bars())
    manifest = out_manifest(tmp_path)
    root = tmp_path / "run"
    for rel in ("dataset/bars.jsonl", "no_unit_lock.json", "replay_manifest.json",
                "evidence/alpha_evidence.json", "evidence_identity.json",
                "criterion/oos.json", "criterion/robustness.json",
                "criterion/replication.json", "criterion/multiplicity.json",
                "claim_insufficiency.json", "evaluation_contract.json",
                "qualification.json", "run_manifest.json"):
        assert (root / rel).is_file(), rel
    assert manifest["research_run_id"]
    assert manifest["dataset_ref"]


# T16/N1 — bad data fail-closed (empty bars)

def test_t16_empty_bars_fail_closed(tmp_path) -> None:
    config = _small_config(tmp_path)
    with pytest.raises((FoundationRunError, CanonicalResearchEntryError)):
        _run(config, bars=[])


# N4/N5 — tampered criterion artifact => FAIL (not PASS)

def test_n5_tampered_artifact_fails(tmp_path) -> None:
    config = _small_config(tmp_path)
    out = _run(config, bars=_synthetic_bars())
    qualification = out["qualification"]
    # Under the VS-02M wiring policy nothing is resolved into
    # qualification.criterion_artifacts for an INSUFFICIENT claim, so tamper
    # with the run's real written criterion artifact instead. The integrity
    # check precedes every policy branch for `robustness`, so a declared
    # sha256 that does not match the bytes on disk must yield FAIL.
    first = "robustness"
    ref_path = str(out["artifacts"][first])
    bad = build_qualification_result(
        research_unit_ref=qualification.research_unit_ref,
        research_unit_identity_sha256="0" * 64,
        research_unit_lock_sha256=qualification.research_unit_lock_sha256,
        hypothesis_ref=qualification.hypothesis_ref,
        evaluation_contract_ref=qualification.evaluation_contract_ref,
        claim_verdict_fingerprint=qualification.claim_verdict_fingerprint,
        claim_status="INSUFFICIENT",
        criterion_artifacts={first: (ref_path, "f" * 64)},
        evidence_refs=dict(qualification.evidence_refs),
        producer_identity="vs02b-negative-test",
    )
    assert bad is not None
    assert bad.criterion_results[first] == "FAIL"







