"""Sprint 12: model portfolio & ensemble governance - traceable membership/weights."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer2_forecast.ensemble_governance import (
    EnsembleGovernanceRegistry,
    EnsembleMember,
    build_ensemble_snapshot,
    record_runtime_snapshot,
    select_champion,
    snapshot_from_weights,
)

CFG = "cfg_fingerprint_v1"


def _members() -> tuple[EnsembleMember, ...]:
    return (
        EnsembleMember(
            model_id="model_a",
            manifest_fingerprint="a" * 64,
            weight=0.6,
            role="champion",
        ),
        EnsembleMember(
            model_id="model_b",
            manifest_fingerprint="b" * 64,
            weight=0.4,
            role="member",
        ),
    )


def test_fingerprint_deterministic_and_sensitive() -> None:
    a = build_ensemble_snapshot(
        members=_members(),
        weights_source="quality",
        config_fingerprint=CFG,
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = build_ensemble_snapshot(
        members=_members(),
        weights_source="quality",
        config_fingerprint=CFG,
        created_at="2026-08-09T00:00:00+00:00",
    )
    assert a.ensemble_fingerprint == b.ensemble_fingerprint  # created_at excluded
    c = build_ensemble_snapshot(
        members=(_members()[0],),
        weights_source="quality",
        config_fingerprint=CFG,
    )
    assert c.ensemble_fingerprint != a.ensemble_fingerprint


def test_registry_append_only_history_and_latest(tmp_path) -> None:
    registry = EnsembleGovernanceRegistry(tmp_path / "data" / "model_governance" / "ensemble_registry.db")
    s1 = build_ensemble_snapshot(members=_members(), weights_source="quality", config_fingerprint=CFG)
    s2 = build_ensemble_snapshot(
        members=(_members()[1],), weights_source="quality", config_fingerprint=CFG
    )
    r1 = registry.record_snapshot(s1)
    r2 = registry.record_snapshot(s2)
    assert r1.version == 1
    assert r2.version == 2
    assert len(registry.history()) == 2
    latest = registry.latest()
    assert latest is not None
    assert latest.version == 2
    assert latest.ensemble_fingerprint == r2.ensemble_fingerprint
    assert not hasattr(registry, "delete")


def test_select_champion_prefers_declared_role(tmp_path) -> None:
    members = (
        EnsembleMember(model_id="low", manifest_fingerprint="", weight=0.2, role="champion"),
        EnsembleMember(model_id="high", manifest_fingerprint="", weight=0.8, role="member"),
    )
    champion = select_champion(members)
    assert champion.model_id == "low"  # declared role wins (advisory policy)


def test_select_champion_falls_back_to_highest_weight() -> None:
    members = (
        EnsembleMember(model_id="low", manifest_fingerprint="", weight=0.2, role="member"),
        EnsembleMember(model_id="high", manifest_fingerprint="", weight=0.8, role="member"),
    )
    assert select_champion(members).model_id == "high"


def test_snapshot_from_weights_binds_manifests_and_champion(tmp_path) -> None:
    snapshot = snapshot_from_weights(
        {"model_a": 0.7, "model_b": 0.3},
        manifests={"model_a": "a" * 64, "model_b": "b" * 64},
        config_fingerprint=CFG,
        weights_source="quality",
    )
    assert len(snapshot.members) == 2
    by_id = {m.model_id: m for m in snapshot.members}
    assert by_id["model_a"].manifest_fingerprint == "a" * 64
    assert by_id["model_a"].weight == 0.7
    assert by_id["model_a"].role == "champion"
    assert by_id["model_b"].role == "member"


def test_record_runtime_snapshot_only_for_profiled_data_dir(tmp_path) -> None:
    settings = SigForgeSettings(
        symbols=["BTC/USDT"],
        forecast=ForecastSettings(
            default_horizon=6,
            prediction={"enabled": True, "artifact_dir": str(tmp_path / "models")},
        ),
    )
    # default data dir -> no write
    assert record_runtime_snapshot(
        settings=settings,
        data_dir=Path("data"),
        weights={"model_a": 1.0},
    ) is None
    assert not (tmp_path / "data").exists()
    # profile data dir -> snapshot recorded (append-only registry)
    snapshot = record_runtime_snapshot(
        settings=settings,
        data_dir=tmp_path / "profile_data",
        weights={"model_a": 1.0},
    )
    assert snapshot is not None
    db = tmp_path / "profile_data" / "model_governance" / "ensemble_registry.db"
    assert db.exists()
    registry = EnsembleGovernanceRegistry(db)
    assert len(registry.history()) == 1


def test_ensemble_snapshot_cli(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "ensemble-snapshot",
            "--model-weights",
            json.dumps({"model_a": 0.6, "model_b": 0.4}),
            "--weights-source",
            "quality",
            "--config-fingerprint",
            CFG,
            "--manifests",
            json.dumps({"model_a": "a" * 64, "model_b": "b" * 64}),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == 1
    assert len(payload["members"]) == 2
    rc = cli_main(
        [
            "admin",
            "ensemble-status",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    status = json.loads(capsys.readouterr().out)
    assert status["latest"]["version"] == 1
    assert status["champion"]["model_id"] == "model_a"
