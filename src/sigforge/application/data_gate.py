from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.core.config.settings import DataGateSettings
from sigforge.layer1_data.quality import DataQualityReport, FieldStatus

_SEVERITY_RANK = {"allow": 0, "degrade": 1, "block": 2}
_ABORT_ANALYZE_REASONS = frozenset({"PLACEHOLDER_DATA", "OHLCV_EMPTY"})
_OPEN_INTENT_TYPES = frozenset(
    {
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
    }
)


class DataGatePath(StrEnum):
    ANALYZE = "analyze"
    TRADE_OPEN = "trade_open"


class OpenDataVerdict(BaseModel):
    verdict: str
    reasons: list[str] = Field(default_factory=list)
    size_mult: float = 1.0
    confidence_cap: float | None = None
    mode: str
    path: str
    core_score: int
    context_score: int
    abort_analyze: bool = False


def _max_severity(current: str, candidate: str) -> str:
    if _SEVERITY_RANK[candidate] > _SEVERITY_RANK[current]:
        return candidate
    return current


def _has_451_or_geo(source_errors: list[tuple[str, str]]) -> bool:
    for _, err in source_errors:
        lowered = err.lower()
        if "451" in lowered or "geo" in lowered:
            return True
    return False


def _block_status(blocks: dict, name: str) -> FieldStatus | None:
    block = blocks.get(name)
    return block.status if block is not None else None


def _funding_failed(blocks: dict) -> bool:
    return _block_status(blocks, "funding") == FieldStatus.FETCH_FAILED


def _oi_failed(blocks: dict) -> bool:
    return _block_status(blocks, "open_interest") == FieldStatus.FETCH_FAILED


def _is_spot_fallback(quality: DataQualityReport) -> bool:
    ohlcv = quality.blocks.get("ohlcv")
    source = (ohlcv.source if ohlcv is not None else "") or ""
    normalized = source.lower()
    # Named venues before generic "fallback" / tier-45 proxy (mirrors ohlcv_source_tier_score).
    if "binance_futures" in normalized or "fapi" in normalized:
        return False
    if "okx" in normalized or "bybit" in normalized:
        return False
    if quality.ohlcv_source_tier_score == 45:
        return True
    if ohlcv is None:
        return False
    if ohlcv.status != FieldStatus.FALLBACK:
        return False
    return "vision" in normalized or ("spot" in normalized and "futures" not in normalized)


def _has_placeholder(blocks: dict) -> bool:
    for name in ("ohlcv", "funding", "open_interest"):
        status = _block_status(blocks, name)
        if status == FieldStatus.PLACEHOLDER:
            return True
    return False


def _ohlcv_empty(blocks: dict) -> bool:
    status = _block_status(blocks, "ohlcv")
    return status in {FieldStatus.MISSING, None}


def _rule_severity(
    reason: str,
    *,
    mode: str,
    path: DataGatePath,
    paper_warn: bool = False,
) -> str:
    if paper_warn and mode == "paper":
        return "allow"

    if reason in {"PLACEHOLDER_DATA", "OHLCV_EMPTY"}:
        return "block"

    if reason == "HTTP_451_OR_GEO":
        if mode == "live" and path == DataGatePath.TRADE_OPEN:
            return "block"
        return "degrade"

    if reason == "FUNDING_AND_OI_FAILED":
        if mode == "paper":
            return "degrade"
        return "block"

    if reason == "FUNDING_FAILED":
        if mode == "live" and path == DataGatePath.TRADE_OPEN:
            return "block"
        if mode == "testnet" and path == DataGatePath.TRADE_OPEN:
            return "degrade"
        if mode == "paper":
            return "allow"
        return "degrade"

    if reason == "OI_FAILED":
        if mode == "live" and path == DataGatePath.TRADE_OPEN:
            return "block"
        if mode == "testnet" and path == DataGatePath.TRADE_OPEN:
            return "degrade"
        if mode == "paper":
            return "allow"
        return "degrade"

    if reason == "OHLCV_SPOT_FALLBACK":
        if mode == "live" and path == DataGatePath.TRADE_OPEN:
            return "block"
        if mode == "testnet" and path == DataGatePath.TRADE_OPEN:
            return "degrade"
        if mode == "paper":
            return "allow"
        return "degrade"

    if reason == "CORE_BELOW_FLOOR":
        if mode == "paper":
            return "allow"
        return "block"

    if reason == "CONTEXT_THIN":
        if mode == "paper":
            return "allow"
        if mode == "live" and path == DataGatePath.TRADE_OPEN:
            return "block"
        if mode == "testnet":
            return "degrade"
        return "degrade"

    return "allow"


def _degrade_key_for_reason(reason: str) -> str | None:
    mapping = {
        "OHLCV_SPOT_FALLBACK": "spot_fallback",
        "HTTP_451_OR_GEO": "geo_or_funding",
        "FUNDING_FAILED": "geo_or_funding",
        "FUNDING_AND_OI_FAILED": "geo_or_funding",
        "OI_FAILED": "oi_only",
        "CONTEXT_THIN": "context_thin",
    }
    return mapping.get(reason)


