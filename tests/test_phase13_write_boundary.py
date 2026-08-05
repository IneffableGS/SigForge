"""Hermetic write-path boundary tests for phase13 accumulation (security gate)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "phase13_accumulate.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("phase13_accumulate_wb", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mod():
    return _load_module()


def test_allowed_write_paths_are_phase13_only(mod):
    assert set(mod.ALLOWED_WRITE_NAMES) == {
        "ohlcv_history_phase13.db",
        "factor_panel_phase13.db",
        "phase13_accumulation_status.json",
        "phase13_accumulation.ndjson",
    }


def test_denied_paths_include_canonical(mod):
    denied = set(mod.CANONICAL_DENIED_NAMES)
    assert {"alpha_cycle.db", "alpha_lifecycle.db", "sigforge_evaluation.db"} <= denied


def test_assert_write_allowed_rejects_canonical(tmp_path, mod):
    allowed = {tmp_path / name for name in mod.ALLOWED_WRITE_NAMES}
    denied = {tmp_path / name for name in mod.CANONICAL_DENIED_NAMES}
    for name in mod.CANONICAL_DENIED_NAMES:
        with pytest.raises(mod.Phase13GuardError):
            mod.assert_write_allowed(tmp_path / name, allowed, denied)


def test_assert_write_allowed_rejects_phase10(tmp_path, mod):
    allowed = {tmp_path / name for name in mod.ALLOWED_WRITE_NAMES}
    denied = {tmp_path / "phase10_r1" / "sigforge_evaluation.db"}
    with pytest.raises(mod.Phase13GuardError):
        mod.assert_write_allowed(tmp_path / "phase10_r1" / "sigforge_evaluation.db", allowed, denied)


def test_startup_guard_rejects_artifact_outside_data_dir(tmp_path, mod):
    data_dir = tmp_path / "data"
    data_dir.mkdir(exist_ok=True)
    outside = tmp_path / "outside.json"
    problems = mod.startup_guard(
        data_dir=data_dir,
        phase10_root=tmp_path,
        status_out=outside,
        log_out=data_dir / "phase13_accumulation.ndjson",
    )
    assert any("artifact_outside_data_dir" in p for p in problems)
