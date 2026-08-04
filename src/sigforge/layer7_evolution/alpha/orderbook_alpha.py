# src/sigforge/layer7_evolution/alpha/orderbook_alpha.py
'''Orderbook Alpha adapter: connects orderbook factors to the governance pipeline.

Closes the loop: orderbook factors -> signal -> SignalStore -> AlphaScorecard -> evaluate_gate -> pruning.
'''
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from sigforge.layer2_factor.orderbook import compute_orderbook, ORDERBOOK_FACTOR_IDS
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard, build_scorecard
from sigforge.layer7_evolution.alpha.governance import evaluate_gate, GateVerdict
from sigforge.layer7_evolution.alpha.pruning import (
    GateSnapshot,
    PruningConfig,
    PruningVerdict,
    evaluate_pruning,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry, AlphaHypothesis

ORDERBOOK_HYPOTHESIS_ID = 'ob_alpha_v1'

# Factor weights for composite signal (sum to 1.0)
_FACTOR_WEIGHTS: dict[str, float] = {
    'ob_imbalance': 0.30,
    'ob_microprice_dev': 0.25,
    'ob_spread_bps': 0.15,
    'ob_depth_slope': 0.15,
    'ob_tob_concentration': 0.15,
}

# Signal thresholds
_CONFIDENCE_THRESHOLD = 0.15
_BIAS_THRESHOLD = 0.10


@dataclass(frozen=True)
class OrderbookSignal:
    '''Signal derived from orderbook factors.'''
    hypothesis_id: str
    bias: Literal['long', 'short', 'neutral']
    confidence: float
    composite_score: float
    factors: dict[str, float]
    symbol: str = ''


def generate_orderbook_signal(
    ob: dict | None,
    *,
    symbol: str = '',
    hypothesis_id: str = ORDERBOOK_HYPOTHESIS_ID,
) -> OrderbookSignal | None:
    '''Convert raw orderbook snapshot into a tradeable signal.

    Returns None if orderbook data is insufficient.
    '''
    factors = compute_orderbook(ob)
    if not factors:
        return None

    # Compute weighted composite score
    composite = 0.0
    for fid in ORDERBOOK_FACTOR_IDS:
        val = factors.get(fid)
        if val is not None:
            composite += _FACTOR_WEIGHTS.get(fid, 0.0) * val

    # Determine bias from imbalance + microprice deviation
    imbalance = factors.get('ob_imbalance', 0.0)
    microprice_dev = factors.get('ob_microprice_dev', 0.0)

    # Normalize microprice_dev to [-1, 1] range (it's in bps, clamp at 50bps)
    microprice_norm = max(-1.0, min(1.0, microprice_dev / 50.0))

    # Combined directional signal
    directional = 0.6 * imbalance + 0.4 * microprice_norm

    if directional > _BIAS_THRESHOLD:
        bias = 'long'
    elif directional < -_BIAS_THRESHOLD:
        bias = 'short'
    else:
        bias = 'neutral'

    # Confidence from absolute directional strength and spread quality
    spread = factors.get('ob_spread_bps', 0.0)  # Already negated in compute_orderbook
    # Spread quality: tighter spread gives higher quality, but never zero out completely
    spread_quality = max(0.1, min(1.0, 1.0 + spread / 100.0))
    confidence = min(1.0, abs(directional) * spread_quality * 2.0)

    return OrderbookSignal(
        hypothesis_id=hypothesis_id,
        bias=bias,
        confidence=confidence,
        composite_score=composite,
        factors=factors,
        symbol=symbol,
    )


@dataclass
class OrderbookAlphaEvaluator:
    '''Evaluate orderbook alpha through the full governance pipeline.

    Flow: SignalStore signals -> IC series -> AlphaScorecard -> evaluate_gate -> pruning.
    '''
    hypothesis_id: str = ORDERBOOK_HYPOTHESIS_ID
    pruning_config: PruningConfig = field(default_factory=PruningConfig)
    registry: HypothesisRegistry = field(default_factory=HypothesisRegistry)

    def __post_init__(self):
        '''Register the orderbook hypothesis if not already present.'''
        from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
        if self.registry.get(self.hypothesis_id) is None:
            self.registry.register(
                AlphaHypothesis(
                    hypothesis_id=self.hypothesis_id,
                    name="Orderbook Imbalance Momentum",
                    source="ob_imbalance",
                    expected_direction="long",
                    effective_regime="all",
                    falsifiable_ic_range=(-0.01, 0.01),
                    invalidation_condition="IC below 0.01 for 200+ samples or kill ratio > 0.6 in pruning window",
                    description="Orderbook bid/ask imbalance predicts short-term price direction.",
                    status="backlog",
                )
            )

    def evaluate(
        self,
        *,
        ics: list[float],
        window_returns: list[float],
        is_oos: Literal['IS', 'OOS'] = 'OOS',
        periods_per_year: int = 1,
        decay: float | None = None,
        min_sample_n: int = 200,
    ) -> tuple[AlphaScorecard, GateVerdict]:
        '''Build scorecard from IC series and evaluate through governance gate.'''
        card = build_scorecard(
            hypothesis_id=self.hypothesis_id,
            ics=ics,
            window_returns=window_returns,
            is_oos=is_oos,
            periods_per_year=periods_per_year,
            decay=decay,
        )
        verdict = evaluate_gate(card, min_sample_n=min_sample_n)
        # Wire verdict back to hypothesis registry for status tracking
        status_map = {"passed": "passed", "killed": "killed", "backlog": "validating"}
        reason_map = {
            "passed": "GATE_PASSED",
            "killed": "IC_BELOW_RANGE",
            "backlog": "SAMPLE_INSUFFICIENT",
        }
        new_status = status_map.get(verdict.status, "validating")
        self.registry.update_status(
            self.hypothesis_id,
            new_status,
            reason_primary=reason_map.get(verdict.status, "SAMPLE_INSUFFICIENT"),
            evidence=f"gate verdict={verdict.status}; failed_checks={verdict.failed_checks}",
        )
        return card, verdict

    def evaluate_pruning(
        self,
        snapshots: list[GateSnapshot],
    ) -> PruningVerdict:
        '''Evaluate pruning for the orderbook hypothesis.'''
        verdicts = evaluate_pruning(
            {self.hypothesis_id: snapshots},
            self.pruning_config,
        )
        return verdicts[0] if verdicts else PruningVerdict(
            hypothesis_id=self.hypothesis_id,
            should_downgrade=False,
            kill_count=0,
            sample_in_window=0,
            reason='no snapshots',
        )

    def snapshot_from_verdict(
        self,
        verdict: GateVerdict,
        *,
        created_at: str,
    ) -> GateSnapshot:
        '''Convert a GateVerdict into a prunable GateSnapshot.'''
        return GateSnapshot(
            hypothesis_id=self.hypothesis_id,
            status=verdict.status,
            created_at=created_at,
        )


def record_orderbook_signal(
    store,
    signal: OrderbookSignal,
    *,
    trace_id: str,
    price_at_signal: float,
    horizon_bars: int = 6,
) -> int:
    '''Record an orderbook signal into SignalStore for outcome tracking.'''
    regime = 'ranging'  # Default; callers can override via store.record directly
    agent_votes = {
        signal.hypothesis_id: {
            'bias': signal.bias,
            'confidence': signal.confidence,
            'composite_score': signal.composite_score,
            'factors': signal.factors,
        }
    }
    return store.record(
        trace_id=trace_id,
        symbol=signal.symbol,
        regime=regime,
        bias=signal.bias,
        confidence=signal.confidence,
        price_at_signal=price_at_signal,
        agent_votes=agent_votes,
        horizon_bars=horizon_bars,
    )


