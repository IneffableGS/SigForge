"""HAR volatility model qualification: artifact, manifest identity, stage evidence, gate, prospective OOS."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer7_evolution.promotion import FileEvidenceProvider, PromotionRegistry, promote

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _series(n: int, seed: int = 0) -> tuple[list[float], list[str]]:
    rng = np.random.default_rng(seed)
    vol = np.exp(np.cumsum(rng.normal(0, 0.02, n)) * 0.5 - 5.0)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0, 1, n) * vol)))
    stamps = [(T0 + timedelta(hours=i)).isoformat() for i in range(n)]
    return closes, stamps


def test_model_identity_is_the_fixed_spec(tmp_path: Path) -> None:
    closes, _ = _series(24 * 250)
    artifact = q.fit_artifact({"BTC/USDT": closes}, cutoff_ts="2024-09-01T00:00:00+00:00")
    assert set(artifact["models"]) == {"BTC/USDT"} and len(artifact["models"]["BTC/USDT"]["coef"]) == 4
    m1, _ = q.write_model(tmp_path / "a", artifact, data={"cutoff_ts": artifact["cutoff_ts"]})
    m2, _ = q.write_model(tmp_path / "b", artifact, data={"cutoff_ts": artifact["cutoff_ts"]})
    assert m1.model_id == m2.model_id and m1.manifest_fingerprint == m2.manifest_fingerprint
    assert m1.config_fingerprint == q.spec_fingerprint() and m1.symbol == q.MODEL_SYMBOL
    # different coefficients -> same model_id (identity = spec), different manifest (artifact changed)
    other = q.fit_artifact({"BTC/USDT": _series(24 * 250, seed=1)[0]}, cutoff_ts=artifact["cutoff_ts"])
    m3, _ = q.write_model(tmp_path / "c", other, data={"cutoff_ts": artifact["cutoff_ts"]})
    assert m3.model_id == m1.model_id and m3.manifest_fingerprint != m1.manifest_fingerprint


def test_gate_reaches_backtest_and_refuses_paper_without_prospective_evidence(tmp_path: Path) -> None:
    closes, _ = _series(24 * 250)
    artifact = q.fit_artifact({"BTC/USDT": closes}, cutoff_ts="2024-09-01T00:00:00+00:00")
    manifest, _ = q.write_model(tmp_path / "model", artifact, data={})
    root = tmp_path / "evidence"
    q.write_stage_evidence(root, manifest, "research", {})
    q.write_stage_evidence(root, manifest, "backtest", {"backtest_disclosure": q.backtest_disclosure({"summary": {}})})
    registry = PromotionRegistry(tmp_path / "registry.db")
    kw = {"registry": registry, "manifest_fingerprint": manifest.manifest_fingerprint}
    for stage in ("research", "backtest"):
        verdict, record = promote(manifest.model_id, stage,
                                  evidence_provider=FileEvidenceProvider(q.stage_dir(root, manifest.model_id, stage)), **kw)
        assert verdict.allowed and record is not None, verdict.reasons
    verdict, record = promote(manifest.model_id, "paper",
                              evidence_provider=FileEvidenceProvider(q.stage_dir(root, manifest.model_id, "backtest")), **kw)
    assert not verdict.allowed and record is None
    assert "missing evidence: oos_ic" in verdict.reasons


def test_prospective_oos_uses_only_post_cutoff_days() -> None:
    closes, stamps = _series(24 * 300)
    cutoff = stamps[24 * 250]
    artifact = q.fit_artifact({"BTC/USDT": closes[: 24 * 250]}, cutoff_ts=cutoff)
    early = q.prospective_oos(artifact, {"BTC/USDT": closes[: 24 * 260]}, {"BTC/USDT": stamps[: 24 * 260]})
    assert early["verdict"] == "EVIDENCE MISSING" and early["min_days_observed"] < q.MIN_PROSPECTIVE_DAYS
    full = q.prospective_oos(artifact, {"BTC/USDT": closes}, {"BTC/USDT": stamps})
    assert full["min_days_observed"] >= q.MIN_PROSPECTIVE_DAYS and full["verdict"] in ("PASS", "FAIL")
    assert full["per_symbol"]["BTC/USDT"]["n"] <= 50  # only the 50 post-cutoff days can be scored
