"""Sprint 7 Commit 1: promotion stages + registry + fail-closed gate."""

from __future__ import annotations

import json
import hashlib
import sqlite3
from pathlib import Path

import pytest

from sigforge.contracts.evidence_envelope import make_envelope
from sigforge.layer7_evolution.promotion.gate import (
    FileEvidenceProvider,
    promote,
    validate_promotion,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry
from sigforge.layer7_evolution.promotion.stages import (
    PROMOTION_STAGES,
    required_evidence,
    stage_index,
    stage_requires_human,
)


def _manifest(model_id: str) -> dict:
    return {
        "model_id": model_id,
        "symbol": "BTC/USDT",
        "horizon": 12,
        "manifest_fingerprint": "fp_manifest",
    }


def _write_manifest(dir_path: Path, model_id: str) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    p = dir_path / "run_manifest-000000000001.json"
    p.write_text(json.dumps(_manifest(model_id)), encoding="utf-8")
    return p


def _write_evidence(
    evidence_dir: Path,
    model_id: str,
    stage: str,
    names: tuple[str, ...],
    *,
    fingerprint: str = "fp_manifest",
    research_only: bool = False,
    scope_override: str | None = None,
) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        scope = scope_override or (
            "system" if name in ("risk_evidence", "tca", "live_preflight") else "model"
        )
        envelope = make_envelope(
            model_id="" if scope == "system" else model_id,
            manifest_fingerprint="" if scope == "system" else fingerprint,
            evidence_name=name,
            stage=stage,
            scope=scope,
            data={"producer": "test"},
            research_only=research_only,
        )
        (evidence_dir / f"{name}.json").write_text(
            json.dumps(envelope.to_dict()), encoding="utf-8"
        )


def _provider(
    evidence_dir: Path,
    model_id: str,
    stage: str,
    names: tuple[str, ...] = (),
    *,
    fingerprint: str = "fp_manifest",
) -> FileEvidenceProvider:
    _write_manifest(evidence_dir, model_id)
    _write_evidence(
        evidence_dir, model_id, stage, names, fingerprint=fingerprint
    )
    return FileEvidenceProvider(evidence_dir)


def test_stages_ordered_and_evidence_map() -> None:
    assert PROMOTION_STAGES == (
        "research",
        "backtest",
        "paper",
        "dry_run",
        "demo",
        "small_live",
    )
    assert stage_index("backtest") == 1
    assert stage_requires_human("small_live") is True
    assert "backtest_disclosure" in required_evidence("backtest")
    assert "human_approval" in required_evidence("small_live")


def test_first_promotion_must_be_research(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    provider = _provider(
        tmp_path / "ev", "m1", "backtest", names=("backtest_disclosure",)
    )
    verdict, record = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("first promotion" in r for r in verdict.reasons)
    assert record is None


def test_unknown_stage_fails_closed(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    provider = _provider(tmp_path / "ev", "m1", "research")
    verdict, record = promote(
        "m1", "production", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("unknown stage" in r for r in verdict.reasons)
    assert record is None


def test_skip_stage_is_blocked(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    provider = _provider(
        tmp_path / "ev", "m1", "research", names=("backtest_disclosure",)
    )
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, _ = promote("m1", "paper", registry=registry, evidence_provider=provider)
    assert verdict.allowed is False
    assert any("skip" in r for r in verdict.reasons)


def test_missing_evidence_fails_closed(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    provider = _provider(tmp_path / "ev", "m1", "backtest", names=())
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, _ = promote("m1", "backtest", registry=registry, evidence_provider=provider)
    assert verdict.allowed is False
    assert any("missing evidence: backtest_disclosure" in r for r in verdict.reasons)


def test_manifest_mismatch_blocks(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    provider = _provider(tmp_path / "ev", "OTHER_MODEL", "research")
    promote("m1", "research", registry=registry, evidence_provider=provider)
    # m1 has no manifest in this provider -> manifest missing
    verdict, _ = promote("m1", "backtest", registry=registry, evidence_provider=provider)
    assert verdict.allowed is False
    assert any("manifest" in r for r in verdict.reasons)


def test_small_live_requires_human_approval(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    all_evidence = (
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
        "live_preflight",
    )
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    for stage in ("research", "backtest", "paper", "dry_run", "demo"):
        _write_evidence(ev_dir, "m1", stage, all_evidence)
        provider = FileEvidenceProvider(ev_dir)
        verdict, _ = promote(
            "m1", stage, registry=registry, evidence_provider=provider
        )
        assert verdict.allowed is True, (stage, verdict.reasons)
    _write_evidence(ev_dir, "m1", "small_live", all_evidence)
    provider = FileEvidenceProvider(ev_dir)
    verdict, record = promote(
        "m1",
        "small_live",
        registry=registry,
        evidence_provider=provider,
        human_approved=False,
    )
    assert verdict.allowed is False
    assert any("human approval" in r for r in verdict.reasons)
    assert record is None

    verdict2, record2 = promote(
        "m1",
        "small_live",
        registry=registry,
        evidence_provider=provider,
        human_approved=True,
    )
    assert verdict2.allowed is True
    assert record2 is not None
    assert registry.current_stage("m1") == "small_live"


def test_unbound_evidence_model_id_mismatch_blocks(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    _write_evidence(ev_dir, "OTHER_MODEL", "backtest", ("backtest_disclosure",))
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, record = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("unbound evidence: backtest_disclosure" in r for r in verdict.reasons)
    assert any("model_id mismatch" in r for r in verdict.reasons)
    assert record is None


def test_unbound_evidence_manifest_mismatch_blocks(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    _write_evidence(
        ev_dir, "m1", "backtest", ("backtest_disclosure",), fingerprint="other_fp"
    )
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, record = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("unbound evidence: backtest_disclosure" in r for r in verdict.reasons)
    assert any("manifest_fingerprint mismatch" in r for r in verdict.reasons)
    assert record is None


def test_unbound_evidence_stage_mismatch_blocks(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    _write_evidence(ev_dir, "m1", "paper", ("backtest_disclosure",))
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, _ = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("stage mismatch" in r for r in verdict.reasons)


def test_unbound_evidence_malformed_blocks(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    (ev_dir / "backtest_disclosure.json").write_text("{}", encoding="utf-8")
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, _ = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("unbound evidence: backtest_disclosure" in r for r in verdict.reasons)


def test_research_only_evidence_blocks_small_live(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    all_evidence = (
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
        "live_preflight",
    )
    for stage in ("research", "backtest", "paper", "dry_run", "demo"):
        _write_evidence(ev_dir, "m1", stage, all_evidence)
        verdict, _ = promote(
            "m1",
            stage,
            registry=registry,
            evidence_provider=FileEvidenceProvider(ev_dir),
        )
        assert verdict.allowed is True, (stage, verdict.reasons)
    # oos_ic is research-only -> must block small_live even with human approval
    _write_evidence(ev_dir, "m1", "small_live", all_evidence)
    _write_evidence(
        ev_dir,
        "m1",
        "small_live",
        ("oos_ic",),
        research_only=True,
    )
    verdict, record = promote(
        "m1",
        "small_live",
        registry=registry,
        evidence_provider=FileEvidenceProvider(ev_dir),
        human_approved=True,
    )
    assert verdict.allowed is False
    assert any("research_only" in r for r in verdict.reasons)
    assert record is None


def test_system_scope_evidence_accepted_for_demo(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    all_evidence = (
        "backtest_disclosure",
        "oos_ic",
        "governance_pass",
        "risk_evidence",
        "tca",
    )
    for stage in ("research", "backtest", "paper", "dry_run", "demo"):
        _write_evidence(ev_dir, "m1", stage, all_evidence)
        verdict, _ = promote(
            "m1",
            stage,
            registry=registry,
            evidence_provider=FileEvidenceProvider(ev_dir),
        )
        assert verdict.allowed is True, (stage, verdict.reasons)


def test_model_evidence_with_system_scope_rejected(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    _write_evidence(
        ev_dir,
        "m1",
        "backtest",
        ("backtest_disclosure",),
        scope_override="system",
    )
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    verdict, _ = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert verdict.allowed is False
    assert any("scope mismatch" in r for r in verdict.reasons)


def test_receipt_evidence_refs_carry_envelope_fingerprints(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    ev_dir = tmp_path / "ev"
    _write_manifest(ev_dir, "m1")
    _write_evidence(ev_dir, "m1", "backtest", ("backtest_disclosure",))
    provider = FileEvidenceProvider(ev_dir)
    promote("m1", "research", registry=registry, evidence_provider=provider)
    _, record = promote(
        "m1", "backtest", registry=registry, evidence_provider=provider
    )
    assert record is not None
    ref = record.evidence_refs["backtest_disclosure"]
    assert len(ref) == 64


def test_registry_append_only_history_and_receipt(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")
    r1 = registry.record(
        model_id="m1",
        from_stage=None,
        to_stage="research",
        evidence_refs={"manifest": "fp_manifest"},
        manifest_fingerprint="fp_manifest",
        promoted_by="test",
        human_approved=False,
    )
    r2 = registry.record(
        model_id="m1",
        from_stage="research",
        to_stage="backtest",
        evidence_refs={"backtest_disclosure": "ref1"},
        manifest_fingerprint="fp_manifest",
        promoted_by="test",
        human_approved=False,
    )
    assert registry.current_stage("m1") == "backtest"
    assert len(registry.history("m1")) == 2
    assert len(r1.receipt_hash) == 64
    # receipt is a deterministic function of the stored row (auditable/replayable)
    with sqlite3.connect(tmp_path / "promo.db") as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM promotion_records WHERE id = 1"
        ).fetchone()
    payload = json.dumps(
        {
            "id": row["id"],
            "model_id": row["model_id"],
            "from_stage": row["from_stage"],
            "to_stage": row["to_stage"],
            "evidence_refs": json.loads(row["evidence_refs"]),
            "manifest_fingerprint": row["manifest_fingerprint"],
            "promoted_at": row["promoted_at"],
            "promoted_by": row["promoted_by"],
            "human_approved": bool(row["human_approved"]),
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    assert (
        hashlib.sha256(payload.encode("utf-8")).hexdigest() == r1.receipt_hash
    )
    assert not hasattr(registry, "delete")
    # isolation: no canonical writes
    assert not (Path("data") / "promotion.db").exists()
