"""P0-C Step C: offline candidate selection E2E (service + CLI, no network)."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.opportunity_service import run_candidate_selection
from sigforge.cli import candidate as cli_candidate
from sigforge.core.config.settings import SigForgeSettings, UniverseSettings
from sigforge.layer2_factor.store import FactorPanelStore

FINGERPRINT = "973815b94920"
SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT"]


def _seed_env(
    tmp_path: Path, *, n_symbols: int = 5, panel_extra: tuple[str, ...] = ()
) -> Path:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    symbols = SYMBOLS[:n_symbols]

    (data_dir / "universe").mkdir(exist_ok=True)
    (data_dir / "universe" / "binance_spot_v2.json").write_text(
        json.dumps({"fingerprint": FINGERPRINT, "symbols": symbols}),
        encoding="utf-8",
    )
    symbols = symbols + list(panel_extra)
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
        json.dumps({"volumes": {s: 1e9 - i * 1e7 for i, s in enumerate(symbols)}}),
        encoding="utf-8",
    )

    store = FactorPanelStore(data_dir / "factor_panel_phase13.db")
    ts = "2026-08-11T04:00:00+00:00"
    for i, sym in enumerate(symbols):
        store.upsert_factors(
            ts=ts,
            exchange="binance",
            symbol=sym,
            factors={
                "return_7d": float(len(symbols) - i),  # BTC highest
                "volatility_20d": 0.5,
                "volume_ratio": 1.0,
                "funding_zscore": 0.0,
                "volume_ping_1h": 0.0,
                "net_vol_1h_pct": 0.0,
            },
            tier="fast",
        )
    return data_dir


def _settings() -> SigForgeSettings:
    return SigForgeSettings(
        universe=UniverseSettings(
            mode="universe",
            market_type="spot",
            exchange="binance",
            refresh_hours=6,
        )
    )


def test_service_e2e_candidate_selection(tmp_path) -> None:
    data_dir = _seed_env(tmp_path)
    result = run_candidate_selection(
        _settings(),
        data_dir,
        profile_name="universe_momentum",
        top_k=3,
        exchange="binance",
        timeframe="4h",
    )
    assert len(result.candidates) == 3
    assert result.candidates[0].symbol == "BTC/USDT"
    assert result.candidates[0].candidate_rank == 1
    assert result.candidates[0].selection_reason == "rank_top_k"
    assert result.candidates[0].composite_score is not None
    assert result.candidates[0].factor_coverage == 1.0
    assert {r["symbol"] for r in result.rejected} == {"BNB/USDT", "XRP/USDT"}
    assert all(r["reason"] == "excluded_rank" for r in result.rejected)

    prov = result.universe_provenance
    assert prov.fingerprint == FINGERPRINT
    assert prov.universe_version == "binance_spot_v2"  # current default (OI-17)
    assert prov.market_type == "spot"  # derived from contract universe_version
    assert prov.fresh is True
    assert prov.symbols_scanned == 5
    assert any("rank_source=profile_weights_intersection" in f for f in prov.filters_applied)

    # deterministic
    again = run_candidate_selection(
        _settings(), data_dir, profile_name="universe_momentum", top_k=3,
        exchange="binance", timeframe="4h",
    )
    assert again.model_dump(mode="json") == result.model_dump(mode="json")


def test_service_excludes_panel_symbols_outside_universe(tmp_path) -> None:
    # A v1-era panel still holds MATIC/USDT; the v2 contract does not list it.
    data_dir = _seed_env(tmp_path, panel_extra=("MATIC/USDT",))
    result = run_candidate_selection(
        _settings(), data_dir, profile_name="universe_momentum", top_k=10,
        exchange="binance", timeframe="4h",
    )
    assert "MATIC/USDT" not in {c.symbol for c in result.candidates}
    assert {"symbol": "MATIC/USDT", "reason": "excluded_universe",
            "detail": "symbol not in universe contract"} in result.rejected
    assert result.universe_provenance.symbols_scanned == 5
    assert "universe_contract_symbols" in result.universe_provenance.filters_applied


def test_service_fail_closed_without_panel(tmp_path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    result = run_candidate_selection(
        _settings(), data_dir, panel_db=data_dir / "missing.db", exchange="binance"
    )
    assert result.candidates == []
    assert result.message == "no factor panel data (fail-closed)"


def test_cli_candidate_json(tmp_path, capsys) -> None:
    data_dir = _seed_env(tmp_path)
    args = argparse.Namespace(
        profile="universe_momentum",
        top=3,
        panel_db=str(data_dir / "factor_panel_phase13.db"),
        universe_contract=str(data_dir / "universe" / "binance_spot_v2.json"),
        exchange="binance",
        timeframe="4h",
        min_volume_usdt=None,
        refresh_universe=False,
        config_dir="config",
        data_dir=str(data_dir),
        json=True,
    )
    rc = cli_candidate.dispatch("candidate", args)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["candidates"][0]["symbol"] == "BTC/USDT"
    assert payload["universe_provenance"]["fingerprint"] == FINGERPRINT
