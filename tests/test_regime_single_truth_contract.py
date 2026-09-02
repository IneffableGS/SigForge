"""AR-01 Stage 0 — canonical V3 regime authority contract tests.

Expected RED against current code: soak_demo / small_live production forecast
routing still selects V2 via RegimeRouter.route() when regime_v2_enabled is
absent (default False); V3 stash is flag-gated and does not emit regime_state_v3
from run_forecast; regime_version builder and pit_v3 label contract do not
exist yet. Stage 1+ makes these GREEN without touching Frozen profiles.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_forecast
from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer7_evolution.alpha.authority import evaluate_alpha_authority


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="regime-intent-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.5,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="regime-contract",
    )


def _snapshot() -> MarketSnapshot:
    bars = [
        OHLCVBar(
            timestamp=1_000_000 + i * 3600,
            open=100.0 + i,
            high=102.0 + i,
            low=99.0 + i,
            close=101.0 + i,
            volume=10.0,
        )
        for i in range(5)
    ]
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars)


def _app(regime_v2_enabled: bool) -> SimpleNamespace:
    fc = SimpleNamespace(
        regime_router_enabled=True,
        regime_v2_enabled=regime_v2_enabled,
        regime_k1=0.12,
        regime_k2=200.0,
        regime_k3=350.0,
        multi_horizon=SimpleNamespace(enabled=False, horizons=[]),
    )
    engine = SimpleNamespace(_models={"heuristic": object()})

    async def fake_forecast(symbol, snapshot, *, horizon, models, trace_id):
        return SimpleNamespace(model_health={}, trend="up", confidence=0.6)

    engine.forecast = fake_forecast
    return SimpleNamespace(
        settings=SimpleNamespace(forecast=fc),
        forecast_engine=engine,
        bus=None,
    )


class _SpyRouter:
    calls: list[str] = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    @classmethod
    def reset(cls) -> None:
        cls.calls = []

    def route_with_probabilities(self, snapshot, *, available=None):
        type(self).calls.append("route_with_probabilities")
        return "ranging", list(available or [])

    def route(self, snapshot, *, available=None):
        type(self).calls.append("route")
        return "ranging", list(available or [])


async def _run(app, snapshot):
    return await run_forecast(app, "BTC/USDT", snapshot, horizon=12, trace_id="t")


# ---------------- 1/2. Production V3 authority + flag independence ----------------


async def test_small_live_soak_semantics_routing_is_v3_not_v2(monkeypatch) -> None:
    """regime_v2_enabled=False (soak_demo/small_live effective) must still use V3."""
    _SpyRouter.reset()
    monkeypatch.setattr(
        "sigforge.layer2_forecast.regime_router.RegimeRouter", _SpyRouter
    )
    await _run(_app(regime_v2_enabled=False), _snapshot())
    assert "route_with_probabilities" in _SpyRouter.calls  # RED: route() used today
    assert "route" not in _SpyRouter.calls  # RED: legacy V2 route() called today


async def test_flag_true_routing_is_v3(monkeypatch) -> None:
    """regime_v2_enabled=True must route via V3 probability path (never V2)."""
    _SpyRouter.reset()
    monkeypatch.setattr(
        "sigforge.layer2_forecast.regime_router.RegimeRouter", _SpyRouter
    )
    await _run(_app(regime_v2_enabled=True), _snapshot())
    assert "route_with_probabilities" in _SpyRouter.calls
    assert "route" not in _SpyRouter.calls


# ---------------- 3/4. V3 stash authority ----------------


async def test_forecast_always_stashes_canonical_regime_state_v3() -> None:
    for flag in (False, True):
        snap = _snapshot()
        await _run(_app(regime_v2_enabled=flag), snap)
        # RED: run_forecast never writes regime_state_v3 today (stash is
        # flag-gated and only writes the regime_v2 alias key).
        assert snap.metadata.get("regime_state_v3") is not None


async def test_regime_v2_metadata_is_v3_derived_alias() -> None:
    """Compatibility metadata regime_v2 must carry V3 classes (alias, not authority)."""
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    snap = _snapshot()
    await _run(_app(regime_v2_enabled=True), snap)
    expected = RegimeEngineV3().assess(_snapshot()).classes
    alias = snap.metadata.get("regime_v2")
    assert alias is not None
    assert alias == expected


# ---------------- 5. Provenance contract ----------------


def test_build_regime_version_format_and_fingerprint() -> None:
    from sigforge.application.regime_version import build_regime_version

    v = build_regime_version(k2=200.0, k3=350.0)
    assert v.startswith("v3:state_v2:")
    fp = v.split(":", 2)[2]
    assert len(fp) == 64
    assert build_regime_version(k2=200.0, k3=350.0) == v  # deterministic
    assert build_regime_version(k2=201.0, k3=350.0) != v  # params fingerprint


def test_regime_version_never_fabricated() -> None:
    # Missing canonical params must fail closed (no fake fingerprint).
    from sigforge.application.regime_version import build_regime_version

    with pytest.raises((TypeError, ValueError)):
        build_regime_version()  # type: ignore[call-arg]


def test_regime_version_from_settings_matches_builder() -> None:
    from sigforge.application.regime_version import (
        build_regime_version,
        regime_version_from_settings,
    )

    settings = SimpleNamespace(forecast=SimpleNamespace(regime_k2=200.0, regime_k3=350.0))
    assert regime_version_from_settings(settings) == build_regime_version(k2=200.0, k3=350.0)
    assert regime_version_from_settings(None) is None  # no fabrication
    assert regime_version_from_settings(SimpleNamespace(forecast=None)) is None


def test_decision_provenance_v2_carries_regime_version() -> None:
    from sigforge.contracts.provenance import DecisionProvenance
    from sigforge.layer4_decision.provenance import build_provenance_v2

    intent = _intent()
    with_v = build_provenance_v2(intent, regime_version="v3:state_v2:abc123")
    assert with_v.decision_provenance is not None
    assert with_v.decision_provenance.regime_version == "v3:state_v2:abc123"
    assert "regime_version" not in with_v.decision_provenance.missing_fields

    without = build_provenance_v2(intent)
    assert without.decision_provenance is not None
    assert without.decision_provenance.regime_version is None
    assert "regime_version" in without.decision_provenance.missing_fields


# ---------------- 6. Authority parity / fail-closed ----------------


def _green(**overrides) -> dict:
    base = {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "ar-1",
        "expected_edge_bps": 12.5,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "min_samples": 10,
        "min_edge_bps": 8.0,
        "human_approved": True,
    }
    base.update(overrides)
    return base


def test_authority_regime_ok_true_passes_v3_parity() -> None:
    result = evaluate_alpha_authority(**_green())
    assert result.allowed is True


def test_authority_regime_mismatch_stays_fail_closed() -> None:
    result = evaluate_alpha_authority(**_green(regime_ok=False))
    assert result.allowed is False
    assert any("regime" in r for r in result.reasons)


# ---------------- 7/8. Label contract & historical immutability ----------------


def test_new_label_contract_version_is_pit_v3() -> None:
    from sigforge.layer7_evolution.alpha import regime_label

    assert regime_label.DEFAULT_LABEL_VERSION == "pit_v3"  # RED: still pit_v2


def test_historical_v2_labels_preserved_immutable(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.regime_label import RegimeLabelStore

    store = RegimeLabelStore(tmp_path / "labels.db")
    store.upsert(
        ts="2026-08-01",
        symbol="BTC/USDT",
        label="trending",
        label_version="pit_v2",
        source="regime_engine_v2",
    )
    store.upsert(
        ts="2026-08-01",
        symbol="BTC/USDT",
        label="ranging",
        label_version="pit_v3",
        source="regime_engine_v3",
    )
    v2 = store.label_for("2026-08-01", "BTC/USDT", label_version="pit_v2")
    v3 = store.label_for("2026-08-01", "BTC/USDT", label_version="pit_v3")
    assert v2 == "trending"  # historical evidence untouched
    assert v3 == "ranging"  # same ts different version coexist (no overwrite)


def test_new_annotation_default_is_pit_v3_regime_engine_v3(tmp_path) -> None:
    import sqlite3

    from sigforge.layer7_evolution.alpha.regime_label import (
        DEFAULT_LABEL_SOURCE,
        RegimeLabelStore,
        annotate_regime_labels,
    )

    assert DEFAULT_LABEL_SOURCE == "regime_engine_v3"
    store = RegimeLabelStore(tmp_path / "labels.db")
    bars = _snapshot().ohlcv
    result = annotate_regime_labels(
        store,
        "BTC/USDT",
        ts_list=["2026-08-01"],
        ohlcv_provider=lambda day, lookback: bars,
    )
    assert result["labelled"] == 1
    label = store.label_for("2026-08-01", "BTC/USDT")  # default pit_v3
    assert label is not None
    conn = sqlite3.connect(store.path)
    row = conn.execute(
        "SELECT source FROM regime_label WHERE ts='2026-08-01'"
        " AND symbol='BTC/USDT' AND label_version='pit_v3'"
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == "regime_engine_v3"


def test_training_rows_use_v3_regime_adapter() -> None:
    from sigforge.layer2_forecast.regime_engine_v3 import (
        RegimeEngineV3,
        detect_training_regime_v3,
    )
    from sigforge.layer2_forecast.training.dataset import build_training_rows

    bars = _snapshot().ohlcv
    assert detect_training_regime_v3(bars) == RegimeEngineV3().assess(_snapshot()).dominant
    rows = build_training_rows(bars, horizon=1, min_bars=1)
    assert rows  # build executes via the V3 adapter
    assert all(r.regime in {"trending", "ranging", "high_volatility"} for r in rows)


def test_v2_training_compat_function_still_callable() -> None:
    from sigforge.layer2_forecast.regime_engine_v2 import detect_training_regime
    from sigforge.layer2_forecast.regime_engine_v3 import detect_training_regime_v3

    bars = _snapshot().ohlcv
    # V2 module function is V3-backed (Node 2) and remains callable for
    # historical/parity callers; canonical new builds use the v3 adapter.
    assert detect_training_regime(bars) == detect_training_regime_v3(bars)


def test_production_route_v2_caller_census_zero_and_flag_deprecated() -> None:
    """Guard: production run_forecast must never re-introduce the V2 route()
    call or the regime_v2_enabled engine selector."""
    import inspect

    from sigforge.application.decision_pipeline import run_forecast

    src = inspect.getsource(run_forecast)
    assert "route_with_probabilities" in src  # V3 routing is the production path
    assert "router.route(snapshot" not in src  # V2 legacy route() not reachable
    # regime_v2_enabled must never reappear as an engine-selection condition.
    assert not any(
        "if" in line and "regime_v2_enabled" in line for line in src.splitlines()
    )
