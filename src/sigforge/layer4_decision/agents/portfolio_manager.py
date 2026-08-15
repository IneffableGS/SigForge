from __future__ import annotations

from pathlib import Path

from sigforge.core.config.center import ConfigCenter
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    RiskAssessment,
    TradeDecision,
    ReasoningStep,
)
from sigforge.layer1_data.models import MarketSnapshot

BIAS_SCORE = {"long": 1.0, "short": -1.0, "neutral": 0.0}


def load_regime_weights(config_dir: str | Path = "config") -> dict[str, dict[str, float]]:
    center = ConfigCenter(config_dir)
    return center.load("sigforge_regime_weights")


class PortfolioManagerAgent:
    """Soft advisor for suggested position size / action (L4 decision).

    Not the hard sizing truth — final authorized size comes from
    ``PortfolioEngine`` in the Policy segment (M3), not this agent.
    """

    agent_id = "portfolio_manager"

    def __init__(
        self,
        *,
        max_position_pct: float = 0.05,
        default_sl_pct: float = 0.02,
        default_tp_pct: float = 0.06,
        weights: dict[str, dict[str, float]] | None = None,
        config_dir: str | Path = "config",
        offline_sizing_enabled: bool = False,
        offline_sizing_path: str = "data/rl_models/offline_sizing.json",
    ) -> None:
        self._max_position_pct = max_position_pct
        self._default_sl_pct = default_sl_pct
        self._default_tp_pct = default_tp_pct
        self._config_dir = Path(config_dir)
        self._weights = weights or load_regime_weights(self._config_dir)
        self._offline_sizing_enabled = offline_sizing_enabled
        self._offline_sizing_path = offline_sizing_path

    def refresh_weights(self) -> None:
        self._weights = load_regime_weights(self._config_dir)

    def _resolve_regime_weights(
        self,
        regime: str,
        regime_probability: dict[str, float] | None = None,
    ) -> dict[str, float]:
        """Resolve agent weights for a regime, optionally probability-weighted.

        When regime_probability is provided, blend weights across all regimes
        proportional to their probabilities. This produces a smooth weight
        distribution that reflects regime uncertainty rather than a hard
        single-regime lookup.
        """
        if not regime_probability:
            return self._weights.get(regime, self._weights.get("ranging", {}))

        blended: dict[str, float] = {}
        for reg, prob in regime_probability.items():
            if prob <= 0:
                continue
            reg_weights = self._weights.get(reg, self._weights.get("ranging", {}))
            for agent_id, w in reg_weights.items():
                blended[agent_id] = blended.get(agent_id, 0.0) + w * prob
        return blended or self._weights.get(regime, self._weights.get("ranging", {}))

    def _offline_size_multiplier(self) -> float:
        if not self._offline_sizing_enabled:
            return 1.0
        from sigforge.layer7_evolution.rl.offline_sizing import load_offline_sizing_multiplier

        return load_offline_sizing_multiplier(self._offline_sizing_path)

    def _dynamic_stops(self, snapshot: MarketSnapshot) -> tuple[float, float]:
        try:
            from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts

            ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
            atr = ind.get("atr")
            price = ind.get("price")
            if atr and price and price > 0:
                sl = float(min(max(atr / price, 0.008), 0.05))
                tp = float(min(sl * 3, 0.12))
                return sl, tp
        except Exception:  # noqa: BLE001
            pass
        return self._default_sl_pct, self._default_tp_pct

    def decide(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        reports: list[AnalystReport],
        debate: DebateConclusion,
        risk: RiskAssessment,
        regime: str,
        *,
        has_position: bool = False,
        regime_probability: dict[str, float] | None = None,
        position_side: str | None = None,
        reasoning_chain: list[ReasoningStep] | None = None,
        dual_brain: dict | None = None,
        memory_context: str = "",
        calibration_scale: float = 1.0,
        venue_min_size_pct: float | None = None,
        event_shock: dict | None = None,
    ) -> TradeDecision | None:
        chain = list(reasoning_chain or [])
        sl_pct, tp_pct = self._dynamic_stops(snapshot)
        if memory_context:
            chain.append(
                ReasoningStep(
                    agent_id=self.agent_id,
                    step="memory_context",
                    summary=memory_context[:200],
                    confidence=0.5,
                )
            )
        if not risk.approved:
            return TradeDecision(
                symbol=symbol,
                action="hold",
                confidence=debate.confidence,
                position_size=0.0,
                stop_loss_pct=sl_pct,
                take_profit_pct=tp_pct,
                rationale="RiskAgent 未批准交易",
                reasoning_chain=chain,
            )

        weights = self._resolve_regime_weights(regime, regime_probability)
        scale = max(0.5, min(1.2, float(calibration_scale)))
        weighted_score = 0.0
        for report in reports:
            weight = weights.get(report.agent_id, 0.1)
            weighted_score += BIAS_SCORE[report.bias] * weight * report.confidence * scale

        threshold = 0.12 / scale if scale > 1.0 else 0.12 * (2.0 - scale)
        reverse_threshold = threshold * 1.8
        if not has_position:
            if weighted_score > threshold:
                action = "open_long"
            elif weighted_score < -threshold:
                action = "open_short"
            else:
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=abs(weighted_score),
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=f"加权分数未达阈值 (score={weighted_score:.3f})",
                    reasoning_chain=chain,
                )
        elif position_side == "short":
            if weighted_score > reverse_threshold and debate.bias == "long":
                action = "reverse"
            elif weighted_score > threshold * 0.5:
                action = "close"
            elif weighted_score > threshold * 0.25:
                action = "reduce"
            elif weighted_score < -threshold:
                action = "add"
            else:
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=abs(weighted_score),
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=f"空头持仓：分数未达加/平仓阈值 (score={weighted_score:.3f})",
                    reasoning_chain=chain,
                )
        else:
            if weighted_score > threshold:
                action = "add"
            elif weighted_score < -reverse_threshold and debate.bias == "short":
                action = "reverse"
            elif weighted_score < -threshold * 0.5:
                action = "close"
            elif weighted_score < -threshold * 0.25:
                action = "reduce"
            else:
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=abs(weighted_score),
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=f"加权分数未达阈值 (score={weighted_score:.3f})",
                    reasoning_chain=chain,
                )

        if dual_brain and dual_brain.get("divergent") and action in ("open_long", "open_short", "add"):
            chain.append(
                ReasoningStep(
                    agent_id=self.agent_id,
                    step="dual_brain_gate",
                    summary=dual_brain.get("note", "双脑分歧"),
                    confidence=debate.confidence * 0.5,
                )
            )
            return TradeDecision(
                symbol=symbol,
                action="hold",
                confidence=debate.confidence * 0.5,
                position_size=0.0,
                stop_loss_pct=sl_pct,
                take_profit_pct=tp_pct,
                rationale=dual_brain.get("note", "双脑分歧：PM 禁止加仓"),
                reasoning_chain=chain,
            )

        if regime == "event_risk" and action in ("open_long", "open_short"):
            return TradeDecision(
                symbol=symbol,
                action="hold",
                confidence=debate.confidence,
                position_size=0.0,
                stop_loss_pct=sl_pct,
                take_profit_pct=tp_pct,
                rationale="event_risk 区间抑制新开仓",
                reasoning_chain=chain,
            )

        # EventShock gates (Node 3): direction-aware veto, then confidence /
        # size reduction. Applies to open actions only.
        event_tier = (event_shock or {}).get("tier", "none")
        if event_shock and action in ("open_long", "open_short"):
            if event_shock.get("block_all_opens"):
                reason = "event_shock_block_all"
                chain.append(
                    ReasoningStep(
                        agent_id=self.agent_id,
                        step="event_shock",
                        summary=reason,
                        confidence=debate.confidence,
                    )
                )
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=debate.confidence,
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=reason,
                    reasoning_chain=chain,
                )
            action_dir = "long" if action == "open_long" else "short"
            blocked = set(event_shock.get("blocked_directions") or [])
            if action_dir in blocked:
                reason = f"event_shock_directional_veto:{action_dir}"
                chain.append(
                    ReasoningStep(
                        agent_id=self.agent_id,
                        step="event_shock",
                        summary=reason,
                        confidence=debate.confidence,
                    )
                )
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=debate.confidence,
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=reason,
                    reasoning_chain=chain,
                )

        confidence = min(
            debate.confidence,
            max(abs(weighted_score) * 2.0, debate.confidence * 0.5),
            1.0,
        )
        if event_shock:
            cap = event_shock.get("confidence_cap")
            if cap is not None:
                confidence = min(confidence, float(cap))
        size = min(self._max_position_pct, 0.03 + confidence * 0.02) * self._offline_size_multiplier()
        if event_shock and event_tier not in (None, "none"):
            size = size * float(event_shock.get("size_mult") or 1.0)

        # Venue-minimum-aware floor (live-only injection; open actions only).
        # The floor is the smallest legal venue order (step-aware); it never
        # expands the PM cap -- when it would exceed the cap the PM fails
        # closed with HOLD instead of opening a larger position.
        if (
            venue_min_size_pct is not None
            and action in ("open_long", "open_short")
            and event_tier in (None, "none")
        ):
            floor = float(venue_min_size_pct)
            if floor > self._max_position_pct:
                reason = (
                    f"venue_min_exceeds_pm_cap: floor={floor:.4f} "
                    f"> cap={self._max_position_pct:.4f}"
                )
                chain.append(
                    ReasoningStep(
                        agent_id=self.agent_id,
                        step="venue_min_floor",
                        summary=reason,
                        confidence=confidence,
                    )
                )
                return TradeDecision(
                    symbol=symbol,
                    action="hold",
                    confidence=confidence,
                    position_size=0.0,
                    stop_loss_pct=sl_pct,
                    take_profit_pct=tp_pct,
                    rationale=reason,
                    reasoning_chain=chain,
                )
            if floor > size:
                size = floor
                chain.append(
                    ReasoningStep(
                        agent_id=self.agent_id,
                        step="venue_min_floor",
                        summary=f"venue_min_floor applied: size={size:.4f}",
                        confidence=confidence,
                    )
                )

        chain.append(
            ReasoningStep(
                agent_id=self.agent_id,
                step="portfolio_decision",
                summary=f"action={action}, score={weighted_score:.3f}, regime={regime}",
                confidence=confidence,
            )
        )

        return TradeDecision(
            symbol=symbol,
            action=action,
            confidence=confidence,
            position_size=size,
            stop_loss_pct=sl_pct,
            take_profit_pct=tp_pct,
            leverage=1,
            rationale=f"PM: {debate.summary}; weighted={weighted_score:.3f}",
            reasoning_chain=chain,
        )
