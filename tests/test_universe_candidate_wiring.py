"""P0-C Production Wiring: flag + TradeService assembly (TDD)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.application.opportunity_service import candidate_selection_enabled
from sigforge.application.trade_service import TradeService
from sigforge.core.config.settings import (
    AnalysisProfileSettings,
    AnalysisSettings,
    SigForgeSettings,
    UniverseSettings,
)
from sigforge.layer2_factor.opportunity import (
    CandidateOpportunity,
    CandidateSelection,
    UniverseProvenance,
)
from sigforge.layer2_factor.store import FactorPanelStore


def _settings(*, wiring: bool) -> SigForgeSettings:
    return SigForgeSettings(
        analysis=AnalysisSettings(
            default_profile="wiring_test",
            profiles={
                "wiring_test": AnalysisProfileSettings(
                    universe_to_candidate_v0=wiring
                )
            },
        )
    )


def test_flag_default_off() -> None:
    assert AnalysisProfileSettings().universe_to_candidate_v0 is False


def test_candidate_selection_enabled() -> None:
    assert candidate_selection_enabled(_settings(wiring=False)) is False
    assert candidate_selection_enabled(_settings(wiring=True), "wiring_test") is True


def _seed_env(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    (data_dir / "universe").mkdir(parents=True, exist_ok=True)
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    (data_dir / "universe" / "binance_spot_v1.json").write_text(
        json.dumps({"fingerprint": "fp", "symbols": symbols}), encoding="utf-8"
    )
    (data_dir / "universe" / "markets_cache.json").write_text(
        json.dumps(
            {
                "cached_at": datetime.now(timezone.utc).isoformat(),
                "symbols": symbols,
                "raw_count": len(symbols),
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "universe" / "ticker_cache.json").write_text(
        json.dumps({"volumes": {s: 1e9 for s in symbols}}), encoding="utf-8"
    )
    store = FactorPanelStore(data_dir / "factor_panel_phase13.db")
    ts = "2026-08-11T04:00:00+00:00"
    for i, sym in enumerate(symbols):
        store.upsert_factors(
            ts=ts, exchange="binance", symbol=sym,
            factors={"ret_24h": float(len(symbols) - i)},
            tier="fast",
        )
    return data_dir


def _fixture_selection() -> CandidateSelection:
    return CandidateSelection(
        profile="wiring_test",
        ts="2026-08-11T04:00:00+00:00",
        timeframe="4h",
        universe_provenance=UniverseProvenance(
            universe_version="binance_spot_v1",
            fingerprint="fp",
            exchange="binance",
            market_type="spot",
            fresh=True,
        ),
        candidates=[
            CandidateOpportunity(
                symbol="BTC/USDT",
                candidate_rank=1,
                composite_score=2.0,
                factors={"ret_24h": 0.01},
                factor_coverage=1.0,
                selection_reason="rank_top_k",
            )
        ],
    )


def test_run_candidate_selection_offline(tmp_path) -> None:
    from sigforge.application.opportunity_service import run_candidate_selection

    data_dir = _seed_env(tmp_path)
    result = run_candidate_selection(
        _settings(wiring=True),
        data_dir,
        profile_name="wiring_test",
        exchange="binance",
        timeframe="4h",
    )
    assert len(result.candidates) >= 1
    assert result.candidates[0].symbol == "BTC/USDT"
    assert result.universe_provenance.fingerprint == "fp"


class _Sentinel(Exception):
    pass


@pytest.mark.asyncio
async def test_trade_flag_on_passes_candidate_selection(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_settings(wiring=True),
    )
    service = TradeService(app)
    fixture = _fixture_selection()
    monkeypatch.setattr(
        "sigforge.application.trade_service.run_candidate_selection",
        lambda *a, **k: fixture,
    )
    captured: dict = {}

    async def _spy_analyze(self, symbol: str, **kwargs):
        captured.update(kwargs)
        raise _Sentinel("analyze called")

    monkeypatch.setattr(AnalyzeService, "analyze", _spy_analyze)
    with pytest.raises(_Sentinel):
        await service.trade("BTC/USDT", profile="wiring_test")
    assert captured.get("candidate_selection") is fixture


@pytest.mark.asyncio
async def test_trade_always_runs_candidate_selection(tmp_path, monkeypatch) -> None:
    """Candidate resolution is unconditional: profile flags no longer suppress it."""
    data_dir = tmp_path / "data"
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_settings(wiring=False),
    )
    service = TradeService(app)
    captured: dict = {}

    async def _spy_analyze(self, symbol: str, **kwargs):
        captured.update(kwargs)
        raise _Sentinel("analyze called")

    monkeypatch.setattr(AnalyzeService, "analyze", _spy_analyze)
    with pytest.raises(_Sentinel):
        await service.trade("BTC/USDT", profile="wiring_test")
    selection = captured.get("candidate_selection")
    assert selection is not None
    assert getattr(selection, "candidates", None) == []
