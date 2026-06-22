from __future__ import annotations

from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, DebateRound


class BullAgent:
    agent_id = "bull"

    def argue(self, reports: list[AnalystReport]) -> tuple[str, float]:
        long_reports = [r for r in reports if r.bias == "long"]
        if not long_reports:
            return "缺乏明确多头信号，但仍关注潜在反弹 catalyst", 0.35
        thesis = "；".join(r.thesis for r in long_reports[:3])
        confidence = sum(r.confidence for r in long_reports) / len(long_reports)
        return f"看多：{thesis}", min(confidence, 0.95)


class BearAgent:
    agent_id = "bear"

    def argue(self, reports: list[AnalystReport]) -> tuple[str, float]:
        short_reports = [r for r in reports if r.bias == "short"]
        if not short_reports:
            return "缺乏明确空头信号，但需警惕宏观与情绪逆转", 0.35
        thesis = "；".join(r.thesis for r in short_reports[:3])
        confidence = sum(r.confidence for r in short_reports) / len(short_reports)
        return f"看空：{thesis}", min(confidence, 0.95)


class DebateAgent:
    agent_id = "debate"

    def conclude(
        self,
        reports: list[AnalystReport],
        *,
        max_rounds: int = 2,
    ) -> DebateConclusion:
        bull = BullAgent()
        bear = BearAgent()
        rounds: list[DebateRound] = []
        bull_conf, bear_conf = 0.0, 0.0
        bull_thesis, bear_thesis = "", ""

        for round_num in range(1, max_rounds + 1):
            bull_thesis, bull_conf = bull.argue(reports)
            bear_thesis, bear_conf = bear.argue(reports)
            rounds.append(
                DebateRound(
                    round_num=round_num,
                    bull_thesis=bull_thesis,
                    bear_thesis=bear_thesis,
                    bull_confidence=bull_conf,
                    bear_confidence=bear_conf,
                )
            )

        long_w = sum(r.confidence for r in reports if r.bias == "long")
        short_w = sum(r.confidence for r in reports if r.bias == "short")
        net = long_w - short_w + (bull_conf - bear_conf) * 0.2

        if net > 0.15:
            bias, confidence = "long", min(0.5 + net / 2, 0.95)
        elif net < -0.15:
            bias, confidence = "short", min(0.5 + abs(net) / 2, 0.95)
        else:
            bias, confidence = "neutral", 0.45

        return DebateConclusion(
            bias=bias,
            confidence=confidence,
            summary=f"辩论收敛：{bias} (net={net:.2f})",
            rounds=rounds,
        )
