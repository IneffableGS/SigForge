"""OI-36 decision use: a delisting announcement for the symbol vetoes new positions."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.exchange_events import exchange_events_for
from sigforge.layer1_data.sources.binance_announcements import DB_PATH, AnnouncementStore
from sigforge.layer4_decision.agents.risk import RiskAgent
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.schema import DebateConclusion
from tests.test_decision_orchestrator import _bullish_inputs

NOW = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)


def _store(tmp_path, *, title, days_ago=1, catalog_id=161, synced_hours_ago=0.2):
    store = AnnouncementStore(tmp_path / DB_PATH)
    release = int((NOW - timedelta(days=days_ago)).timestamp() * 1000)
    store.add([{"id": 1, "code": "c", "catalog_id": catalog_id,
                "catalog_name": "Delisting" if catalog_id == 161 else "New Cryptocurrency Listing",
                "title": title, "release_ms": release}], ["BTC", "OP"])
    (store.path.parent / "status.json").write_text(
        json.dumps({"finished_utc": (NOW - timedelta(hours=synced_hours_ago)).isoformat(), "errors": []}),
        encoding="utf-8")


def test_events_for_the_symbol_and_their_status(tmp_path):
    assert exchange_events_for("OP/USDT", tmp_path, now=NOW)["status"] == "missing"
    _store(tmp_path, title="Binance Futures Will Delist OPUSDT Perpetual")
    ev = exchange_events_for("OP/USDT:USDT", tmp_path, now=NOW)
    assert ev["status"] == "ok" and len(ev["delisting"]) == 1
    assert exchange_events_for("BTC/USDT", tmp_path, now=NOW)["delisting"] == []
    assert exchange_events_for("OP/USDT", tmp_path, now=NOW + timedelta(hours=3))["status"] == "stale"
    assert exchange_events_for("OP/USDT", tmp_path, now=NOW + timedelta(days=40))["delisting"] == []  # window


def test_risk_agent_vetoes_on_delisting_only():
    debate = DebateConclusion(bias="long", confidence=0.8, summary="x")
    assert RiskAgent().assess(debate).approved
    listing = {"delisting": [], "listing": [{"title": "Binance Will List X"}]}
    assert RiskAgent().assess(debate, exchange_events=listing).approved
    out = RiskAgent().assess(debate, exchange_events={"delisting": [{"title": "Binance Will Delist BTC"}]})
    assert not out.approved and out.risk_score == 1.0 and any("下架" in n for n in out.notes)


@pytest.mark.asyncio
async def test_orchestrator_holds_when_the_snapshot_carries_a_delisting():
    snapshot, forecast, research = _bullish_inputs()
    state, intent = await DecisionOrchestrator().analyze("BTC/USDT", snapshot, forecast, research, publish=False)
    assert state["decision"].action == "open_long"
    snapshot.metadata["exchange_events"] = {"status": "ok", "delisting": [{"title": "Binance Will Delist BTC"}]}
    state, intent = await DecisionOrchestrator().analyze("BTC/USDT", snapshot, forecast, research, publish=False)
    assert state["decision"].action == "hold" and intent is None


def test_unknown_announcement_data_blocks_only_in_execution_modes(tmp_path):
    missing = exchange_events_for("BTC/USDT", tmp_path, now=NOW, fail_closed=True)
    assert missing["block_new_positions"] and "missing" in missing["block_reason"]
    assert not exchange_events_for("BTC/USDT", tmp_path, now=NOW)["block_new_positions"]  # analysis
    _store(tmp_path, title="Binance Will List FOO")
    fresh = exchange_events_for("BTC/USDT", tmp_path, now=NOW, fail_closed=True)
    assert fresh["status"] == "ok" and not fresh["block_new_positions"]
    stale = exchange_events_for("BTC/USDT", tmp_path, now=NOW + timedelta(hours=3), fail_closed=True)
    assert stale["block_new_positions"] and "stale" in stale["block_reason"]
    debate = DebateConclusion(bias="long", confidence=0.8, summary="x")
    out = RiskAgent().assess(debate, exchange_events=stale)
    assert not out.approved and any("执行模式" in n for n in out.notes)