def evaluate_data_gate(
    *,
    quality: DataQualityReport,
    mode: str,
    path: DataGatePath,
    source_errors: list[tuple[str, str]],
    settings: DataGateSettings | None,
    ohlcv_bars: int | None = None,
    min_bars: int = 10,
) -> OpenDataVerdict:
    cfg = settings or DataGateSettings()
    blocks = quality.blocks
    reasons: list[str] = []
    verdict = "allow"
    degrade_keys: list[str] = []

    def _apply(reason: str, *, paper_warn: bool = False) -> None:
        nonlocal verdict
        severity = _rule_severity(reason, mode=mode, path=path, paper_warn=paper_warn)
        if reason not in reasons:
            reasons.append(reason)
        verdict = _max_severity(verdict, severity)
        key = _degrade_key_for_reason(reason)
        if key and severity == "degrade":
            degrade_keys.append(key)

    if _has_placeholder(blocks):
        _apply("PLACEHOLDER_DATA")

    if _ohlcv_empty(blocks) or (ohlcv_bars is not None and ohlcv_bars < min_bars):
        _apply("OHLCV_EMPTY")

    funding_failed = _funding_failed(blocks)
    oi_failed = _oi_failed(blocks)
    has_geo = _has_451_or_geo(source_errors)

    if funding_failed and oi_failed:
        _apply("FUNDING_AND_OI_FAILED")
    else:
        if has_geo and (funding_failed or oi_failed):
            _apply("HTTP_451_OR_GEO")
        if funding_failed:
            _apply("FUNDING_FAILED", paper_warn=True)
        if oi_failed:
            _apply("OI_FAILED", paper_warn=True)

    if _is_spot_fallback(quality):
        _apply("OHLCV_SPOT_FALLBACK", paper_warn=True)

    floor = cfg.floors.get(mode, cfg.floors["testnet"])
    if quality.core_score < floor.core:
        _apply("CORE_BELOW_FLOOR", paper_warn=True)

    if quality.context_score < floor.context and mode != "paper":
        _apply("CONTEXT_THIN")

    if path == DataGatePath.ANALYZE:
        if verdict == "block" and not (set(reasons) & _ABORT_ANALYZE_REASONS):
            verdict = "degrade"

    if path == DataGatePath.TRADE_OPEN and mode == "live" and verdict == "degrade":
        verdict = "block"

    size_mult = 1.0
    confidence_cap: float | None = None
    if verdict == "degrade" and degrade_keys:
        size_mult = 1.0
        confidence_cap = 1.0
        for key in degrade_keys:
            coeffs = cfg.degrade[key]
            size_mult = min(size_mult, coeffs.size_mult)
            confidence_cap = min(confidence_cap, coeffs.confidence_cap)

    abort_analyze = bool(set(reasons) & _ABORT_ANALYZE_REASONS)

    return OpenDataVerdict(
        verdict=verdict,
        reasons=reasons,
        size_mult=size_mult,
        confidence_cap=confidence_cap,
        mode=mode,
        path=path.value,
        core_score=quality.core_score,
        context_score=quality.context_score,
        abort_analyze=abort_analyze,
    )


def is_open_intent(intent: TradeIntent | Any) -> bool:
    intent_type = getattr(intent, "intent_type", intent)
    if isinstance(intent_type, IntentType):
        return intent_type in _OPEN_INTENT_TYPES
    value = getattr(intent_type, "value", str(intent_type))
    try:
        return IntentType(value) in _OPEN_INTENT_TYPES
    except ValueError:
        return False


def apply_verdict_to_intent(intent: TradeIntent, verdict: OpenDataVerdict) -> TradeIntent:
    if verdict.verdict != "degrade" or not is_open_intent(intent):
        return intent
    updates: dict[str, Any] = {}
    if intent.entry is not None and verdict.size_mult != 1.0:
        new_size = intent.entry.size_pct_equity * Decimal(str(verdict.size_mult))
        updates["entry"] = intent.entry.model_copy(update={"size_pct_equity": new_size})
    if verdict.confidence_cap is not None:
        updates["confidence"] = min(intent.confidence, verdict.confidence_cap)
    if not updates:
        return intent
    return intent.model_copy(update=updates)


def should_block_open_for_data_gate(
    intent: TradeIntent | Any,
    verdict: OpenDataVerdict | dict[str, Any] | None,
) -> tuple[bool, str]:
    if verdict is None or not is_open_intent(intent):
        return False, ""
    if isinstance(verdict, OpenDataVerdict):
        v = verdict.verdict
        reasons = verdict.reasons
    else:
        v = verdict.get("verdict")
        reasons = verdict.get("reasons") or []
    if v != "block":
        return False, ""
    reason_txt = ",".join(reasons) if reasons else "unknown"
    return True, f"data_gate block: {reason_txt}"
