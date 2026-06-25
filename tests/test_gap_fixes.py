from pathlib import Path

import pytest

from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts, ml_artifacts_present
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, RiskAssessment
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars():
    out = []
    p = 100.0
    for i in range(30):
        p += 1.0
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=p - 0.5,
                high=p + 1,
                low=p - 1,
                close=p,
                volume=10.0,
            )
        )
    return out


def test_bootstrap_creates_ml_artifacts(tmp_path: Path):
    pytest.importorskip("sklearn")
    settings = SigForgeSettings()
    settings = settings.model_copy(
        update={
            "forecast": settings.forecast.model_copy(
                update={
                    "prediction": settings.forecast.prediction.model_copy(
                        update={
                            "artifact_dir": str(tmp_path / "models"),
                            "bootstrap_if_missing": True,
                            "min_train_samples": 20,
                        }
                    ),
                    "multi_horizon": settings.forecast.multi_horizon.model_copy(
                        update={"horizons": [6]}
                    ),
                }
            ),
            "symbols": ["BTC/USDT"],
        }
    )
    created = ensure_ml_artifacts(settings)
    assert created or ml_artifacts_present(tmp_path / "models")


def test_pm_reverse_on_strong_opposite_signal():
    pm = PortfolioManagerAgent(
        weights={"ranging": {"technical": 0.4, "flow": 0.3, "macro": 0.15, "sentiment": 0.15}}
    )
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars())
    reports = [
        AnalystReport(agent_id="technical", bias="short", confidence=0.95, thesis="t", evidence=[]),
        AnalystReport(agent_id="flow", bias="short", confidence=0.95, thesis="t", evidence=[]),
        AnalystReport(agent_id="macro", bias="short", confidence=0.95, thesis="t", evidence=[]),
        AnalystReport(agent_id="sentiment", bias="short", confidence=0.95, thesis="t", evidence=[]),
    ]
    debate = DebateConclusion(bias="short", confidence=0.8, summary="s", rounds=[])
    risk = RiskAssessment(approved=True, risk_score=0.2, max_risk_score=0.5, notes=[])
    decision = pm.decide(
        "BTC/USDT",
        snap,
        reports,
        debate,
        risk,
        "ranging",
        has_position=True,
        position_side="long",
    )
    assert decision is not None
    assert decision.action == "reverse"
