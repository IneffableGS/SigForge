"""Phase 1 strategy v2 tests."""

from types import SimpleNamespace

import pytest

from sigforge.intelligence.news_intelligence import NewsIntelligence, score_headlines
from sigforge.layer1_data.models import NewsItem, MarketSnapshot


def test_score_headlines_bearish():
    news = [NewsItem(title="exchange hack and crash", source="t")]
    assert score_headlines(news) < 0


@pytest.mark.asyncio
async def test_news_intelligence_enrich_writes_metadata():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        news=[NewsItem(title="ETF rally surge", source="t")],
    )
    result = await NewsIntelligence(llm_enabled=False).enrich(snap)
    assert result.headline_count == 1
    assert "news_intelligence" in snap.metadata
    assert snap.metadata["news_intelligence"]["engine"] == "keyword"


def test_cli_admin_dispatch_exists():
    from sigforge.cli.admin import dispatch_admin, register_admin_parsers
    import argparse

    parent = argparse.ArgumentParser()
    sub = parent.add_subparsers(dest="admin_command")
    register_admin_parsers(sub)
    assert "backtest" in sub.choices
    assert callable(dispatch_admin)


@pytest.mark.asyncio
async def test_fill_ingest_missing_service_message_is_backend_neutral(monkeypatch, capsys):
    from sigforge.cli import admin
    from sigforge.application import factory

    monkeypatch.setattr(factory, "build_app", lambda *args, **kwargs: object())
    monkeypatch.setattr(factory, "build_fill_ingest_service", lambda _app: None)

    rc = await admin.cmd_fill_ingest(SimpleNamespace(testnet=False, live=False, json=False))

    assert rc == 1
    out = capsys.readouterr().out
    assert "evaluation ledger" in out
    assert "SignalBridge" in out
    assert "freqtrade" not in out.lower()


def test_pipeline_has_protector(tmp_path):
    from decimal import Decimal

    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "t.db")
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("100")})
    limits = RiskLimits(
        max_position_pct=0.2,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.05,
        max_open_positions=3,
        approval_timeout_sec=300,
        price_drift_pct=0.01,
    )
    pipe = ExecutionPipeline(ex, repo, limits)
    report = pipe.run_protector()
    assert "checked" in report
