"""Tests for P1 immediate deepen (1-7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from sigforge.layer1_data.sources.news import regulatory_metadata_for_source
from sigforge.layer2_factor.mining.gp import MinedFactorResult
from sigforge.layer2_factor.mining.ingest import ingest_mined_factors
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.paper_live_gap import build_paper_live_gap_report
from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import TradeOutcome
from sigforge.layer7_evolution.weights_status import build_weights_status


def test_regulatory_metadata_for_sec():
    meta = regulatory_metadata_for_source("https://www.sec.gov/news/pressreleases.rss")
    assert meta["regulatory_tag"] == "sec"
    assert meta["impact_hint"] == "high"


@pytest.mark.asyncio
async def test_optimizer_writes_weights_when_not_dry_run(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        yaml.safe_dump({"ranging": {"technical": 0.5, "flow": 0.5}}),
        encoding="utf-8",
    )
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.03,
        agent_votes={"technical": {"bias": "long", "confidence": 0.9}},
        regime="ranging",
    )
    ev = await TradeEvaluator().evaluate("t1", outcome)
    patch = await RegimeWeightOptimizer(config_dir=config_dir, min_trades=1).propose_update(
        [ev], regime="ranging", dry_run=False
    )
    assert patch.dry_run is False
    loaded = yaml.safe_load((config_dir / "sigforge_regime_weights.yaml").read_text(encoding="utf-8"))
    assert loaded["ranging"]["technical"] != 0.5


def test_optimizer_adds_unknown_json_seat(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        yaml.safe_dump({"ranging": {"technical": 1.0}}),
        encoding="utf-8",
    )
    opt = RegimeWeightOptimizer(config_dir=config_dir, min_trades=1)
    updated = opt._apply_adjustments(
        {"ranging": {"technical": 1.0}},
        {"trend_follower": 0.1},
        "ranging",
    )
    assert "trend_follower" in updated["ranging"]


def test_ingest_mined_factors_writes_panel(tmp_path):
    store = FactorPanelStore(tmp_path / "factor.db")
    ts = "2026-01-01T00:00:00+00:00"
    store.upsert_factors(
        ts=ts,
        exchange="binance",
        symbol="BTC/USDT",
        factors={"return_7d": 0.1, "funding_zscore": 0.2},
    )
    store.upsert_forward_returns(
        ts=ts,
        exchange="binance",
        symbol="BTC/USDT",
        returns={"4h": 0.01},
    )
    results = [
        MinedFactorResult(
            expression="return_7d + funding_zscore",
            factor_id="gp_test01",
            ic_mean=0.05,
            sample_n=1,
            passed_gate=True,
        )
    ]
    ingested = ingest_mined_factors(
        store,
        results,
        exchange="binance",
        base_factor_ids=["return_7d", "funding_zscore"],
        horizon="4h",
        catalog_path=tmp_path / "catalog.json",
    )
    assert ingested
    panel = store.load_panel(ts=ts, exchange="binance")
    assert ingested[0] in panel["BTC/USDT"]
    assert (tmp_path / "catalog.json").exists()


def test_paper_live_gap_report(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="p1",
        symbol="BTC/USDT",
        kind="paper_alpha",
        payload={"alpha_bps": 10.0, "excess_alpha_bps": 5.0},
    )
    ledger.append(
        trace_id="l1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"alpha_bps": 8.0, "excess_alpha_bps": 3.0},
    )
    ledger.append(
        trace_id="p1",
        symbol="BTC/USDT",
        kind="execution_gap",
        payload={"gap_bps": 2.0, "engine": "paper"},
    )
    ledger.append(
        trace_id="l1",
        symbol="BTC/USDT",
        kind="execution_gap",
        payload={"gap_bps": 5.0, "engine": "live"},
    )
    report = build_paper_live_gap_report(ledger, window="30d")
    assert len(report.symbols) == 1
    row = report.symbols[0]
    assert row.paper_n == 1 and row.live_n == 1
    assert row.alpha_delta_bps == pytest.approx(2.0)


def test_llm_client_ollama_base_url(monkeypatch):
    from sigforge.core.config.settings import LLMSettings
    from sigforge.intelligence.llm_client import create_chat_client, resolve_base_url

    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    settings = LLMSettings(provider="ollama", model="llama3.2", base_url="")
    assert resolve_base_url(settings) == "http://127.0.0.1:11434/v1"
    client = create_chat_client(settings)
    assert client is not None
    assert client.provider == "ollama"


def test_llm_model_env_overrides_config(monkeypatch):
    from sigforge.core.config.settings import LLMSettings
    from sigforge.intelligence.llm_client import create_chat_client, resolve_model

    settings = LLMSettings(provider="openai", model="gpt-4o-mini", base_url="")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert resolve_model(settings) == "gpt-4o-mini"
    monkeypatch.setenv("LLM_MODEL", "  provider-model  ")
    assert resolve_model(settings) == "provider-model"
    client = create_chat_client(settings)
    assert client is not None
    assert client.model == "provider-model"


def test_weights_status_json():
    status = build_weights_status("config", regime="ranging")
    assert "ranging" in status["regimes"]
