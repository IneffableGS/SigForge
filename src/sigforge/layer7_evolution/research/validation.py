"""Real-data, purged OOS validation harness for Strategy Hypotheses (PHASE 10B).

Loads SOL/USDT 1h klines + funding from the deterministic production dataset,
applies the canonical cost model, and evaluates each pre-registered hypothesis
over non-overlapping causal walk-forward windows with anti-overfitting splits.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Callable, Sequence

import pandas as pd

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.canonical_cost import (
    expected_round_trip_cost,
    funding_cost_bps,
)
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer7_evolution.research.evaluator import (
    EvaluationResult,
    SignalFn,
    evaluate_signal_array,
    evaluate_window,
)
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    regime_columns,
    signal_columns,
)
from sigforge.layer7_evolution.research.strategy_hypothesis import StrategyHypothesis


SOL_KLINE_PATH = Path("data/production_alpha/sol_usdt/raw/klines_1h.csv")
SOL_FUNDING_PATH = Path("data/production_alpha/sol_usdt/raw/funding.csv")


def load_sol_bars(path: str | Path = SOL_KLINE_PATH) -> list[OHLCVBar]:
    df = pd.read_csv(path)
    df = df.sort_values("open_time_ms").drop_duplicates(subset=["open_time_ms"])
    bars: list[OHLCVBar] = []
    for row in df.itertuples(index=False):
        bars.append(
            OHLCVBar(
                timestamp=int(row.open_time_ms),
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                volume=float(row.volume),
                quote_volume=float(row.quote_volume),
                trade_count=int(row.trade_count),
            )
        )
    return bars


def load_funding_aligned(
    bars: Sequence[OHLCVBar],
    path: str | Path = SOL_FUNDING_PATH,
) -> list[float | None]:
    """Forward-fill 8h funding to 1h bar timestamps (backward merge-as-of)."""
    if not bars:
        return []
    f = pd.read_csv(path)
    f = f[["timestamp_utc", "funding_rate"]].copy()
    f["t"] = pd.to_datetime(f["timestamp_utc"], utc=True, format="ISO8601").astype("datetime64[ms, UTC]")
    f = f.sort_values("t")
    bar_times = pd.to_datetime([b.timestamp for b in bars], unit="ms", utc=True).astype("datetime64[ms, UTC]")
    left = pd.DataFrame({"t": bar_times}).sort_values("t").reset_index(drop=True)
    merged = pd.merge_asof(
        left,
        f[["t", "funding_rate"]],
        on="t",
        direction="backward",
    )
    return [float(v) if pd.notna(v) else None for v in merged["funding_rate"].tolist()]


def default_trading_cost_bps(
    horizon: int,
    *,
    one_leg_fee_bps: Decimal = Decimal("5"),
    one_leg_spread_bps: Decimal = Decimal("2"),
    one_leg_slippage_bps: Decimal = Decimal("2"),
    one_leg_impact_bps: Decimal = Decimal("0"),
    precision_bps: Decimal = Decimal("0.1"),
    funding_rate: Decimal = Decimal("0.0001"),
    funding_interval_hours: int = 8,
) -> float:
    """Conservative round-trip cost. Funding is charged on the long side.

    Impact is 0 because target notional is small (<= a few hundred USDT); it is an
    explicit assumption, not an UNKNOWN. Funding is charged to both sides using the
    long-side payment (conservative: short-side funding benefit is not credited).
    """
    holding_frac = Decimal(horizon) / Decimal(funding_interval_hours)
    funding = funding_cost_bps(funding_rate, holding_frac, "long")
    cost = expected_round_trip_cost(
        one_leg_fee_bps=one_leg_fee_bps,
        one_leg_spread_bps=one_leg_spread_bps,
        one_leg_slippage_bps=one_leg_slippage_bps,
        one_leg_impact_bps=one_leg_impact_bps,
        funding_bps=funding,
        precision_bps=precision_bps,
    )
    total = cost.total_bps
    if total is None:
        raise ValueError("incomplete canonical cost")
    return float(total)


def base_round_trip_cost_bps(
    *,
    one_leg_fee_bps: Decimal = Decimal("5"),
    one_leg_spread_bps: Decimal = Decimal("2"),
    one_leg_slippage_bps: Decimal = Decimal("2"),
    one_leg_impact_bps: Decimal = Decimal("0"),
    precision_bps: Decimal = Decimal("0.1"),
) -> float:
    """Round-trip cost WITHOUT funding. Funding is applied per-bar when actual
    funding data is available; when it is not, the caller must fail closed."""
    cost = expected_round_trip_cost(
        one_leg_fee_bps=one_leg_fee_bps,
        one_leg_spread_bps=one_leg_spread_bps,
        one_leg_slippage_bps=one_leg_slippage_bps,
        one_leg_impact_bps=one_leg_impact_bps,
        funding_bps=Decimal("0"),
        precision_bps=precision_bps,
    )
    total = cost.total_bps
    if total is None:
        raise ValueError("incomplete canonical cost")
    return float(total)


def funding_bps_per_bar(
    funding: Sequence[float | None],
    horizon: int,
    *,
    bar_hours: int = 1,
    funding_interval_hours: int = 8,
) -> list[float | None]:
    """Per-bar long-side funding cost (bps) for a holding of ``horizon`` bars.

    A ``None`` funding rate becomes ``None`` (UNKNOWN -> fail-closed at trade
    time); short-side funding is the negative of the long-side value.
    """
    holding_frac = Decimal(horizon * bar_hours) / Decimal(funding_interval_hours)
    out: list[float | None] = []
    for rate in funding:
        if rate is None:
            out.append(None)
        else:
            out.append(float(funding_cost_bps(Decimal(str(rate)), holding_frac, "long")))
    return out


@dataclass(frozen=True)
class HypothesisEvidence:
    hypothesis_id: str
    symbol: str
    horizon: int
    cost_bps: float
    is_result: EvaluationResult
    oos_result: EvaluationResult
    degraded_oos_result: EvaluationResult
    cost_stressed_oos: EvaluationResult
    net_ci_low_bps: float | None
    sample_count: int
    certified: bool
    certification_reasons: tuple[str, ...]

    def summary(self) -> dict[str, object]:
        oos = self.oos_result
        return {
            "hypothesis_id": self.hypothesis_id,
            "horizon": self.horizon,
            "cost_bps": self.cost_bps,
            "oos_samples": oos.sample_count,
            "oos_gross_bps": oos.gross_edge_bps,
            "oos_net_bps": oos.net_edge_bps,
            "oos_ci_low_bps": oos.ci_low_bps,
            "oos_ci_high_bps": oos.ci_high_bps,
            "oos_win_rate": oos.win_rate,
            "oos_profit_factor": oos.profit_factor,
            "oos_max_dd_bps": oos.max_drawdown_bps,
            "oos_long_net_bps": oos.long_net_bps,
            "oos_short_net_bps": oos.short_net_bps,
            "oos_regime_breakdown": oos.regime_breakdown,
            "certified": self.certified,
        }


def run_hypothesis_validation(
    *,
    hypothesis: StrategyHypothesis,
    signal_fn: SignalFn,
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    cost_bps: float,
    oos_frac: float = 0.6,
    stress_multiplier: float = 1.5,
    min_net_ci_low_bps: float = PRODUCTION_MIN_EDGE_BPS,
    min_samples: int = 50,
    seed: int = 0,
    signals: Sequence[int] | None = None,
    regimes: Sequence[str] | None = None,
    mask: Sequence[int] | None = None,
    funding_bps: Sequence[float | None] | None = None,
) -> HypothesisEvidence:
    horizon = hypothesis.prediction_horizon
    n = len(bars)
    sampling_interval = horizon
    min_bars = 40
    oos_start_raw = int(n * oos_frac)
    purge = horizon
    embargo = max(horizon, int(n * 0.01))
    oos_start = oos_start_raw + purge + embargo

    def _run(start_idx: int, end_idx: int, cost: float) -> EvaluationResult:
        if signals is not None:
            return evaluate_signal_array(
                bars=bars,
                signals=signals,
                regimes=regimes,
                mask=mask,
                direction_scope=hypothesis.direction_scope,
                funding_bps=funding_bps,
                horizon=horizon,
                cost_bps=cost,
                start_idx=start_idx,
                sampling_interval=sampling_interval,
                end_idx=end_idx,
            )
        return evaluate_window(
            bars=bars,
            aux=aux,
            signal_fn=signal_fn,
            mask=mask,
            direction_scope=hypothesis.direction_scope,
            funding_bps=funding_bps,
            horizon=horizon,
            cost_bps=cost,
            start_idx=start_idx,
            sampling_interval=sampling_interval,
            end_idx=end_idx,
        )

    is_result = _run(min_bars, oos_start_raw - 1, cost_bps)
    oos_result = _run(oos_start, n - 1, cost_bps)
    degraded_start = oos_start + max(1, (n - 1 - oos_start) // 2)
    degraded_oos_result = _run(degraded_start, n - 1, cost_bps)
    cost_stressed_oos = _run(oos_start, n - 1, cost_bps * stress_multiplier)

    net_ci_low_bps = oos_result.ci_low_bps
    sample_count = oos_result.sample_count
    certified, reasons = _certification_verdict(
        net_ci_low_bps=net_ci_low_bps,
        net_edge_bps=oos_result.net_edge_bps,
        sample_count=sample_count,
        min_net_ci_low_bps=min_net_ci_low_bps,
        min_samples=min_samples,
    )
    return HypothesisEvidence(
        hypothesis_id=hypothesis.hypothesis_id,
        symbol=hypothesis.symbol_scope[0],
        horizon=horizon,
        cost_bps=cost_bps,
        is_result=is_result,
        oos_result=oos_result,
        degraded_oos_result=degraded_oos_result,
        cost_stressed_oos=cost_stressed_oos,
        net_ci_low_bps=net_ci_low_bps,
        sample_count=sample_count,
        certified=certified,
        certification_reasons=tuple(reasons),
    )


def _certification_verdict(
    *,
    net_ci_low_bps: float | None,
    net_edge_bps: float | None,
    sample_count: int,
    min_net_ci_low_bps: float,
    min_samples: int,
) -> tuple[bool, list[str]]:
    """Mirror ``certify_candidate`` semantics: net CI lower >= threshold + samples."""
    reasons: list[str] = []
    if net_ci_low_bps is None:
        reasons.append("CI_UNAVAILABLE")
    elif net_ci_low_bps < min_net_ci_low_bps:
        reasons.append(f"CI_BELOW_THRESHOLD:{net_ci_low_bps:.2f}")
    if sample_count < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{sample_count}")
    if net_edge_bps is None or net_edge_bps <= 0:
        reasons.append("NEGATIVE_NET_EDGE")
    return (not reasons, reasons)


def run_all_hypotheses(
    hypotheses: Sequence[tuple[StrategyHypothesis, SignalFn]],
    *,
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    cost_bps_for: Callable[[int], float] | None = None,
) -> list[HypothesisEvidence]:
    """Run the catalog; cost is horizon-dependent unless ``cost_bps_for`` given."""
    evidence: list[HypothesisEvidence] = []
    for hypothesis, signal_fn in hypotheses:
        cost = (
            cost_bps_for(hypothesis.prediction_horizon)
            if cost_bps_for is not None
            else default_trading_cost_bps(hypothesis.prediction_horizon)
        )
        evidence.append(
            run_hypothesis_validation(
                hypothesis=hypothesis,
                signal_fn=signal_fn,
                bars=bars,
                aux=aux,
                cost_bps=cost,
            )
        )
    return evidence


def run_catalog_validation(
    hypotheses: Sequence[tuple[StrategyHypothesis, SignalFn]],
    *,
    bars: Sequence[OHLCVBar],
    funding: Sequence[float | None] | None = None,
) -> list[HypothesisEvidence]:
    """Precompute causal signals once and run the full catalog with the fast path."""
    frame = build_causal_frame(bars, funding)
    signals_by_id = signal_columns(frame)
    regimes = regime_columns(frame)
    evidence: list[HypothesisEvidence] = []
    for hypothesis, signal_fn in hypotheses:
        signal_id = hypothesis.hypothesis_id
        signals = signals_by_id.get(signal_id)
        if signals is None:
            raise ValueError(f"no precomputed signal for {signal_id}")
        cost_bps = default_trading_cost_bps(hypothesis.prediction_horizon)
        evidence.append(
            run_hypothesis_validation(
                hypothesis=hypothesis,
                signal_fn=signal_fn,
                bars=bars,
                aux={"funding": funding} if funding is not None else {},
                cost_bps=cost_bps,
                signals=signals,
                regimes=regimes,
            )
        )
    return evidence
