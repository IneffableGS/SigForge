from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer1_data.quality import DataQualityReport
from sigforge.layer4_decision.reports.renderer import ReportRenderer
from sigforge.layer4_decision.reports.schema import (
    AgentSummary,
    AnalysisReport,
    CommitteeSection,
    CoreConclusion,
    DataPerspective,
    IntelligenceSection,
    TradeHint,
    WatchPlan,
)
from sigforge.layer4_decision.reports.tool_trace import compress_tool_trace
from sigforge.layer4_decision.schema import AnalystReport


def test_compress_tool_trace_formats_and_limits():
    assert compress_tool_trace(None) == ""
    assert compress_tool_trace([]) == ""

    trace = [
        {"name": "get_forecast_summary", "ok": True, "summary": "trend=up conf=0.72"},
        {"name": "datahub_get_funding", "ok": False, "error": "no hub"},
        {"name": "compute_indicators", "ok": True},
        {"name": "extra_tool", "ok": True, "summary": "ignored"},
    ]
    out = compress_tool_trace(trace, limit=3)
    assert "get_forecast_summary:ok(trend=up conf=0.72)" in out
    assert "datahub_get_funding:fail(no hub)" in out
    assert "compute_indicators:ok" in out
    assert "extra_tool" not in out
    assert len(out) <= 200


def test_builder_fills_tool_trace_summary_from_metadata():
    from sigforge.layer4_decision.reports.tool_trace import compress_tool_trace

    reports = [
        AnalystReport(
            agent_id="trend_follower",
            bias="long",
            confidence=0.7,
            thesis="trend up",
            metadata={
                "tool_trace": [
                    {
                        "name": "get_forecast_summary",
                        "ok": True,
                        "summary": "trend=up conf=0.72",
                    }
                ]
            },
        ),
        AnalystReport(
            agent_id="hardcoded",
            bias="neutral",
            confidence=0.5,
            thesis="n/a",
        ),
    ]
    summaries = [
        AgentSummary(
            agent_id=r.agent_id,
            bias=r.bias,
            confidence=r.confidence,
            thesis=r.thesis,
            tool_trace_summary=compress_tool_trace(
                r.metadata.get("tool_trace") if r.metadata else None
            ),
        )
        for r in reports
    ]
    assert "get_forecast_summary:ok(trend=up conf=0.72)" in summaries[0].tool_trace_summary
    assert summaries[1].tool_trace_summary == ""


def test_report_builder_wires_tool_trace_from_analyst_metadata():
    """Integration: ReportBuilder copies compressed tool_trace into AgentSummary."""
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
    from sigforge.layer4_decision.reports.builder import ReportBuilder
    from sigforge.layer4_decision.state import DecisionState

    bars = [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100 + i,
            high=101 + i,
            low=99 + i,
            close=100.5 + i,
            volume=10.0,
        )
        for i in range(30)
    ]
    snap = MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars, mark_price=120.0)
    reports = [
        AnalystReport(
            agent_id="funding_carry",
            bias="short",
            confidence=0.6,
            thesis="carry",
            metadata={
                "tool_trace": [
                    {"name": "datahub_get_funding", "ok": True, "summary": "fr=0.0002"},
                    {"name": "get_forecast_summary", "ok": True, "summary": "empty"},
                ]
            },
        )
    ]
    state: DecisionState = {
        "snapshot": snap,
        "analyst_reports": reports,
        "regime": "range",
    }
    report = ReportBuilder.build(trace_id="t-tools", state=state)
    assert len(report.committee.agent_summaries) == 1
    summary = report.committee.agent_summaries[0].tool_trace_summary
    assert "datahub_get_funding:ok(fr=0.0002)" in summary
    assert "get_forecast_summary:ok(empty)" in summary


def test_agent_summary_renders_tools_in_markdown():
    report = AnalysisReport(
        trace_id="t1",
        symbol="BTC/USDT",
        regime="trend",
        generated_at=datetime.now(timezone.utc),
        core_conclusion=CoreConclusion(
            bias="bullish",
            trend="up",
            confidence=0.7,
            one_liner="up",
        ),
        data_perspective=DataPerspective(
            price=100.0,
            data_quality=DataQualityReport(score=80),
        ),
        intelligence=IntelligenceSection(
            market_summary="m",
            bull_case="b",
            bear_case="s",
            debate_summary="d",
        ),
        watch_plan=WatchPlan(),
        committee=CommitteeSection(
            agent_summaries=[
                AgentSummary(
                    agent_id="trend_follower",
                    bias="long",
                    confidence=0.72,
                    thesis="bullish trend",
                    tool_trace_summary="get_forecast_summary:ok(trend=up)",
                ),
                AgentSummary(
                    agent_id="macro",
                    bias="neutral",
                    confidence=0.5,
                    thesis="flat",
                ),
            ],
            agreement=0.5,
        ),
        trade_hint=TradeHint(suggested_action="hold"),
    )
    md = ReportRenderer.render_markdown(report)
    assert "trend_follower" in md
    assert " · tools: get_forecast_summary:ok(trend=up)" in md
    # hardcoded / empty summary must not invent a tools suffix
    assert md.count(" · tools:") == 1
