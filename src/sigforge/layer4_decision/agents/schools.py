from __future__ import annotations

from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot


class LivermoreAgent:
    agent_id = "school_livermore"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        indicators = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        price = indicators["price"]
        high_20 = indicators["high_20"]
        low_20 = indicators["low_20"]

        if price >= high_20 * 0.995:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="long",
                confidence=0.7,
                thesis="利弗莫尔：价格突破关键高点，趋势延续",
                evidence=[f"价格 {price:.2f} 突破 20 日高点区域 {high_20:.2f}"],
            )
        if price <= low_20 * 1.005:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="short",
                confidence=0.7,
                thesis="利弗莫尔：价格跌破关键低点，趋势转弱",
                evidence=[f"价格 {price:.2f} 接近 20 日低点 {low_20:.2f}"],
            )
        return AnalystReport(
            agent_id=self.agent_id,
            bias="neutral",
            confidence=0.4,
            thesis="利弗莫尔：未出现关键点突破",
            evidence=["价格在区间内震荡"],
        )


class TurtleAgent:
    agent_id = "school_turtle"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        indicators = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        price = indicators["price"]
        high_20 = indicators["high_20"]
        low_20 = indicators["low_20"]
        atr = indicators.get("atr")

        if atr and price > high_20:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="long",
                confidence=0.72,
                thesis="海龟：20 日突破做多信号",
                evidence=[
                    f"价格 {price:.2f} > 20 日高点 {high_20:.2f}",
                    f"ATR={atr:.2f} 用于止损参考",
                ],
                metadata={"atr_stop": price - 2 * atr},
            )
        if atr and price < low_20:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="short",
                confidence=0.72,
                thesis="海龟：20 日突破做空信号",
                evidence=[f"价格 {price:.2f} < 20 日低点 {low_20:.2f}"],
                metadata={"atr_stop": price + 2 * atr},
            )
        return AnalystReport(
            agent_id=self.agent_id,
            bias="neutral",
            confidence=0.4,
            thesis="海龟：无突破信号",
            evidence=["等待 20 日通道突破"],
        )


class MeanReversionAgent:
    agent_id = "school_mean_reversion"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        indicators = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        price = indicators["price"]
        bb_upper = indicators.get("bb_upper")
        bb_lower = indicators.get("bb_lower")
        rsi = indicators.get("rsi")

        if bb_lower and price <= bb_lower:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="long",
                confidence=0.68,
                thesis="均值回归：价格触及布林下轨",
                evidence=[f"价格 {price:.2f} <= BB Lower {bb_lower:.2f}"],
            )
        if bb_upper and price >= bb_upper:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="short",
                confidence=0.68,
                thesis="均值回归：价格触及布林上轨",
                evidence=[f"价格 {price:.2f} >= BB Upper {bb_upper:.2f}"],
            )
        if rsi is not None and rsi < 30:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="long",
                confidence=0.6,
                thesis="均值回归：RSI 超卖反弹",
                evidence=[f"RSI={rsi:.1f}"],
            )
        if rsi is not None and rsi > 70:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="short",
                confidence=0.6,
                thesis="均值回归：RSI 超买回调",
                evidence=[f"RSI={rsi:.1f}"],
            )
        return AnalystReport(
            agent_id=self.agent_id,
            bias="neutral",
            confidence=0.4,
            thesis="均值回归：无明显极端偏离",
            evidence=["价格处于布林带中部"],
        )


class SchoolMacroAgent:
    """Trading-school macro view (BTC dominance); distinct from funding-rate MacroAgent."""

    agent_id = "school_macro"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        macro = snapshot.macro or {}
        onchain = snapshot.onchain or {}
        btc_dominance = onchain.get("btc_dominance_pct") or macro.get("btc_dominance_pct")
        if btc_dominance is None:
            return AnalystReport(
                agent_id=self.agent_id,
                bias="neutral",
                confidence=0.35,
                thesis="宏观流派：BTC 主导地位数据未接入",
                evidence=["等待宏观数据源"],
                metadata={"stub": True},
            )

        dominance = float(btc_dominance)
        if snapshot.symbol.startswith("BTC"):
            bias = "long" if dominance > 55 else "neutral"
        else:
            bias = "long" if dominance < 50 else "neutral"

        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=0.5,
            thesis=f"宏观流派：BTC 主导地位 {dominance:.1f}%",
            evidence=[f"BTC dominance = {dominance:.1f}%"],
            metadata={"btc_dominance": dominance},
        )
