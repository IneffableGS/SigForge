"""WP-08F F-5 P1: soak_driver cleanup must go through OMS CLOSE.

Adapter-direct reduce-only cleanup leaves OMS internal position/fill stale
(exchange flat vs internal open) -> three-way mismatch. The cleanup must use
the F-2C-verified OMS CLOSE chain (propose CLOSE -> confirm) so a close fill
is recorded and internal position returns to zero.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.contracts.intent import IntentType


def _load_soak_driver():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "soak_driver.py"
    spec = importlib.util.spec_from_file_location("soak_driver", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_soak_driver_has_oms_cleanup_function():
    """RED: the adapter-direct cleanup is the P1; an OMS cleanup must exist."""
    mod = _load_soak_driver()
    assert hasattr(mod, "_cleanup_via_oms")


def test_soak_driver_run_sample_uses_oms_cleanup():
    """The sample loop must call the OMS cleanup, not adapter-direct reduce."""
    src = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "soak_driver.py"
    text = src.read_text(encoding="utf-8")
    assert "_cleanup_via_oms(" in text
    # Adapter-direct reduce-only must no longer be invoked by the sample loop.
    assert "_reduce_only_cleanup(args.symbol)" not in text


def test_cleanup_via_oms_proposes_close_and_returns_success():
    mod = _load_soak_driver()
    captured: list = []

    class _Proposal:
        approval = None
        auto_result = SimpleNamespace(success=True, message="close ok")

    class _Pipeline:
        def propose(self, intent, **kwargs):
            captured.append(intent)
            return _Proposal()

    sf = SimpleNamespace(pipeline=_Pipeline())
    result = mod._cleanup_via_oms(sf, "BTC/USDT")
    assert result["success"] is True
    assert len(captured) == 1
    assert captured[0].intent_type == IntentType.CLOSE


def test_cleanup_via_oms_confirms_when_approval_required():
    """When CLOSE requires approval, the approval must be confirmed (HITL)."""
    mod = _load_soak_driver()
    confirmed: list[str] = []

    class _Proposal:
        approval = SimpleNamespace(approval_id="appr-close-1")

    class _Pipeline:
        def propose(self, intent, **kwargs):
            return _Proposal()

    sf = SimpleNamespace(pipeline=_Pipeline())

    import asyncio

    from sigforge.application import confirm_outcome

    async def _fake_confirm(app, approval_id, **kwargs):
        confirmed.append(approval_id)
        return SimpleNamespace(success=True, message="confirmed")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(confirm_outcome, "confirm_and_ensure_outcome", _fake_confirm)
    try:
        result = mod._cleanup_via_oms(sf, "BTC/USDT")
    finally:
        monkeypatch.undo()
    assert result["success"] is True
    assert confirmed == ["appr-close-1"]
