from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.agents.debate import DebateAgent
from sigforge.layer4_decision.schema import AnalystReport
from decimal import Decimal


def _report(bias: str, conf: float = 0.8) -> AnalystReport:
    return AnalystReport(
        agent_id="tech",
        bias=bias,  # type: ignore[arg-type]
        confidence=conf,
        thesis=f"{bias} thesis",
        evidence=[],
    )


def test_debate_includes_forecast_bias():
    agent = DebateAgent()
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.02,
        confidence=0.8,
        volatility=0.01,
        risk_score=0.3,
        trend="up",
        horizon=6,
        model_id="heuristic",
    )
    without = agent.conclude([_report("short", 0.7), _report("short", 0.6)])
    with_fc = agent.conclude(
        [_report("short", 0.7), _report("short", 0.6)],
        forecast=forecast,
    )
    assert with_fc.summary != without.summary
    assert "L2预测" in with_fc.summary
