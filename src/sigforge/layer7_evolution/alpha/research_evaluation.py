from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.dataset import build_training_rows, feature_names_for
from sigforge.layer2_forecast.training.ohlcv_features import features_vector
from sigforge.layer2_forecast.training.purged_cv import walkforward_oos_indices
from sigforge.layer7_evolution.alpha.canonical_cost import TradingCost, net_edge_bps


@dataclass(frozen=True)
class ResearchResult:
    symbol: str
    horizon: int
    regime: str
    direction: str
    sample_count: int
    model_version: str
    feature_version: str
    dataset_version: str
    cost_model_version: str
    gross_edge_bps: Decimal | None
    cost_bps: Decimal | None
    net_edge_bps: Decimal | None
    ci_low_bps: Decimal | None
    ci_high_bps: Decimal | None
    accuracy: float | None
    brier_score: float | None
    timestamp: datetime
    evidence_id: str = ""

    def has_sufficient_evidence(self, min_samples: int = 50) -> bool:
        return self.sample_count >= min_samples and self.net_edge_bps is not None


def _fit_predict(train_rows, test_row, names):
    from sklearn.ensemble import HistGradientBoostingClassifier

    X = [features_vector(r.features, names) for r in train_rows]
    y = [r.label for r in train_rows]
    model = HistGradientBoostingClassifier(max_iter=80, max_depth=4, random_state=42)
    model.fit(X, y)
    proba = model.predict_proba([features_vector(test_row.features, names)])[0]
    return float(proba[1]) if len(proba) > 1 else float(proba[0])


def run_research_evaluation(
    *,
    symbol: str,
    bars: list[OHLCVBar],
    horizon: int,
    cost: TradingCost,
    model_version: str,
    feature_version: str,
    dataset_version: str,
    cost_model_version: str,
    direction: Literal["long", "short"] = "long",
    purge_gap: int | None = None,
    embargo_pct: float = 0.02,
) -> ResearchResult:
    """Leak-free purged walk-forward alpha evaluation.

    purge_gap defaults to the label horizon so training labels never overlap
    the OOS test window; embargo_pct adds a fractional buffer.
    """
    purge = horizon if purge_gap is None else purge_gap
    rows = build_training_rows(
        bars,
        horizon=horizon,
        min_bars=40,
        direction_threshold=0.001,
        feature_set="ohlcv",
    )
    names = feature_names_for("ohlcv")
    pairs = walkforward_oos_indices(
        len(rows),
        min_train_samples=60,
        step=6,
        purge_gap=purge,
        embargo_pct=embargo_pct,
    )
    returns: list[float] = []
    probs: list[float] = []
    labels: list[int] = []
    for train_end, test_i in pairs:
        prob = _fit_predict(rows[:train_end], rows[test_i], names)
        sign = 1.0 if direction == "long" else -1.0
        returns.append(sign * float(rows[test_i].forward_return))
        probs.append(prob)
        labels.append(rows[test_i].label)

    n = len(returns)
    gross = None
    ci_low = None
    ci_high = None
    if n > 0:
        mean = sum(returns) / n
        gross = Decimal(str(mean)) * Decimal("10000")
        if n > 1:
            sd = (sum((x - mean) ** 2 for x in returns) / (n - 1)) ** 0.5
            se = sd / (n ** 0.5)
            ci_low = Decimal(str(mean - 1.96 * se)) * Decimal("10000")
            ci_high = Decimal(str(mean + 1.96 * se)) * Decimal("10000")

    accuracy = None
    if n > 0:
        accuracy = sum(int(p > 0.5) == y for p, y in zip(probs, labels, strict=True)) / n

    net = net_edge_bps(gross, cost)
    return ResearchResult(
        symbol=symbol,
        horizon=horizon,
        regime="all",
        direction=direction,
        sample_count=n,
        model_version=model_version,
        feature_version=feature_version,
        dataset_version=dataset_version,
        cost_model_version=cost_model_version,
        gross_edge_bps=gross,
        cost_bps=cost.total_bps,
        net_edge_bps=net,
        ci_low_bps=ci_low,
        ci_high_bps=ci_high,
        accuracy=accuracy,
        brier_score=None,
        timestamp=datetime.now(timezone.utc),
    )
