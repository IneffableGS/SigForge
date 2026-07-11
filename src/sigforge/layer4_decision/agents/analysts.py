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
        if forecast and forecast.direction_prob is not None:
            if forecast.direction_prob >= 0.6:
                score += 0.1
                evidence.append(f"Forecast P(up)={forecast.direction_prob:.0%}")
            elif forecast.direction_prob <= 0.4:
                score -= 0.1
                evidence.append(f"Forecast P(up)={forecast.direction_prob:.0%}")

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
        # Explicit news weight already mixed in ResearchEngine; reinforce evidence/confidence
        if research.news_signal is not None:
            score = max(
                -1.0,
                min(1.0, score * 0.85 + float(research.news_signal) * 0.15),
            )
        if score > 0.2:
            bias, confidence = "long", min(0.5 + score, 0.9)
        elif score < -0.2:
            bias, confidence = "short", min(0.5 + abs(score), 0.9)
        else:
            bias, confidence = "neutral", research.confidence * 0.8
        if research.news_headline_count > 0:
            confidence = min(0.92, confidence + 0.03 * min(research.news_headline_count, 4))
        evidence = [e.title for e in research.key_events[:3]]
        if research.news_signal is not None:
            evidence.insert(0, f"news_signal={research.news_signal:+.2f} (n={research.news_headline_count})")
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=confidence,
            thesis=research.market_summary,
            evidence=evidence,
            metadata={
                "sentiment_score": score,
                "news_signal": research.news_signal,
                "news_headline_count": research.news_headline_count,
            },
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
        macro = snapshot.macro or {}
        mcap_chg = macro.get("market_cap_change_24h_pct")
        if mcap_chg is not None:
            if mcap_chg > 2:
                score += 0.15
                evidence.append(f"全市场市值 24h +{mcap_chg:.1f}%")
            elif mcap_chg < -2:
                score -= 0.15
                evidence.append(f"全市场市值 24h {mcap_chg:.1f}%")
        dxy = macro.get("dxy_index") or macro.get("usd_strength_proxy")
        if dxy is not None and dxy > 105:
            score -= 0.1
            evidence.append(f"美元偏强 proxy={dxy:.2f}")
        t10y = macro.get("treasury_10y_yield_pct")
        if t10y is not None and t10y > 4.5:
            score -= 0.05
            evidence.append(f"10Y 美债收益率 {t10y:.2f}%")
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


class DerivativesAgent:
    agent_id = "derivatives"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        data = snapshot.derivatives or {}
        if not data or data.get("status") == "fetch_failed":
            return AnalystReport(
                agent_id=self.agent_id,
                bias="neutral",
                confidence=0.3,
                thesis=f"{snapshot.symbol} 衍生品结构数据不足",
                evidence=["derivatives block missing"],
            )
        score = 0.0
        evidence: list[str] = []
        ls = data.get("long_short_ratio")
        if ls is not None:
            if ls > 1.2:
                score -= 0.2
                evidence.append(f"散户多空比偏高 ({ls:.2f})")
            elif ls < 0.85:
                score += 0.2
                evidence.append(f"散户多空比偏低 ({ls:.2f})")
        liq_long = data.get("liquidation_long_usd") or 0
        liq_short = data.get("liquidation_short_usd") or 0
        if liq_long or liq_short:
            if liq_short > liq_long * 1.5:
                score += 0.15
                evidence.append("24h 空头清算显著高于多头")
            elif liq_long > liq_short * 1.5:
                score -= 0.15
                evidence.append("24h 多头清算显著高于空头")
        heatmap = data.get("liquidation_heatmap_bias")
        if heatmap == "short_squeeze_risk":
            score += 0.1
            evidence.append("清算热力图偏空头挤压风险")
        elif heatmap == "long_cascade_risk":
            score -= 0.1
            evidence.append("清算热力图偏多头踩踏风险")
        etf_flow = data.get("etf_flow_24h_usd")
        if etf_flow is not None:
            if etf_flow > 0:
                score += 0.1
                evidence.append(f"BTC ETF 净流入 ${etf_flow:,.0f}")
            elif etf_flow < 0:
                score -= 0.1
                evidence.append(f"BTC ETF 净流出 ${etf_flow:,.0f}")
        bias, confidence = _score_to_bias(score)
        if data.get("status") == "partial":
            confidence *= 0.85
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=max(confidence, 0.35),
            thesis=f"{snapshot.symbol} 衍生品结构{'偏多' if bias == 'long' else '偏空' if bias == 'short' else '中性'}",
            evidence=evidence or ["衍生品信号中性"],
            metadata={"derivatives": data},
        )


