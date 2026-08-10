"""Sprint 23: multi-asset portfolio governance - universe/membership/allocation."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer7_evolution.portfolio_governance import (
    MultiAssetPortfolioRegistry,
    build_portfolio_snapshot,
    build_portfolio_status,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

MID_A = "model_a"
MID_B = "model_b"


def _promotion(tmp_path: Path) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    for mid, stage in ((MID_A, "paper"), (MID_B, "research")):
        registry.record(
            model_id=mid,
            from_stage=None,
            to_stage=stage,
            evidence_refs={},
            manifest_fingerprint="",
            promoted_by="test",
            human_approved=False,
        )
    return registry


def _lifecycle(tmp_path: Path) -> ModelLifecycleRegistry:
    registry = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    registry.init(operator="test")
    return registry


def _snapshot_args() -> dict:
    return dict(
        universe=["BTC/USDT", "ETH/USDT"],
        membership={"BTC/USDT": [MID_A], "ETH/USDT": [MID_B]},
        allocation={"BTC/USDT": 0.6, "ETH/USDT": 0.4},
        correlation_evidence={"BTC/USDT:ETH/USDT": "c" * 64},
        target_stage="paper",
        config_fingerprint="cfg",
    )


def test_fingerprint_deterministic_and_sensitive(tmp_path) -> None:
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    a = build_portfolio_snapshot(
        **_snapshot_args(),
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    b = build_portfolio_snapshot(
        **_snapshot_args(),
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    assert a.portfolio_fingerprint == b.portfolio_fingerprint
    args = _snapshot_args()
    args["allocation"] = {"BTC/USDT": 0.8, "ETH/USDT": 0.2}
    changed = build_portfolio_snapshot(
        **args,
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    assert changed.portfolio_fingerprint != a.portfolio_fingerprint


def test_registry_append_only_and_latest(tmp_path) -> None:
    registry = MultiAssetPortfolioRegistry(
        tmp_path / "data" / "model_governance" / "portfolio.db"
    )
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    s1 = build_portfolio_snapshot(
        **_snapshot_args(),
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    r1 = registry.record_snapshot(s1)
    args = _snapshot_args()
    args["allocation"] = {"BTC/USDT": 1.0, "ETH/USDT": 0.0}
    s2 = build_portfolio_snapshot(
        **args,
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    r2 = registry.record_snapshot(s2)
    assert r1.version == 1
    assert r2.version == 2
    assert len(registry.history()) == 2
    assert registry.latest().version == 2
    assert not hasattr(registry, "delete")


def test_unadmitted_member_excluded(tmp_path) -> None:
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    snapshot = build_portfolio_snapshot(
        universe=["BTC/USDT"],
        membership={"BTC/USDT": [MID_A, MID_B]},
        allocation={"BTC/USDT": 1.0},
        correlation_evidence={},
        target_stage="paper",
        config_fingerprint="cfg",
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    assert {e["model_id"] for e in snapshot.excluded_members} == {MID_B}


def test_lifecycle_missing_fails_closed_at_demo(tmp_path) -> None:
    promo = _promotion(tmp_path)
    args = _snapshot_args()
    args["target_stage"] = "demo"
    snapshot = build_portfolio_snapshot(
        **args,
        promotion_registry=promo,
        lifecycle_registry=None,
    )
    assert {e["model_id"] for e in snapshot.excluded_members} == {MID_A, MID_B}
    assert any("lifecycle" in e["reason"] for e in snapshot.excluded_members)


def test_cli_snapshot_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _promotion(tmp_path)
    _lifecycle(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "portfolio-snapshot",
            "--universe",
            json.dumps(["BTC/USDT", "ETH/USDT"]),
            "--membership",
            json.dumps({"BTC/USDT": [MID_A], "ETH/USDT": [MID_B]}),
            "--allocation",
            json.dumps({"BTC/USDT": 0.6, "ETH/USDT": 0.4}),
            "--target-stage",
            "paper",
            "--config-fingerprint",
            "cfg",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == 1
    assert len(payload["excluded_members"]) == 1  # model_b research < paper
    db = data_dir / "model_governance" / "portfolio.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "portfolio-status", "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["latest"]["version"] == 1
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
