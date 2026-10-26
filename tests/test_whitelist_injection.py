from __future__ import annotations

import asyncio

import pytest

from sigforge.application.whitelist_sync import get_whitelist_syncer
from sigforge.application.factor_engine import FactorEngine


def test_scan_sync_whitelist_without_provider_fails_closed() -> None:
    engine = FactorEngine.__new__(FactorEngine)  # noqa: S101 - 仅触发前置守卫
    with pytest.raises(RuntimeError, match="whitelist_sync"):
        asyncio.run(engine.scan(sync_whitelist=True))


def test_get_whitelist_syncer_returns_callables() -> None:
    syncer = get_whitelist_syncer()
    assert callable(syncer["sync_whitelist_from_rows"])
    assert callable(syncer["sync_freqtrade_config_pairs"])
