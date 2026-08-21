"""G13: force_open bypass removed from the normal execution authority.

TradeService.trade no longer accepts force_open, no force-open intent builder
exists, and the API trade request no longer carries the field. There is no
operational path that can turn a HOLD into an executable intent.
"""

from __future__ import annotations

import inspect

import pytest

pytest.importorskip("fastapi")

from sigforge.api.app import TradeRequest  # noqa: E402
from sigforge.application.trade_service import TradeService  # noqa: E402


def test_trade_request_has_no_force_open_field():
    assert "force_open" not in TradeRequest.model_fields
    req = TradeRequest(symbol="BTC/USDT", mode="demo")
    assert "force_open" not in req.model_dump()


def test_trade_service_has_no_force_open_parameter():
    params = inspect.signature(TradeService.trade).parameters
    assert "force_open" not in params


def test_no_force_open_intent_builder_remains():
    import sigforge.application.trade_service as module

    assert not hasattr(module, "_force_open_intent")
