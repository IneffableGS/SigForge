from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, DebateRound, RiskAssessment


def _bars(n: int = 30):
    return [
        OHLCVBar(timestamp=i * 3_600_000, open=100, high=101, low=99, close=100, volume=10.0)
        for i in range(n)
    ]


def _debate(bias: str = "long"):
    return DebateConclusion(
        bias=bias,
        confidence=0.8,
        summary="test",
        rounds=[
            DebateRound(
                round_num=1,
                bull_thesis="up",
                bear_thesis="down",
                bull_confidence=0.8,
                bear_confidence=0.2,
            )
        ],
    )


def test_pm_closes_short_on_bullish_score():
    pm = PortfolioManagerAgent(
        weights={"ranging": {"technical": 0.5, "flow": 0.2, "macro": 0.15, "sentiment": 0.15}}
    )
    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.55, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.5, thesis="sent"),
    ]
    decision = pm.decide(
        "BTC/USDT",
        MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars()),
        reports,
        _debate("neutral"),
        RiskAssessment(approved=True, risk_score=0.2, notes=[]),
        "ranging",
        has_position=True,
        position_side="short",
    )
    assert decision is not None
    assert decision.action == "close"


def test_pm_closes_long_on_bearish_score():
    pm = PortfolioManagerAgent(
        weights={"ranging": {"technical": 0.5, "flow": 0.2, "macro": 0.15, "sentiment": 0.15}}
    )
    reports = [
        AnalystReport(agent_id="technical", bias="short", confidence=0.55, thesis="down"),
        AnalystReport(agent_id="flow", bias="short", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="short", confidence=0.5, thesis="sent"),
    ]
    decision = pm.decide(
        "BTC/USDT",
        MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars()),
        reports,
        _debate("neutral"),
        RiskAssessment(approved=True, risk_score=0.2, notes=[]),
        "ranging",
        has_position=True,
        position_side="long",
    )
    assert decision is not None
    assert decision.action == "close"