class DefiAgent:
    agent_id = "defi"

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        data = snapshot.defi or {}
        if not data or data.get("status") == "fetch_failed":
            return AnalystReport(
                agent_id=self.agent_id,
                bias="neutral",
                confidence=0.3,
                thesis="DeFi 流动性数据未接入",
                evidence=["defi block missing"],
            )
        score = 0.0
        evidence: list[str] = []
        stable_chg = data.get("stablecoin_change_7d_pct")
        if stable_chg is not None:
            if stable_chg > 1:
                score += 0.15
                evidence.append(f"稳定币供应 7d +{stable_chg:.1f}%")
            elif stable_chg < -1:
                score -= 0.1
                evidence.append(f"稳定币供应 7d {stable_chg:.1f}%")
        chains = data.get("chains") or {}
        primary = data.get("primary_chain")
        if primary and primary in chains:
            row = chains[primary]
            chg = row.get("tvl_change_7d_pct") if isinstance(row, dict) else None
            if chg is not None:
                evidence.insert(0, f"主链 {primary} TVL 7d {chg:+.1f}%")
        for chain_id, row in chains.items():
            chg = row.get("tvl_change_7d_pct") if isinstance(row, dict) else None
            if chg is not None and chg > 3:
                score += 0.05
                evidence.append(f"{chain_id} TVL 7d +{chg:.1f}%")
        bias, confidence = _score_to_bias(score)
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=max(confidence, 0.35),
            thesis="DeFi 流动性环境评估",
            evidence=evidence or ["多链 TVL 平稳"],
            metadata={"defi": data},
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
        oc = snapshot.onchain or {}
        if oc.get("status") == "placeholder":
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

        score = 0.0
        evidence: list[str] = []
        netflow = oc.get("exchange_netflow_proxy")
        whale = oc.get("whale_activity", "neutral")
        if netflow is not None:
            if netflow > 0:
                score += 0.2
                evidence.append(f"交易所净流入代理 +{netflow:,.0f}")
            elif netflow < 0:
                score -= 0.2
                evidence.append(f"交易所净流出代理 {netflow:,.0f}")
        if whale == "accumulating":
            score += 0.1
            evidence.append("鲸鱼活动: 积累")
        elif whale == "distributing":
            score -= 0.1
            evidence.append("鲸鱼活动: 派发")
        bias, confidence = _score_to_bias(score)
        if oc.get("status") == "partial":
            confidence *= 0.8
        dom = oc.get("btc_dominance_pct")
        if dom is not None:
            evidence.append(f"BTC dominance {dom:.1f}%")
        active = oc.get("active_addresses_24h")
        if active is not None:
            evidence.append(f"活跃地址(24h) {active:,.0f}")
        hl = oc.get("hyperliquid_whale_alerts")
        if hl:
            evidence.append(f"Hyperliquid 鲸鱼警报 {hl} 条")
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=max(confidence, 0.35),
            thesis=f"{snapshot.symbol} 链上资金流{'偏多' if bias == 'long' else '偏空' if bias == 'short' else '中性'}",
            evidence=evidence or ["链上信号有限"],
            metadata={"onchain": oc},
        )
