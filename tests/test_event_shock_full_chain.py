"""Phase E: deterministic EventShock full-chain harness (6 paths).

Each path drives: EventShockVerdict -> PM -> venue-minimum/B1 -> Decision
Ledger -> event_shock_ledger (replay). No production semantics change.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.venue_filters import VenueOrderValidator
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.event_shock import evaluate_event_shock
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    DebateRound,
    RiskAssessment,
)
from sigforge.persistence.event_shock_ledger import EventShockLedger


def _bars(high_vol: bool):
    if not high_vol:
        return [
            OHLCVBar(
                timestamp=i * 3_600_000,
                open=100.0,
                high=100.1,
                low=99.9,
                close=100.0,
                volume=10.0,
            )
            for i in range(30)
        ]
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=90.0 if i % 2 == 0 else 110.0,
            high=(90.0 if i % 2 == 0 else 110.0) * 1.03,
            low=(90.0 if i % 2 == 0 else 110.0) * 0.97,
            close=90.0 if i % 2 == 0 else 110.0,
            volume=10.0,
        )
        for i in range(30)
    ]


def _snapshot(*, urgency: float, engine: str, signal: float, high_vol: bool, news: bool = True):
    items = []
    if news:
        ts = datetime.now(timezone.utc) - timedelta(hours=1)
        items = [
            NewsItem(
                title=f"e{i}",
                url=f"https://example.com/{i}",
                published_at=ts,
                source="test",
            )
            for i in range(2)
        ]
    meta = (
        {
            "news_intelligence": {
                "urgency": urgency,
                "engine": engine,
                "news_signal": signal,
                "headline_count": 2,
                "news_available": True,
            }
        }
        if news
        else {}
    )
    return MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars(high_vol), news=items, metadata=meta)


def _reports(bias: str):
    bias_conf = 0.55 if bias != "neutral" else 0.4
    return [
        AnalystReport(agent_id="technical", bias=bias, confidence=bias_conf, thesis="t"),
        AnalystReport(agent_id="flow", bias=bias, confidence=0.5, thesis="t"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="t"),
        AnalystReport(agent_id="sentiment", bias=bias, confidence=0.5, thesis="t"),
    ]


def _pm():
    return PortfolioManagerAgent(
        weights={
            "ranging": {
                "technical": 0.5,
                "flow": 0.2,
                "macro": 0.15,
                "sentiment": 0.15,
            }
        }
    )


def _run_pm(verdict: dict, reports, venue_min: float | None):
    return _pm().decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars(False)),
        reports,
        DebateConclusion(
            bias="long" if reports[0].bias == "long" else "short",
            confidence=0.5,
            summary="t",
            rounds=[
                DebateRound(
                    round_num=1,
                    bull_thesis="u",
                    bear_thesis="d",
                    bull_confidence=0.5,
                    bear_confidence=0.5,
                )
            ],
        ),
        RiskAssessment(approved=True, risk_score=0.2, notes=[]),
        "ranging",
        venue_min_size_pct=venue_min,
        event_shock=verdict,
    )


def _b1(decision, price: Decimal = Decimal("75.48")):
    class _Ex:
        def market_filters(self, symbol):
            return {"min_qty": "0.01", "step_size": "0.01", "min_notional": "5"}

        def amount_to_precision(self, symbol, amount):
            return (amount / Decimal("0.01")).to_integral_value(
                rounding="ROUND_FLOOR"
            ) * Decimal("0.01")

    intent = type(
        "I",
        (),
        {
            "symbol": "SOL/USDT",
            "entry": type("E", (), {"size_pct_equity": Decimal(str(decision.position_size))})(),
            "leverage": 1,
        },
    )()
    return VenueOrderValidator(_Ex()).validate_intent(
        intent, price=price, equity=Decimal("120.0")
    )


def _ledger_replay(tmp_path, verdict: dict):
    ledger = EventShockLedger(Path(tmp_path) / "es.db")
    ledger.record(
        trace_id="trace-e",
        symbol="SOL/USDT",
        verdict=verdict,
        ts=datetime.now(timezone.utc).isoformat(),
    )
    return ledger.read("trace-e")


def test_path_none_normal() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.1, engine="keyword", signal=0.0, high_vol=False)
    )
    assert v.tier == "none"
    d = _run_pm(v.to_dict(), _reports("long"), venue_min=0.0441)
    assert d.action == "open_long"
    assert d.position_size == pytest.approx(0.0441)  # floor applied
    b1 = _b1(d)
    assert b1.ok is True  # floored size >= minExec
    rec = _ledger_replay(__import__("tempfile").mkdtemp(), v.to_dict())
    assert rec["tier"] == "none"


def test_path_medium_reduces_size() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.5, engine="keyword", signal=0.2, high_vol=False)
    )
    assert v.tier == "medium"
    assert v.size_mult == 0.5 and v.confidence_cap == 0.6
    d = _run_pm(v.to_dict(), _reports("long"), venue_min=0.0441)
    assert d.action == "open_long"
    assert d.position_size == pytest.approx(0.02)  # natural 0.04 * 0.5
    b1 = _b1(d)
    assert b1.ok is False
    assert "size_below_venue_min" in b1.reason


def test_path_major_same_direction_reduces_size() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.9, engine="llm", signal=-0.5, high_vol=True)
    )
    assert v.tier == "major"
    assert v.blocked_directions == frozenset({"long"})
    d = _run_pm(v.to_dict(), _reports("short"), venue_min=0.0441)
    assert d.action == "open_short"
    assert d.position_size == pytest.approx(0.03)  # natural 0.04 * 0.75
    assert _b1(d).ok is False  # below min -> B1 reject


def test_path_major_opposite_direction_vetoes() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.9, engine="llm", signal=-0.5, high_vol=True)
    )
    d = _run_pm(v.to_dict(), _reports("long"), venue_min=0.0441)
    assert d.action == "hold"
    assert "event_shock_directional_veto" in (d.rationale or "")


def test_path_major_unknown_blocks_all() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.9, engine="llm", signal=0.0, high_vol=True)
    )
    assert v.direction == "unknown"
    assert v.block_all_opens is True
    d = _run_pm(v.to_dict(), _reports("long"), venue_min=0.0441)
    assert d.action == "hold"
    assert "event_shock_block_all" in (d.rationale or "")


def test_path_missing_news_live_fail_closed() -> None:
    v = evaluate_event_shock(_snapshot(urgency=0.0, engine="keyword", signal=0.0, high_vol=False, news=False), live=True)
    assert v.tier == "major"
    assert v.block_all_opens is True
    assert v.reason == "missing_evidence"
    d = _run_pm(v.to_dict(), _reports("long"), venue_min=0.0441)
    assert d.action == "hold"


def test_ledger_replay_carries_full_contract() -> None:
    v = evaluate_event_shock(
        _snapshot(urgency=0.9, engine="llm", signal=-0.5, high_vol=True)
    )
    rec = _ledger_replay(__import__("tempfile").mkdtemp(), v.to_dict())
    assert rec["tier"] == "major"
    assert rec["blocked_directions"] == ["long"]
    assert rec["formula_version"] == "event_shock_v1.0"
    assert rec["volatility"] is not None
