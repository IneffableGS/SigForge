"""Single prospective evaluation + paper promotion of the HAR volatility model."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.application import volatility_promotion as vp
from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer7_evolution.promotion import FileEvidenceProvider, PromotionRegistry, promote

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _series(n: int) -> tuple[list[float], list[str]]:
    rng = np.random.default_rng(0)
    vol = np.exp(np.cumsum(rng.normal(0, 0.02, n)) * 0.5 - 5.0)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0, 1, n) * vol)))
    return closes, [(T0 + timedelta(hours=i)).isoformat() for i in range(n)]


@pytest.fixture
def qualified(tmp_path: Path):
    """A HAR model promoted to backtest in a tmp data dir (as in production)."""
    closes, stamps = _series(24 * 250)
    artifact = q.fit_artifact({"BTC/USDT": closes}, cutoff_ts=stamps[-1])
    manifest, _ = q.write_model(tmp_path / vp.MODEL_DIR, artifact, data={})
    root = tmp_path / vp.EVIDENCE_ROOT
    q.write_stage_evidence(root, manifest, "research", {})
    q.write_stage_evidence(root, manifest, "backtest", {"backtest_disclosure": {"kind": "test"}})
    registry = PromotionRegistry(tmp_path / vp.REGISTRY)
    for stage in ("research", "backtest"):
        verdict, _ = promote(manifest.model_id, stage, registry=registry,
                             evidence_provider=FileEvidenceProvider(q.stage_dir(root, manifest.model_id, stage)),
                             manifest_fingerprint=manifest.manifest_fingerprint)
        assert verdict.allowed
    return tmp_path, manifest, closes, stamps


def _oos(verdict: str):
    return lambda artifact, closes, stamps: {"verdict": verdict, "min_days_observed": 40, "min_days": 30,
                                              "kind": "prospective_oos"}


def test_waits_without_writing_anything(qualified) -> None:
    data_dir, _, closes, stamps = qualified
    out = vp.advance(data_dir, {"BTC/USDT": closes}, {"BTC/USDT": stamps})
    assert out["action"] == "waiting" and out["verdict"] == "EVIDENCE MISSING"
    assert not (data_dir / vp.MODEL_DIR / vp.VERDICT_FILE).exists()


def test_pass_promotes_to_paper_once(qualified, monkeypatch) -> None:
    data_dir, manifest, closes, stamps = qualified
    monkeypatch.setattr(q, "prospective_oos", _oos("PASS"))
    out = vp.advance(data_dir, {"BTC/USDT": closes}, {"BTC/USDT": stamps})
    assert out["action"] == "evaluated" and out["promotion"]["allowed"] is True
    registry = PromotionRegistry(data_dir / vp.REGISTRY)
    assert registry.current_stage(manifest.model_id, manifest_fingerprint=manifest.manifest_fingerprint) == "paper"
    # the verdict is final: a later run neither re-evaluates nor promotes again
    monkeypatch.setattr(q, "prospective_oos", _oos("FAIL"))
    again = vp.advance(data_dir, {"BTC/USDT": closes}, {"BTC/USDT": stamps})
    assert again["action"] == "already_evaluated" and again["verdict"] == "PASS"


def test_fail_is_final_and_promotes_nothing(qualified, monkeypatch) -> None:
    data_dir, manifest, closes, stamps = qualified
    monkeypatch.setattr(q, "prospective_oos", _oos("FAIL"))
    out = vp.advance(data_dir, {"BTC/USDT": closes}, {"BTC/USDT": stamps})
    assert out["verdict"] == "FAIL" and out["promotion"] is None
    stored = json.loads((data_dir / vp.MODEL_DIR / vp.VERDICT_FILE).read_text(encoding="utf-8"))
    assert stored["verdict"] == "FAIL"
    monkeypatch.setattr(q, "prospective_oos", _oos("PASS"))  # a later pass cannot rescue it
    assert vp.advance(data_dir, {"BTC/USDT": closes}, {"BTC/USDT": stamps})["verdict"] == "FAIL"
    registry = PromotionRegistry(data_dir / vp.REGISTRY)
    assert registry.current_stage(manifest.model_id, manifest_fingerprint=manifest.manifest_fingerprint) == "backtest"
