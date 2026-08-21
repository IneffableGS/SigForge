"""R1-A: scripts/ops drill scripts cannot form executable open authority
without explicit operational authorization."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scripts.ops.ops_guard import enforce_ops_drill_authorization


_DRILLS = (
    "scripts/ops/soak_driver.py",
    "scripts/ops/f1_demo_order_drill.py",
    "scripts/ops/f2c_demo_position_reconcile.py",
)


def test_guard_requires_env_and_token() -> None:
    with pytest.raises(SystemExit) as e1:
        enforce_ops_drill_authorization(["--approve", "APPROVE_OPS_DRILL"])
    assert e1.value.code == 2
    os.environ["SIGFORGE_OPS_DRILL"] = "1"
    try:
        with pytest.raises(SystemExit):
            enforce_ops_drill_authorization([])
        enforce_ops_drill_authorization(["--approve", "APPROVE_OPS_DRILL"])  # no raise
    finally:
        os.environ.pop("SIGFORGE_OPS_DRILL", None)


def test_drills_call_guard_before_any_order_path() -> None:
    for rel in _DRILLS:
        src = Path(rel).read_text(encoding="utf-8")
        main_pos = src.find("def main(")
        assert main_pos != -1
        guard_pos = src.find("_require_ops_authorization(argv)")
        assert guard_pos > main_pos, f"missing guard call inside main in {rel}"
        for marker in ("pipeline.propose", "execute_reduce_only_close", "create_entry_order"):
            between = src[main_pos:guard_pos]
            assert marker not in between, f"order path before guard in main: {marker} in {rel}"


def test_application_does_not_depend_on_drills() -> None:
    for path in Path("src/sigforge/application").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for drill in ("soak_driver", "f1_demo_order_drill", "f2c_demo_position_reconcile"):
            assert drill not in text, f"application imports drill: {path}"
