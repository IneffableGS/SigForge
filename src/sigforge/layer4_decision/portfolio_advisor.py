# src/sigforge/layer4_decision/portfolio_advisor.py
"""Multi-asset portfolio optimization advisory layer (ADR-0304).

Produces soft advisory weight suggestions using correlation matrices.
NEVER modifies PortfolioEngine hard sizing. Output is advisory-only metadata
for decision state and Prediction.extensions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sigforge.layer2_graph.panel_graph import correlation_matrix


@dataclass(frozen=True)
class PortfolioAdvice:
    """Soft advisory output for multi-asset allocation.

    This is advisory-only. The hard sizing truth remains in PortfolioEngine (execution layer).
    """
    symbol_weights: dict[str, float]
    correlation_warning: str | None = None
    diversification_ratio: float | None = None
    rationale: str = ""

    def to_metadata(self) -> dict[str, Any]:
        """Convert to metadata dict for DecisionState / Prediction.extensions."""
        return {
            "portfolio_advice": {
                "symbol_weights": self.symbol_weights,
                "correlation_warning": self.correlation_warning,
                "diversification_ratio": self.diversification_ratio,
                "rationale": self.rationale,
                "advisory_only": True,
            }
        }


# Correlation threshold above which two symbols are considered over-concentrated
_CORRELATION_THRESHOLD = 0.7
# Minimum weight floor to avoid zero allocation
_MIN_WEIGHT = 0.05
# Default target weight when no correlation data
_DEFAULT_EQUAL_WEIGHT = 0.5


class PortfolioAdvisor:
    """Soft multi-asset portfolio advisor using correlation-based risk parity.

    Per ADR-0304:
    - Only produces soft suggestions (decision layer advisory)
    - Uses existing correlation_matrix from layer2_graph
    - Writes to decision metadata / Prediction.extensions
    - NEVER modifies PortfolioEngine hard sizing
    """

    def __init__(
        self,
        *,
        correlation_threshold: float = _CORRELATION_THRESHOLD,
        min_weight: float = _MIN_WEIGHT,
    ) -> None:
        self._threshold = correlation_threshold
        self._min_weight = min_weight

    def advise(
        self,
        symbol_closes: dict[str, list[float]],
        *,
        lookback: int = 24,
        current_weights: dict[str, float] | None = None,
    ) -> PortfolioAdvice:
        """Produce advisory weight suggestions for a basket of symbols.

        Args:
            symbol_closes: Mapping of symbol -> list of close prices.
            lookback: Correlation lookback window.
            current_weights: Current allocation weights (if any).

        Returns:
            PortfolioAdvice with suggested weights and correlation warnings.
        """
        symbols = list(symbol_closes.keys())
        if len(symbols) <= 1:
            weight = 1.0 if len(symbols) == 1 else 0.0
            return PortfolioAdvice(
                symbol_weights={s: weight for s in symbols},
                rationale="Single symbol or empty basket; no diversification needed",
            )

        corr = correlation_matrix(symbol_closes, lookback=lookback)

        # Detect high-correlation pairs
        high_corr_pairs: list[tuple[str, str, float]] = []
        for i, sym_a in enumerate(symbols):
            for sym_b in symbols[i + 1:]:
                c = corr.get(sym_a, {}).get(sym_b)
                if c is not None and abs(c) > self._threshold:
                    high_corr_pairs.append((sym_a, sym_b, c))

        # Inverse-variance-like weighting using correlation as proxy
        # Lower correlation to other symbols => higher suggested weight
        avg_corr: dict[str, float] = {}
        for sym in symbols:
            vals = [abs(corr.get(sym, {}).get(other, 0.0)) for other in symbols if other != sym]
            avg_corr[sym] = sum(vals) / len(vals) if vals else 0.0

        # Weight = (1 - avg_corr) normalized
        raw_weights = {sym: max(self._min_weight, 1.0 - ac) for sym, ac in avg_corr.items()}
        total = sum(raw_weights.values())
        if total > 0:
            normalized = {sym: round(w / total, 4) for sym, w in raw_weights.items()}
        else:
            normalized = {sym: round(1.0 / len(symbols), 4) for sym in symbols}

        # Compute diversification ratio
        diversification_ratio = None
        if current_weights:
            div_ratio = self._compute_diversification_ratio(current_weights, corr)
            diversification_ratio = round(div_ratio, 4) if div_ratio is not None else None

        warning = None
        if high_corr_pairs:
            pair_strs = [f"{a}/{b}={c:.2f}" for a, b, c in high_corr_pairs[:3]]
            warning = f"High correlation detected: {', '.join(pair_strs)}"

        return PortfolioAdvice(
            symbol_weights=normalized,
            correlation_warning=warning,
            diversification_ratio=diversification_ratio,
            rationale="Correlation-based inverse-risk weighting (advisory only)",
        )

    def _compute_diversification_ratio(
        self,
        weights: dict[str, float],
        corr: dict[str, dict[str, float]],
    ) -> float | None:
        """Compute diversification ratio = weighted avg volatility / portfolio volatility.

        Simplified: uses correlation as volatility proxy (higher corr = less diversification).
        """
        symbols = list(weights.keys())
        if len(symbols) < 2:
            return None

        total_weight = sum(weights.values())
        if total_weight <= 0:
            return None

        # Portfolio "risk" via correlation-weighted sum
        portfolio_risk = 0.0
        for i, sym_a in enumerate(symbols):
            w_a = weights[sym_a] / total_weight
            for sym_b in symbols:
                w_b = weights[sym_b] / total_weight
                c = corr.get(sym_a, {}).get(sym_b, 0.0 if sym_a != sym_b else 1.0)
                portfolio_risk += w_a * w_b * c

        # Weighted average "risk" (diagonal only)
        avg_risk = sum(
            (weights[s] / total_weight) ** 2 for s in symbols
        )

        if portfolio_risk > 0:
            return avg_risk / portfolio_risk
        return None
