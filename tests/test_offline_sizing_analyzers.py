from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.web_scrape.news_source import ObscuraWebNewsSource
from sigforge.layer1_data.sources.web_scrape.obscura_client import ObscuraFetchClient, domain_allowed
from sigforge.layer3_research.hypothesis import generate_factor_hypothesis
from sigforge.layer7_evolution.alpha.analyzers import compute_alpha_analyzers
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.rl.offline_sizing import (
    load_offline_sizing_multiplier,
    save_offline_sizing_policy,
    train_offline_sizing_policy,
)


def test_domain_allowed():
    assert domain_allowed("https://www.coindesk.com/x", ["coindesk.com"])
    assert not domain_allowed("https://evil.com", ["coindesk.com"])


@pytest.mark.asyncio
async def test_obscura_http_fallback(monkeypatch):
    client = ObscuraFetchClient(obscura_cmd="nonexistent_obscura_cmd_xyz")

    async def fake_http(url: str) -> str | None:
        return f"body for {url}"

    monkeypatch.setattr(client, "_fetch_via_http", fake_http)
    text = await client.fetch_text("https://example.com/page")
    assert "body for" in (text or "")


@pytest.mark.asyncio
async def test_web_news_source(monkeypatch):
    src = ObscuraWebNewsSource(urls=["https://example.com/a"], allowed_domains=["example.com"])

    async def fake_fetch(url: str) -> str | None:
        return "hello world"

    monkeypatch.setattr(src._client, "fetch_text", fake_fetch)
    items = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.NEWS, limit=3))
    assert len(items) == 1
    assert items[0]["source"] == "obscura_web"


@pytest.mark.asyncio
async def test_rule_hypothesis():
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer7_evolution.alpha.draft import draft_from_legacy, legacy_alignment_report

    snap = MarketSnapshot(symbol="BTC/USDT", funding_rate=0.001)
    with pytest.warns(DeprecationWarning):
        hyp = await generate_factor_hypothesis("BTC/USDT", snap, [], use_llm=False)
    assert hyp.factor_id in ("funding_zscore", "return_7d", "liq_bias")

    # A2 M4: the generator is deprecated but kept as a Legacy Adapter; its
    # output must still lift into the Draft Pipeline with explicit gaps.
    result = draft_from_legacy(hyp)
    assert result.draft.source == hyp.factor_id
    assert result.draft.description == hyp.description
    assert "expected_direction" in result.missing_fields
    report = legacy_alignment_report(result)
    assert report["status"] == "deprecated"
    assert report["mapped_fields"] == ["source", "description", "rationale"]

    assert hyp.factor_id in ("funding_zscore", "return_7d", "liq_bias")


def test_offline_sizing_and_analyzers(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    for i, pnl in enumerate([0.01, -0.005, 0.02, 0.015, -0.002, 0.008, 0.004, 0.006, -0.001, 0.012]):
        ledger.append(
            trace_id=f"t{i}",
            symbol="BTC/USDT",
            kind="live_alpha",
            payload={"pnl_pct": pnl, "alpha_bps": pnl * 10000},
        )
    policy = train_offline_sizing_policy(ledger, min_samples=5)
    assert policy.sample_n == 10
    assert 0.5 <= policy.size_multiplier <= 1.2
    out = tmp_path / "sizing.json"
    save_offline_sizing_policy(out, policy)
    assert load_offline_sizing_multiplier(out) == policy.size_multiplier

    analyzers = compute_alpha_analyzers(ledger)
    assert analyzers.sample_n == 10
    assert analyzers.sharpe_ratio is not None
