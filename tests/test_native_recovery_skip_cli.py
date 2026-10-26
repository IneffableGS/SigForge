"""Phase 1D — CLI rejects skip flags on testnet/live (BLK-1)."""

from __future__ import annotations

from decimal import Decimal

from sigforge.cli.admin_native_recovery import run_native_recovery
from sigforge.layer5_execution.recovery.position_sync import RecoveryState


def test_native_recovery_rejects_skip_recover_on_testnet(tmp_path, monkeypatch) -> None:
    # Should fail before factory — factory must not be required
    called = {"n": 0}

    def _boom(**kwargs):
        called["n"] += 1
        raise AssertionError("factory must not run when skip forbidden")

    monkeypatch.setattr(
        "sigforge.application.factory.build_testnet_app",
        _boom,
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
        skip_recover=True,
    )
    assert code == 1
    assert report["verdict"] == "ERROR"
    assert report["reason"] == "skip_flags_forbidden"
    assert called["n"] == 0


def test_native_recovery_rejects_skip_sync_on_live(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.application.factory.build_live_app",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("no build")),
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="live",
        skip_sync=True,
    )
    assert code == 1
    assert report["reason"] == "skip_flags_forbidden"
