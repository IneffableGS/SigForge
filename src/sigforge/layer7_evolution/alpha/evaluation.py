"""Unified Alpha Evaluation Framework (Adaptive Alpha A).

Produces a single ``AlphaScore`` interface (IC / Sharpe / hit rate / drawdown /
turnover / stability / regime performance) from persisted EvaluationLedger
outcome records, reusing ``alpha/decay`` (IC + stability) and ``alpha/measure``
semantics. Read-only: never touches trading/OMS/truth/safety.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

from sigforge.layer7_evolution.alpha.decay import (
    information_coefficient,
    rolling_ic_stability,
)


@dataclass(frozen=True)
class AlphaEvaluationConfig:
    window_days: int = 30
    min_samples: int = 10
    sharpe_rf: float = 0.0
    # composite score weights over the normalized components
    weight_ic: float = 0.35
    weight_sharpe: float = 0.25
    weight_hit_rate: float = 0.2
    weight_stability: float = 0.2
    drawdown_penalty: float = 0.15


@dataclass(frozen=True)
class AlphaScore:
    """Unified alpha evaluation output (consumable by bandit/optimizer/routing)."""

    kind: str
    symbol: str = ""
    samples: int = 0
    ic: float | None = None
    sharpe: float | None = None
    hit_rate: float | None = None
    drawdown: float | None = None
    turnover: float | None = None
    stability: float | None = None
    regime_scores: dict[str, float] = field(default_factory=dict)
    regime_samples: dict[str, int] = field(default_factory=dict)
    score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "symbol": self.symbol,
            "samples": self.samples,
            "ic": self.ic,
            "sharpe": self.sharpe,
            "hit_rate": self.hit_rate,
            "drawdown": self.drawdown,
            "turnover": self.turnover,
            "stability": self.stability,
            "regime_scores": dict(self.regime_scores),
            "regime_samples": dict(self.regime_samples),
            "score": self.score,
        }


@dataclass
class AlphaScoreSet:
    """Unified set of AlphaScore per alpha kind / family (bandit/optimizer input)."""

    scores: dict[str, AlphaScore] = field(default_factory=dict)

    def to_dict(self) -> dict[str, dict[str, Any]]:
        return {k: v.to_dict() for k, v in self.scores.items()}

    def __getitem__(self, key: str) -> AlphaScore:
        return self.scores[key]

    def __iter__(self):
        return iter(self.scores)

    def __len__(self) -> int:
        return len(self.scores)


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _return_from_payload(payload: dict) -> float | None:
    ret = _to_float(payload.get("return_pct"))
    if ret is not None:
        return ret
    excess = _to_float(payload.get("excess_alpha_bps"))
    if excess is not None:
        return excess / 10000.0
    return None


def _records_since(records: list[dict], since: datetime) -> list[dict]:
    since_iso = since.isoformat()
    out = []
    for rec in records:
        created = str(rec.get("created_at") or "")
        if created and created >= since_iso:
            out.append(rec)
    return out


def _max_drawdown(returns: list[float]) -> float:
    peak = 0.0
    mdd = 0.0
    cum = 0.0
    for r in returns:
        cum += r
        peak = max(peak, cum)
        if peak > 0:
            mdd = max(mdd, (peak - cum) / peak)
    return mdd


def _daily_means(records: list[dict]) -> list[float]:
    per_day: dict[str, list[float]] = {}
    for rec in records:
        ret = _return_from_payload(rec.get("payload") or {})
        if ret is None:
            continue
        created = str(rec.get("created_at") or "")
        day = created[:10] if created else "unknown"
        per_day.setdefault(day, []).append(ret)
    return [sum(v) / len(v) for v in per_day.values()]


def evaluate_alpha_from_records(
    records: list[dict],
    *,
    kind: str = "paper_alpha",
    symbol: str = "",
    config: AlphaEvaluationConfig | None = None,
    now: datetime | None = None,
) -> AlphaScore:
    """Evaluate one alpha kind over a pre-filtered window of outcome records."""

    config = config or AlphaEvaluationConfig()
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(days=config.window_days)
    records = _records_since(list(records or []), window_start)
    if symbol:
        records = [r for r in records if (r.get("payload") or {}).get("symbol") == symbol]

    returns: list[float] = []
    directional: list[SimpleNamespace] = []
    regime_scores: dict[str, list[float]] = {}
    for rec in records:
        payload = rec.get("payload") or {}
        ret = _return_from_payload(payload)
        if ret is None:
            continue
        returns.append(ret)
        regime = str(rec.get("regime") or "unknown")
        regime_scores.setdefault(regime, []).append(ret)
        pred = _to_float(payload.get("prediction")) or _to_float(payload.get("bias_score"))
        if pred is not None:
            directional.append(
                SimpleNamespace(
                    bias="bullish" if pred > 0 else "bearish",
                    return_pct=ret,
                )
            )

    if len(returns) < config.min_samples:
        return AlphaScore(kind=kind, symbol=symbol, samples=len(returns))

    ic = information_coefficient(directional) if directional else None
    mean = sum(returns) / len(returns)
    std = math.sqrt(
        max(sum((r - mean) ** 2 for r in returns) / len(returns), 0.0)
    )
    sharpe = (mean - config.sharpe_rf) / std if std > 1e-12 else None
    hit_rate = sum(1 for r in returns if r > 0) / len(returns)
    drawdown = _max_drawdown(returns)
    turnover = len(returns) / max(config.window_days, 1)
    daily_means = _daily_means(records)
    stability = rolling_ic_stability(daily_means)

    regime_means = {r: sum(v) / len(v) for r, v in regime_scores.items()}
    regime_counts = {r: len(v) for r, v in regime_scores.items()}

    # Composite: weighted normalized components, minus drawdown penalty.
    comp = [
        (ic if ic is not None else 0.0) * config.weight_ic,
        (sharpe if sharpe is not None else 0.0) * config.weight_sharpe,
        hit_rate * config.weight_hit_rate,
        (stability if stability is not None else 0.0) * config.weight_stability,
    ]
    score = sum(comp) - drawdown * config.drawdown_penalty

    return AlphaScore(
        kind=kind,
        symbol=symbol,
        samples=len(returns),
        ic=ic,
        sharpe=sharpe,
        hit_rate=hit_rate,
        drawdown=drawdown,
        turnover=turnover,
        stability=stability,
        regime_scores=regime_means,
        regime_samples=regime_counts,
        score=score,
    )


def evaluate_alpha_from_ledger(
    ledger: Any,
    *,
    kind: str = "paper_alpha",
    symbol: str = "",
    config: AlphaEvaluationConfig | None = None,
    now: datetime | None = None,
) -> AlphaScore:
    """Evaluate one alpha kind over a rolling window of ledger outcomes."""

    try:
        records = ledger.by_kind(kind) or []
    except Exception:  # noqa: BLE001 - evaluation must never raise on ledger read
        records = []
    return evaluate_alpha_from_records(
        records,
        kind=kind,
        symbol=symbol,
        config=config,
        now=now,
    )


def build_alpha_score_set(
    ledger: Any,
    *,
    kinds: list[str] | None = None,
    config: AlphaEvaluationConfig | None = None,
    now: datetime | None = None,
) -> AlphaScoreSet:
    """One AlphaScore per kind (e.g. paper_alpha / shadow_alpha)."""

    from sigforge.layer7_evolution.alpha.metrics import ALPHA_KINDS

    target = kinds or list(ALPHA_KINDS)
    scores: dict[str, AlphaScore] = {}
    for kind in target:
        score = evaluate_alpha_from_ledger(
            ledger, kind=kind, config=config, now=now
        )
        if score.samples > 0:
            scores[kind] = score
    return AlphaScoreSet(scores=scores)
