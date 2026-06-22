from __future__ import annotations

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot


def _score_to_bias(score: float) -> tuple[str, float]:
    if score >= 0.25:
        return "long", min(0.5 + score, 0.95)
    if score <= -0.25:
        return "short", min(0.5 + abs(score), 0.95)
    return "neutral", 0.4


class TechnicalAgent:
    agent_id = "technical"

    def analyze(
        self,
        snapshot: MarketSnapshot,
        forecast: Forecast | None = None,
    ) -> AnalystReport:
        ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
        indicators = compute_indicators(ohlcv)
        evidence: list[str] = []
        score = 0.0

        ma20, ma50 = indicators.get("ma20"), indicators.get("ma50")
        if ma20 is not None and ma50 is not None:
            if ma20 > ma50:
                score += 0.4
                evidence.append(f"MA20 ({ma20:.2f}) 高于 MA50 ({ma50:.2f})")
            elif ma20 < ma50:
                score -= 0.4
                evidence.append(f"MA20 ({ma20:.2f}) 低于 MA50 ({ma50:.2f})")

        rsi = indicators.get("rsi")
        if rsi is not None:
            if rsi < 35:
                score += 0.3
                evidence.append(f"RSI 超卖 ({rsi:.1f})")
            elif rsi > 65:
                score -= 0.3
                evidence.append(f"RSI 超买 ({rsi:.1f})")

        if forecast and forecast.trend == "up":
            score += 0.15
            evidence.append(f"Forecast trend up (return={forecast.forecast_return:.3f})")
        elif forecast and forecast.trend == "down":
            score -= 0.15
            evidence.append(f"Forecast trend down (return={forecast.forecast_return:.3f})")

        bias, confidence = _score_to_bias(score)
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=f"{snapshot.symbol} 技术面{'偏多' if bias == 'long' else '偏空' if bias == 'short' else '中性'}",
            evidence=evidence or ["数据不足"],
            metadata={"indicators": indicators},
        )


class FundamentalAgent:
    agent_id = "fundamental"

    def analyze(self, snapshot: MarketSnapshot, research: Research | None = None) -> AnalystReport:
        ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
        if len(ohlcv) < 30:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="neutral",
                confidence=0.3,
                thesis=f"{snapshot.symbol} 基本面数据不足",
                evidence=["OHLCV 样本不足"],
            )
        closes = [bar["close"] for bar in ohlcv[-30:]]
        momentum = (closes[-1] - closes[0]) / closes[0]
        if momentum > 0.05:
            bias, confidence = "long", min(0.55 + momentum, 0.85)
        elif momentum < -0.05:
            bias, confidence = "short", min(0.55 + abs(momentum), 0.85)
        else:
            bias, confidence = "neutral", 0.45
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=f"{snapshot.symbol} 30 日动量 {momentum:.2%}",
            evidence=[f"momentum_30d={momentum:.2%}"],
            metadata={"momentum_30d": momentum},
        )


class SentimentAgent:
    agent_id = "sentiment"

    def analyze(self, research: Research) -> AnalystReport:
        score = research.sentiment_score
        if score > 0.2:
            bias, confidence = "long", min(0.5 + score, 0.9)
        elif score < -0.2:
            bias, confidence = "short", min(0.5 + abs(score), 0.9)
        else:
            bias, confidence = "neutral", research.confidence * 0.8
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=research.market_summary,
            evidence=[e.title for e in research.key_events[:3]],
            metadata={"sentiment_score": score},
        )


class MacroAgent:
    agent_id = "macro"

    def analyze(self, snapshot: MarketSnapshot, research: Research | None = None) -> AnalystReport:
        funding = snapshot.funding_rate or 0.0
        score = 0.0
        evidence = []
        if funding > 0.0005:
            score -= 0.3
            evidence.append(f"Funding rate elevated ({funding:.4f})")
        elif funding < -0.0001:
            score += 0.2
            evidence.append(f"Funding rate negative ({funding:.4f})")
        if research and "宏观" in research.market_summary:
            score += research.sentiment_score * 0.2
        bias, confidence = _score_to_bias(score)
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=max(confidence, 0.35),
            thesis=f"{snapshot.symbol} 宏观/资金费率环境",
            evidence=evidence or ["宏观信号中性"],
        )


class PsychologyAgent:
    agent_id = "psychology"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
        indicators = compute_indicators(ohlcv)
        volatility = indicators.get("volatility") or 0.0
        rsi = indicators.get("rsi") or 50.0
        evidence: list[str] = []

        if volatility > 0.03:
            state = "high_volatility"
            bias, confidence = "neutral", 0.6
            thesis = "波动率偏高，避免追涨杀跌"
            evidence.append(f"14 期平均波动率 {volatility:.2%}")
        elif rsi > 70 and volatility > 0.02:
            state = "fomo"
            bias, confidence = "short", 0.6
            thesis = "RSI 偏高且波动放大，存在 FOMO 风险"
            evidence.append(f"RSI={rsi:.1f}, 波动率={volatility:.2%}")
        elif rsi < 30:
            state = "panic"
            bias, confidence = "long", 0.55
            thesis = "超卖区域，恐慌情绪可能接近尾声"
            evidence.append(f"RSI 超卖 ({rsi:.1f})")
        else:
            state = "normal"
            bias, confidence = "neutral", 0.45
            thesis = "市场心理层面未见极端行为"
            evidence.append("波动率与 RSI 处于正常区间")

        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=thesis,
            evidence=evidence,
            metadata={"psychology_state": state, "volatility": volatility},
        )


class OnChainAgent:
    agent_id = "onchain"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        if snapshot.onchain and snapshot.onchain.get("status") != "placeholder":
            return AnalystReport(
                agent_id=self.agent_id,
                bias="neutral",
                confidence=0.5,
                thesis="链上数据已接入",
                evidence=[str(snapshot.onchain)],
            )
        oi = snapshot.open_interest
        evidence = ["链上 v1 占位"]
        score = 0.0
        if oi and oi > 2_000_000:
            score += 0.1
            evidence.append(f"Open interest high ({oi:.0f})")
        bias, confidence = _score_to_bias(score)
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=f"{snapshot.symbol} 链上/OI 占位分析",
            evidence=evidence,
            metadata={"placeholder": True},
        )
