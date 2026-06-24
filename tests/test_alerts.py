from __future__ import annotations

from datetime import datetime, timezone

from sigforge.application.alerts.engine import AlertCandidate, AlertEngine, AlertStateStore
from sigforge.application.alerts.card_builder import build_alert_markdown
from sigforge.core.config.settings import AlertSettings
from sigforge.layer4_decision.reports.schema import (
    AnalysisReport,
    CommitteeSection,
    CoreConclusion,
    DataPerspective,
    IntelligenceSection,
    TradeHint,
    WatchPlan,
)


def _minimal_report(*, bias: str = "bullish") -> AnalysisReport:
    from datetime import datetime, timezone

    quality = __import__(
        "sigforge.layer1_data.quality", fromlist=["DataQualityReport"]
    ).DataQualityReport(score=80, grade="B", issues=[])
    return AnalysisReport(
        trace_id="trace1",
        symbol="BTC/USDT",
        timeframe="1h",
        regime="ranging",
        generated_at=datetime.now(timezone.utc),
        core_conclusion=CoreConclusion(
            bias=bias,  # type: ignore[arg-type]
            trend="up",
            confidence=0.72,
            one_liner="测试理由",
        ),
        data_perspective=DataPerspective(price=60000.0, data_quality=quality),
        intelligence=IntelligenceSection(
            market_summary="summary",
            bull_case="bull",
            bear_case="bear",
            debate_summary="debate",
        ),
        watch_plan=WatchPlan(
            support_levels=[59000.0],
            resistance_levels=[62000.0],
            invalidation="跌破支撑",
        ),
        committee=CommitteeSection(dissent=["technical: short"]),
        trade_hint=TradeHint(suggested_action="hold"),
    )


def test_alert_fires_on_direction_change(tmp_path):
    store = AlertStateStore(tmp_path / "alert_state.json")
    engine = AlertEngine(AlertSettings(min_confidence=0.6, cooldown_minutes=30), store)
    store.save("BTC/USDT", "1h", action="hold", bias="neutral", pushed_at=None)
    cand = AlertCandidate(
        symbol="BTC/USDT",
        timeframe="1h",
        action="open_long",
        bias="bullish",
        confidence=0.72,
        risk_approved=True,
        trace_id="abc",
    )
    assert engine.should_push(cand) is True


def test_alert_blocked_by_cooldown(tmp_path):
    store = AlertStateStore(tmp_path / "alert_state.json")
    engine = AlertEngine(AlertSettings(cooldown_minutes=30), store)
    store.save(
        "BTC/USDT",
        "1h",
        action="open_long",
        bias="bullish",
        pushed_at=datetime.now(timezone.utc),
    )
    cand = AlertCandidate(
        symbol="BTC/USDT",
        timeframe="1h",
        action="open_long",
        bias="bullish",
        confidence=0.8,
        risk_approved=True,
        trace_id="x",
    )
    assert engine.should_push(cand) is False


def test_alert_history_roundtrip(tmp_path):
    store = AlertStateStore(tmp_path / "alert_state.json")
    store.append_history(
        symbol="ETH/USDT",
        timeframe="15m",
        action="open_short",
        bias="bearish",
        trace_id="abc",
        pushed_at=datetime.now(timezone.utc),
    )
    rows = store.list_history(limit=10)
    assert len(rows) == 1
    assert rows[0]["symbol"] == "ETH/USDT"


def test_build_alert_card_long():
    report = _minimal_report()
    md = build_alert_markdown(
        report,
        action="open_long",
        timeframe="15m",
        signal_accuracy_line="历史信号胜率 62% (31/50)",
    )
    assert "做多" in md
    assert "15m" in md
    assert "BTC/USDT" in md
    assert "L7 信号" in md
