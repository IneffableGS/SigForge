"""Decision-pipeline bridge for the React frontend (master contract).

Serves ``/api/decision/pipeline/analyze`` and ``/api/decision/pipeline/analyze-all``
with the field names the master frontend reads (``DecisionPipelineService``
output), backed by the real ``AnalyzeService`` analysis pipeline.

Safety properties:

* Read-only advisory output. ``AnalyzeService.analyze`` is always called with
  ``publish_trade_intent=False``; no TradeIntent is published or persisted and
  no order is placed. ``executionIntent`` is an advisory sizing preview of the
  decision council's (unpublished) intent, never an order.
* No fabricated numbers. ``grossEdgeBps`` is only reported when the analysis
  carries a real expected edge (``decision_provenance.expected_edge_bps``);
  otherwise it is ``null`` (master's heuristic edge is deliberately not ported).
  Venue step/tick sizes are ``null`` because exchange filters are not loaded on
  this path.
* The leverage suggestion follows master's volatility-percentile tiers and is
  always labelled ``leverageAdvisory: true``.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-pipeline"])

DEFAULT_SYMBOL = "BTCUSDT"
DEFAULT_TIMEFRAME = "1h"
DEFAULT_ACCOUNT_BALANCE = 10000.0
SCAN_DEFAULT_LIMIT = 10
SCAN_MAX_LIMIT = 50
SCAN_CONCURRENCY = 3
SCAN_DEFAULT_TIME_BUDGET_SEC = 120.0
SCAN_MAX_TIME_BUDGET_SEC = 300.0
STRONG_CONSENSUS_THRESHOLD = 0.45  # master's STRONG_* threshold, reported as consensusStrength

_TIMEFRAME_MINUTES = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "2h": 120,
    "4h": 240,
    "6h": 360,
    "8h": 480,
    "12h": 720,
    "1d": 1440,
}
_QUOTES = ("USDT", "USDC", "FDUSD", "BUSD", "USD")
_SYMBOL_PART = re.compile(r"^[A-Z0-9]{1,20}$")
_PM_SCORE = re.compile(r"(?:weighted|score)=(-?\d+(?:\.\d+)?)")

_SEAT_NAMES = {
    "technical": "Technical Analyst",
    "flow": "Flow & Derivatives Analyst",
    "macro": "Macro Analyst",
    "sentiment": "Sentiment Analyst",
    "trend_follower": "Trend Follower",
    "funding_carry": "Funding Carry",
    "onchain_flow": "Flow & Microstructure",
}
_SEAT_CATEGORIES = {
    "technical": "TREND",
    "trend_follower": "TREND",
    "flow": "FLOW",
    "onchain_flow": "FLOW",
    "funding_carry": "CARRY",
    "macro": "MACRO",
    "sentiment": "SENTIMENT",
}
_BIAS_SCORE = {"long": 1.0, "short": -1.0, "neutral": 0.0}
_BIAS_DIRECTION = {"long": "LONG", "short": "SHORT", "neutral": "NEUTRAL"}

# Single in-flight universe scan per process: analyze-all is a public GET that
# runs up to SCAN_MAX_LIMIT full analyses.
_SCAN_STATE = {"running": False}


class BridgeInputError(ValueError):
    """Invalid request parameter (reported as HTTP 422)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _round(value: float | None, digits: int) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def _error(status: int, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse({"success": False, "error": message, **extra}, status_code=status)


# --------------------------------------------------------------------------- inputs


def normalize_symbol(raw: Any) -> tuple[str, str]:
    """Return ``(pair, clean)``, e.g. ``("BTC/USDT", "BTCUSDT")``."""

    text = str(raw or DEFAULT_SYMBOL).strip().upper().split(":", 1)[0]
    if "/" in text:
        base, quote = (part.strip() for part in text.split("/", 1))
    else:
        base = quote = ""
        for candidate in _QUOTES:
            if text.endswith(candidate) and len(text) > len(candidate):
                base, quote = text[: -len(candidate)], candidate
                break
    if not base or not quote or not _SYMBOL_PART.match(base) or not _SYMBOL_PART.match(quote):
        raise BridgeInputError(f"INVALID_SYMBOL: {raw!r}")
    return f"{base}/{quote}", f"{base}{quote}"


def _parse_timeframe(raw: Any) -> str:
    timeframe = str(raw or DEFAULT_TIMEFRAME).strip()
    if timeframe not in _TIMEFRAME_MINUTES:
        raise BridgeInputError(
            f"INVALID_TIMEFRAME: {raw!r} (allowed: {', '.join(_TIMEFRAME_MINUTES)})"
        )
    return timeframe


def _parse_balance(raw: Any) -> float:
    if raw is None or raw == "":
        return DEFAULT_ACCOUNT_BALANCE
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise BridgeInputError(f"INVALID_TARGET_ACCOUNT_BALANCE: {raw!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise BridgeInputError(f"INVALID_TARGET_ACCOUNT_BALANCE: {raw!r}")
    return value


def _parse_int(raw: Any, *, default: int, name: str) -> int:
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise BridgeInputError(f"INVALID_{name}: {raw!r}") from exc


def _parse_float(raw: Any, *, default: float, name: str) -> float:
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise BridgeInputError(f"INVALID_{name}: {raw!r}") from exc
    if not math.isfinite(value):
        raise BridgeInputError(f"INVALID_{name}: {raw!r}")
    return value


async def _request_params(request: Request) -> dict[str, Any]:
    """Merge JSON body (POST) over query params, like master's ``router.all``."""

    params: dict[str, Any] = dict(request.query_params)
    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 - empty / non-JSON body keeps query params
            body = None
        if isinstance(body, dict):
            params.update({k: v for k, v in body.items() if v is not None and v != ""})
    return params


# ----------------------------------------------------------------------- indicators


def _ema_series(values: list[float], period: int) -> list[float | None]:
    """EMA seeded with the SMA of the first ``period`` values; warm-up is None."""

    out: list[float | None] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    k = 2.0 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def _last(series: list[float | None]) -> float | None:
    return series[-1] if series else None


def _macd(closes: list[float]) -> dict[str, float | None]:
    """Industry-standard MACD(12, 26, 9): DIF, DEA = EMA9(DIF), hist = DIF - DEA."""

    fast = _ema_series(closes, 12)
    slow = _ema_series(closes, 26)
    dif = [
        (f - s) if f is not None and s is not None else None for f, s in zip(fast, slow)
    ]
    valid = [v for v in dif if v is not None]
    dea_valid = _ema_series(valid, 9)
    macd_line = valid[-1] if valid else None
    signal_line = dea_valid[-1] if dea_valid else None
    histogram = (
        macd_line - signal_line if macd_line is not None and signal_line is not None else None
    )
    return {
        "macdLine": _round(macd_line, 4),
        "signalLine": _round(signal_line, 4),
        "histogram": _round(histogram, 4),
    }


def _rsi_wilder(closes: list[float], period: int = 14) -> float | None:
    if len(closes) <= period:
        return None
    gains = losses = 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains += max(diff, 0.0)
        losses += max(-diff, 0.0)
    avg_gain, avg_loss = gains / period, losses / period
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(diff, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-diff, 0.0)) / period
    if avg_loss == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def _atr_wilder(
    highs: list[float], lows: list[float], closes: list[float], period: int = 14
) -> float | None:
    trs = [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(1, len(closes))
    ]
    if len(trs) < period:
        return None
    atr = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr = (atr * (period - 1) + tr) / period
    return atr


def _bollinger(closes: list[float], period: int = 20, width: float = 2.0) -> dict[str, float | None]:
    if len(closes) < period:
        return {"upper": None, "middle": None, "lower": None, "bandwidth": None}
    window = closes[-period:]
    mean = sum(window) / period
    std = math.sqrt(sum((v - mean) ** 2 for v in window) / period)
    upper, lower = mean + width * std, mean - width * std
    return {
        "upper": _round(upper, 4),
        "middle": _round(mean, 4),
        "lower": _round(lower, 4),
        "bandwidth": _round((upper - lower) / mean, 4) if mean > 0 else None,
    }


def _std(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def _volatility(closes: list[float], timeframe: str) -> tuple[float | None, float | None]:
    """(annualized realized vol %, empirical percentile of the latest 20-bar vol).

    The percentile ranks the latest rolling 20-return realized volatility
    against every rolling window in the same snapshot (in-sample, 0-100).
    """

    returns = [
        math.log(closes[i] / closes[i - 1])
        for i in range(1, len(closes))
        if closes[i] > 0 and closes[i - 1] > 0
    ]
    if len(returns) < 2:
        return None, None
    bars_per_year = 365 * 24 * 60 / _TIMEFRAME_MINUTES.get(timeframe, 60)
    annualized = _std(returns) * math.sqrt(bars_per_year) * 100
    window = 20
    rolling = [_std(returns[i - window : i]) for i in range(window, len(returns) + 1)]
    percentile = None
    if len(rolling) >= 10:
        latest = rolling[-1]
        percentile = 100.0 * sum(1 for v in rolling if v <= latest) / len(rolling)
    return _round(annualized, 2), _round(percentile, 1)


def compute_indicator_metrics(bars: list[Any], timeframe: str) -> dict[str, Any] | None:
    """Master ``IndicatorMetrics`` from snapshot OHLCV bars (None when no bars)."""

    if not bars:
        return None
    closes = [float(b.close) for b in bars]
    highs = [float(b.high) for b in bars]
    lows = [float(b.low) for b in bars]
    volumes = [float(b.volume) for b in bars]
    price = closes[-1]
    atr = _atr_wilder(highs, lows, closes, 14)
    vol20 = volumes[-20:]
    avg_vol20 = sum(vol20) / len(vol20) if vol20 else 0.0
    annualized, percentile = _volatility(closes, timeframe)
    return {
        "currentPrice": _round(price, 4),
        "ema9": _round(_last(_ema_series(closes, 9)), 4),
        "ema21": _round(_last(_ema_series(closes, 21)), 4),
        "ema50": _round(_last(_ema_series(closes, 50)), 4),
        "rsi14": _round(_rsi_wilder(closes, 14), 2),
        "macd": _macd(closes),
        "atr14": _round(atr, 4),
        "atrPercent": _round(atr / price * 100, 2) if atr is not None and price > 0 else None,
        "bollingerBands": _bollinger(closes),
        "volumeRatio20": _round(volumes[-1] / avg_vol20, 2) if avg_vol20 > 0 else None,
        "annualizedVolatilityPct": annualized,
        "volatilityPercentile": percentile,
        "barsUsed": len(bars),
        "conventions": "EMA SMA-seeded; MACD(12,26,9) hist=DIF-DEA; RSI/ATR Wilder; BB(20,2) population std",
    }


def advisory_leverage(volatility_percentile: float | None) -> int | None:
    """Master's volatility-percentile tiers (advisory only)."""

    if volatility_percentile is None:
        return None
    if volatility_percentile > 75:
        return 2
    if volatility_percentile > 50:
        return 3
    if volatility_percentile < 25:
        return 6
    return 5


# ---------------------------------------------------------------------- mapping


def _load_regime_weights(app: Any) -> dict[str, dict[str, float]]:
    try:
        from sigforge.layer4_decision.agents.portfolio_manager import load_regime_weights

        weights = load_regime_weights(getattr(app, "config_dir", "config"))
        return weights if isinstance(weights, dict) else {}
    except Exception:  # noqa: BLE001 - weights are display metadata
        logger.debug("regime weights unavailable", exc_info=True)
        return {}


def _scalar_signals(metadata: Any) -> dict[str, Any]:
    signals: dict[str, Any] = {}
    if not isinstance(metadata, dict):
        return signals
    nested = metadata.get("indicators")
    for source in (metadata, nested if isinstance(nested, dict) else {}):
        for key, value in source.items():
            if len(signals) >= 16:
                return signals
            if isinstance(value, bool) or value is None:
                continue
            if isinstance(value, (int, float)):
                if math.isfinite(float(value)):
                    signals[str(key)] = round(float(value), 6)
            elif isinstance(value, str) and len(value) <= 64:
                signals[str(key)] = value
    return signals


def _seats(reports: list[Any], regime_weights: dict[str, float]) -> list[dict[str, Any]]:
    # Missing agents default to 0.1, exactly like PortfolioManagerAgent.decide.
    raw = {r.agent_id: float(regime_weights.get(r.agent_id, 0.1)) for r in reports}
    total = sum(raw.values()) if regime_weights else 0.0
    seats = []
    for report in reports:
        bias = str(report.bias)
        confidence = float(report.confidence)
        seats.append(
            {
                "id": report.agent_id,
                "name": _SEAT_NAMES.get(report.agent_id, report.agent_id.replace("_", " ").title()),
                "category": _SEAT_CATEGORIES.get(report.agent_id, "OTHER"),
                "score": round(_BIAS_SCORE.get(bias, 0.0) * confidence, 3),
                "confidence": round(confidence, 2),
                "weight": round(raw[report.agent_id] / total, 4) if total > 0 else None,
                "direction": _BIAS_DIRECTION.get(bias, "NEUTRAL"),
                "rationale": report.thesis,
                "signals": _scalar_signals(report.metadata),
                "evidence": list(report.evidence or [])[:8],
            }
        )
    return seats


def _consensus_score(
    decision: Any, reports: list[Any], regime_weights: dict[str, float]
) -> tuple[float | None, str | None]:
    if decision is not None:
        texts = [str(getattr(decision, "rationale", "") or "")]
        texts += [
            str(step.summary)
            for step in getattr(decision, "reasoning_chain", None) or []
            if getattr(step, "agent_id", "") == "portfolio_manager"
        ]
        for text in reversed(texts):
            match = _PM_SCORE.search(text)
            if match:
                return round(float(match.group(1)), 4), "portfolio_manager"
    if reports and regime_weights:
        score = sum(
            _BIAS_SCORE.get(str(r.bias), 0.0)
            * float(regime_weights.get(r.agent_id, 0.1))
            * float(r.confidence)
            for r in reports
        )
        return round(score, 4), "recomputed_regime_weights"
    return None, None


def _consensus_direction(decision: Any) -> str:
    """BUY | SELL | HOLD from the portfolio manager's (authoritative) action."""

    action = str(getattr(decision, "action", "") or "hold") if decision is not None else "hold"
    if action in {"open_long", "add"}:
        return "BUY"
    if action == "open_short":
        return "SELL"
    return "HOLD"


def _consensus_strength(direction: str, score: float | None) -> str | None:
    if direction == "HOLD" or score is None:
        return None
    return "STRONG" if abs(score) >= STRONG_CONSENSUS_THRESHOLD else "NORMAL"


def _master_regime(native: str, forecast: Any) -> str:
    native = (native or "").strip().lower()
    trend = str(getattr(forecast, "trend", "") or "")
    if native == "trending":
        if trend == "up":
            return "TRENDING_BULLISH"
        if trend == "down":
            return "TRENDING_BEARISH"
        return "TRENDING"
    if native == "ranging":
        return "LOW_VOLATILITY_RANGE"
    if native == "high_volatility":
        return "HIGH_VOLATILITY_EXPANSION"
    return native.upper() or "UNKNOWN"


def _real_edge_bps(intent: Any) -> float | None:
    provenance = getattr(intent, "decision_provenance", None) if intent is not None else None
    value = getattr(provenance, "expected_edge_bps", None) if provenance is not None else None
    if value is None:
        return None
    try:
        edge = float(value)
    except (TypeError, ValueError):
        return None
    return edge if math.isfinite(edge) else None


def _fmt(value: float, digits: int) -> str:
    return f"{value:.{digits}f}"


def _execution_intent(
    intent: Any,
    direction: str,
    *,
    clean_symbol: str,
    current_price: float | None,
    balance: float,
    leverage: int | None,
) -> dict[str, Any] | None:
    if intent is None or direction == "HOLD" or intent.entry is None:
        return None
    intent_type = getattr(intent.intent_type, "value", str(intent.intent_type))
    side = {"open_long": "BUY", "open_short": "SELL", "add_position": "BUY"}.get(intent_type)
    if side is None or direction != side:
        return None
    price = float(intent.entry.price) if intent.entry.price is not None else current_price
    if not price or price <= 0:
        return None
    if intent.entry.notional_usdt is not None:
        notional = float(intent.entry.notional_usdt)
    else:
        notional = balance * float(intent.entry.size_pct_equity)
    quantity = notional / price
    sl_pct = float(intent.exit.stop_loss_pct)
    tp_pct = float(intent.exit.take_profit_pct)
    if side == "BUY":
        stop_loss, take_profit = price * (1 - sl_pct), price * (1 + tp_pct)
    else:
        stop_loss, take_profit = price * (1 + sl_pct), price * (1 - tp_pct)
    return {
        "intentId": intent.intent_id,
        "symbol": clean_symbol,
        "side": side,
        "recommendedLeverage": leverage,
        "leverageAdvisory": True,
        "intentLeverage": int(intent.leverage),
        "quantity": round(quantity, 8),
        "quantityStr": _fmt(quantity, 8),
        "limitPrice": round(price, 8),
        "limitPriceStr": _fmt(price, 8),
        "stopLossPrice": round(stop_loss, 8),
        "stopLossPriceStr": _fmt(stop_loss, 8),
        "takeProfitPrice": round(take_profit, 8),
        "takeProfitPriceStr": _fmt(take_profit, 8),
        "stopLossPct": sl_pct,
        "takeProfitPct": tp_pct,
        "notionalUsdt": round(notional, 2),
        "sizePctEquity": float(intent.entry.size_pct_equity),
        "stepSize": None,
        "tickSize": None,
        "minNotionalPassed": None,
        "venueFiltersApplied": False,
        "advisory": True,
        "published": False,
        "reason": (
            f"Advisory sizing preview of the unpublished decision-council intent ({intent_type}); "
            "not published, not an order. Venue step/tick filters not applied."
        ),
    }


def map_analysis(
    result: Any,
    *,
    clean_symbol: str,
    pair: str,
    timeframe: str,
    balance: float,
    regime_weights_table: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Map an ``AnalyzeResult`` to master's ``DecisionPipelineOutput`` shape."""

    state = result.state or {}
    snapshot = result.snapshot
    forecast = result.forecast
    decision = result.decision
    reports = list(state.get("analyst_reports") or [])
    native_regime = str(result.regime or state.get("regime") or "")
    regime_weights = regime_weights_table.get(native_regime) or regime_weights_table.get(
        "ranging", {}
    )

    snap_tf = str(getattr(snapshot, "timeframe", "") or timeframe)
    indicators = compute_indicator_metrics(list(getattr(snapshot, "ohlcv", []) or []), snap_tf)
    vol_pct = indicators.get("volatilityPercentile") if indicators else None
    leverage = advisory_leverage(vol_pct)
    score, score_source = _consensus_score(decision, reports, regime_weights)
    direction = _consensus_direction(decision)
    confidence = (
        float(decision.confidence)
        if decision is not None
        else (float(state["debate"].confidence) if state.get("debate") is not None else None)
    )
    current_price = indicators.get("currentPrice") if indicators else None
    execution_intent = _execution_intent(
        result.intent,
        direction,
        clean_symbol=clean_symbol,
        current_price=current_price,
        balance=balance,
        leverage=leverage,
    )

    edge_bps = _real_edge_bps(result.intent)
    benchmark_notional = execution_intent["notionalUsdt"] if execution_intent else None
    estimated_profit = (
        round(benchmark_notional * edge_bps / 10000, 2)
        if edge_bps is not None and benchmark_notional is not None
        else None
    )

    master_regime = _master_regime(native_regime, forecast)
    explanation_parts = [f"council regime={native_regime or 'unknown'}"]
    if forecast is not None:
        explanation_parts.append(
            f"forecast trend={forecast.trend} (P(up)={_round(forecast.direction_prob, 2)}, "
            f"horizon={forecast.horizon})"
        )
    if decision is not None:
        explanation_parts.append(f"PM {decision.action}: {decision.rationale}")

    risk = state.get("risk")
    return {
        "symbol": clean_symbol,
        "pair": pair,
        "timestampUtc": _utc_now(),
        "timeframe": snap_tf,
        "regime": master_regime,
        "nativeRegime": native_regime or None,
        "regimeExplanation": "; ".join(explanation_parts),
        "indicators": indicators,
        "seats": _seats(reports, regime_weights),
        "consensusScore": score,
        "consensusScoreSource": score_source,
        "consensusDirection": direction,
        "consensusStrength": _consensus_strength(direction, score),
        "decisionAction": getattr(decision, "action", None) if decision is not None else None,
        "confidence": _round(confidence, 4) if confidence is not None else None,
        "grossEdgeBps": _round(edge_bps, 1) if edge_bps is not None else None,
        "grossEdgePct": _round(edge_bps / 100, 2) if edge_bps is not None else None,
        "grossEdgeSource": "decision_provenance.expected_edge_bps" if edge_bps is not None else None,
        "estimatedProfitUsdt": estimated_profit,
        "recommendedLeverage": leverage,
        "leverageAdvisory": True,
        "leverageBasis": (
            "volatilityPercentile tiers (>75: 2x, >50: 3x, <25: 6x, else 5x); advisory only"
        ),
        "executionIntent": execution_intent,
        "riskAssessment": (
            {
                "approved": bool(risk.approved),
                "riskScore": _round(float(risk.risk_score), 4),
                "notes": list(risk.notes or []),
            }
            if risk is not None
            else None
        ),
        "forecast": (
            {
                "trend": forecast.trend,
                "forecastReturn": _round(forecast.forecast_return, 6),
                "directionProb": _round(forecast.direction_prob, 4),
                "confidence": _round(forecast.confidence, 4),
                "horizon": forecast.horizon,
            }
            if forecast is not None
            else None
        ),
        "traceId": result.trace_id,
        "tradeIntentPublished": False,
        "advisory": True,
        "source": "python-analyze-service",
    }


# ---------------------------------------------------------------------- service


async def _analyze_one(
    service: Any,
    pair: str,
    clean: str,
    *,
    timeframe: str,
    balance: float,
    weights: dict[str, dict[str, float]],
) -> dict[str, Any]:
    result = await service.analyze(pair, timeframe=timeframe, publish_trade_intent=False)
    return map_analysis(
        result,
        clean_symbol=clean,
        pair=pair,
        timeframe=timeframe,
        balance=balance,
        regime_weights_table=weights,
    )


@router.get("/decision/pipeline/analyze")
@router.post("/decision/pipeline/analyze")
async def bridge_decision_pipeline_analyze(request: Request) -> Any:
    """Run the real analysis pipeline for one symbol (advisory, no TradeIntent)."""

    from sigforge.application.factory import AnalyzeService

    try:
        params = await _request_params(request)
        pair, clean = normalize_symbol(params.get("symbol"))
        timeframe = _parse_timeframe(params.get("timeframe"))
        balance = _parse_balance(params.get("targetAccountBalance"))
    except BridgeInputError as exc:
        return _error(422, str(exc))

    app = request.app.state.sf
    try:
        analysis = await _analyze_one(
            AnalyzeService(app),
            pair,
            clean,
            timeframe=timeframe,
            balance=balance,
            weights=_load_regime_weights(app),
        )
    except Exception as exc:  # noqa: BLE001 - reported, never fabricated
        logger.warning("decision pipeline analyze failed for %s: %s", pair, exc)
        return _error(500, f"DECISION_PIPELINE_FAILED: {exc}")
    return {"success": True, "analysis": analysis}


def _universe_pairs(app: Any, limit: int) -> list[tuple[str, str]]:
    from sigforge.application.universe_helpers import universe_service_for

    listing = universe_service_for(app).list_symbols(limit=limit)
    symbols = getattr(listing, "symbols", None)
    if symbols is None and isinstance(listing, dict):
        symbols = listing.get("symbols")
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in symbols or []:
        try:
            pair, clean = normalize_symbol(raw)
        except BridgeInputError:
            continue
        if clean not in seen:
            seen.add(clean)
            pairs.append((pair, clean))
    return pairs[:limit]


def _scan_sort_key(item: dict[str, Any]) -> tuple:
    edge = item.get("grossEdgeBps")
    return (
        edge is None,
        -(edge if edge is not None else 0.0),
        -abs(item.get("consensusScore") or 0.0),
        -(item.get("confidence") or 0.0),
        item.get("symbol") or "",
    )


class ScanInProgress(RuntimeError):
    """Another universe scan is already running in this process."""


class UniverseUnavailable(RuntimeError):
    """The universe listing could not be loaded."""


async def run_universe_scan(
    app: Any,
    *,
    timeframe: str,
    balance: float,
    limit: int,
    budget: float,
    on_progress: Callable[[dict], None] | None = None,
) -> dict[str, Any]:
    """Universe analysis scan: bounded concurrency, per-symbol errors, time budget.

    Single-flight per process (``_SCAN_STATE``): raises ``ScanInProgress`` when a
    scan is already running and ``UniverseUnavailable`` when the universe listing
    fails. ``on_progress`` is called once per symbol as it finishes -- analysed,
    failed or cancelled by the time budget -- with
    ``{"symbol", "ok", "done", "total"}``.
    """

    from sigforge.application.factory import AnalyzeService

    if _SCAN_STATE["running"]:
        raise ScanInProgress("SCAN_IN_PROGRESS: another universe scan is running")
    _SCAN_STATE["running"] = True
    try:
        try:
            pairs = await asyncio.to_thread(_universe_pairs, app, limit)
        except Exception as exc:  # noqa: BLE001
            logger.warning("universe listing failed: %s", exc)
            raise UniverseUnavailable(f"UNIVERSE_UNAVAILABLE: {exc}") from exc

        service = AnalyzeService(app)
        weights = _load_regime_weights(app)
        semaphore = asyncio.Semaphore(SCAN_CONCURRENCY)

        async def _bounded(pair: str, clean: str) -> dict[str, Any]:
            async with semaphore:
                return await _analyze_one(
                    service, pair, clean, timeframe=timeframe, balance=balance, weights=weights
                )

        tasks = {
            asyncio.ensure_future(_bounded(pair, clean)): clean for pair, clean in pairs
        }
        if on_progress is not None:
            _report_progress(tasks, on_progress)
        results: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        timed_out = False
        if tasks:
            done, pending = await asyncio.wait(tasks.keys(), timeout=budget)
            for task in pending:
                task.cancel()
            if pending:
                timed_out = True
                await asyncio.gather(*pending, return_exceptions=True)
            for task, clean in tasks.items():
                if task in pending:
                    errors.append({"symbol": clean, "error": f"TIME_BUDGET_EXCEEDED ({budget:g}s)"})
                    continue
                exc = task.exception()
                if exc is not None:
                    errors.append({"symbol": clean, "error": f"{type(exc).__name__}: {exc}"})
                else:
                    results.append(task.result())
        results.sort(key=_scan_sort_key)
        return {
            "success": True,
            "totalScanned": len(results),
            "timestampUtc": _utc_now(),
            "results": results,
            "errors": errors,
            "requestedSymbols": len(pairs),
            "limit": limit,
            "timeframe": timeframe,
            "timeBudgetSec": budget,
            "timedOut": timed_out,
            "sortKey": "grossEdgeBps desc (null last), then |consensusScore| desc, confidence desc",
            "source": "python-analyze-service+universe-service",
        }
    finally:
        _SCAN_STATE["running"] = False


def _report_progress(
    tasks: dict[asyncio.Future, str], on_progress: Callable[[dict], None]
) -> None:
    """Call ``on_progress`` once per task as it finishes (done callbacks run on the
    loop, before ``asyncio.wait``/``gather`` resume the scan)."""

    total = len(tasks)
    counter = {"done": 0}

    def _finished(task: asyncio.Future) -> None:
        counter["done"] += 1
        ok = not task.cancelled() and task.exception() is None
        try:
            on_progress(
                {"symbol": tasks[task], "ok": ok, "done": counter["done"], "total": total}
            )
        except Exception:  # noqa: BLE001 - progress reporting never breaks the scan
            logger.exception("universe scan progress callback failed")

    for task in tasks:
        task.add_done_callback(_finished)


def parse_scan_params(params: dict[str, Any]) -> dict[str, Any]:
    """Validate universe-scan inputs (raises ``BridgeInputError``).

    Returns ``{"timeframe", "balance", "limit", "budget"}`` with the limit and
    time budget clamped to their maxima.
    """

    timeframe = _parse_timeframe(params.get("timeframe"))
    balance = _parse_balance(params.get("targetAccountBalance"))
    limit = _parse_int(params.get("limit"), default=SCAN_DEFAULT_LIMIT, name="LIMIT")
    if limit < 1:
        raise BridgeInputError(f"INVALID_LIMIT: {limit}")
    limit = min(limit, SCAN_MAX_LIMIT)
    budget = _parse_float(
        params.get("timeBudgetSec"),
        default=SCAN_DEFAULT_TIME_BUDGET_SEC,
        name="TIME_BUDGET_SEC",
    )
    if budget <= 0:
        raise BridgeInputError(f"INVALID_TIME_BUDGET_SEC: {budget}")
    budget = min(budget, SCAN_MAX_TIME_BUDGET_SEC)
    return {"timeframe": timeframe, "balance": balance, "limit": limit, "budget": budget}


@router.get("/decision/pipeline/analyze-all")
async def bridge_decision_pipeline_analyze_all(request: Request) -> Any:
    """Universe analysis scan: bounded concurrency, per-symbol errors, time budget."""

    try:
        parsed = parse_scan_params(await _request_params(request))
    except BridgeInputError as exc:
        return _error(422, str(exc))

    try:
        return await run_universe_scan(request.app.state.sf, **parsed)
    except ScanInProgress as exc:
        return _error(429, str(exc))
    except UniverseUnavailable as exc:
        return _error(500, str(exc))
