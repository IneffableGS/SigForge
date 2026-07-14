from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from sigforge.layer1_data.models import MarketSnapshot


class FieldStatus(StrEnum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    STALE = "stale"
    FALLBACK = "fallback"
    MISSING = "missing"
    FETCH_FAILED = "fetch_failed"
    PLACEHOLDER = "placeholder"


_BLOCK_WEIGHTS: dict[str, int] = {
    "ohlcv": 25,
    "orderbook": 15,
    "orderflow": 10,
    "funding": 12,
    "open_interest": 12,
    "social": 6,
    "news": 6,
    "onchain": 8,
    "derivatives": 8,
    "defi": 6,
    "macro": 6,
}

_CORE_WEIGHTS: dict[str, int] = {
    "ohlcv": 40,
    "funding": 25,
    "open_interest": 20,
    "ohlcv_source_tier": 15,
}
_CONTEXT_WEIGHTS: dict[str, int] = {
    "orderbook": 25,
    "orderflow": 20,
    "derivatives": 15,
    "onchain": 15,
    "news": 10,
    "social": 5,
    "defi": 5,
    "macro": 5,
}

_STATUS_SCORES: dict[FieldStatus, int] = {
    FieldStatus.AVAILABLE: 100,
    FieldStatus.PARTIAL: 75,
    FieldStatus.FALLBACK: 65,
    FieldStatus.STALE: 50,
    FieldStatus.MISSING: 35,
    FieldStatus.FETCH_FAILED: 25,
    FieldStatus.PLACEHOLDER: 20,
}


class DataQualityBlock(BaseModel):
    status: FieldStatus
    source: str = ""
    detail: str = ""


class DataQualityReport(BaseModel):
    score: int = Field(ge=0, le=100)
    core_score: int = Field(default=0, ge=0, le=100)
    context_score: int = Field(default=0, ge=0, le=100)
    ohlcv_source_tier_score: int = Field(default=20, ge=0, le=100)
    blocks: dict[str, DataQualityBlock] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def ohlcv_source_tier_score(source: str) -> int:
    normalized = source.lower()
    if not normalized or "static" in normalized:
        return 20
    if "vision" in normalized or ("spot" in normalized and "futures" not in normalized):
        return 45
    if "binance_futures" in normalized or "fapi" in normalized:
        return 100
    if "fallback" in normalized:
        return 45
    if "okx" in normalized or "bybit" in normalized:
        return 75
    return 20


def _is_vision_spot_source(source: str) -> bool:
    normalized = source.lower()
    return "vision" in normalized or ("spot" in normalized and "futures" not in normalized)


def _weighted_score(weights: dict[str, int], scores: dict[str, int]) -> int:
    total_w = 0
    weighted = 0
    for name, w in weights.items():
        total_w += w
        weighted += scores.get(name, 0) * w
    return int(weighted / total_w) if total_w else 0


def _meta(snapshot: MarketSnapshot, key: str) -> dict[str, Any]:
    sources = snapshot.metadata.get("sources") or {}
    return sources.get(key) or {}


def _cached_within_ttl(meta: dict) -> bool:
    """Hub only returns cache_hit when TTL has not expired — not true data staleness."""
    return bool(meta.get("cache_hit"))


def _ohlcv_status(snapshot: MarketSnapshot, meta: dict) -> DataQualityBlock:
    if meta.get("error"):
        return DataQualityBlock(
            status=FieldStatus.FETCH_FAILED,
            source=str(meta.get("source", "")),
            detail=str(meta.get("error")),
        )
    if not snapshot.ohlcv:
        return DataQualityBlock(status=FieldStatus.MISSING)
    if _cached_within_ttl(meta):
        source = str(meta.get("source", "cache"))
        if _is_vision_spot_source(source):
            return DataQualityBlock(
                status=FieldStatus.FALLBACK,
                source=source,
                detail="cached_within_ttl",
            )
        return DataQualityBlock(
            status=FieldStatus.AVAILABLE,
            source=source,
            detail="cached_within_ttl",
        )
    source = str(meta.get("source", ""))
    if "fallback" in source:
        return DataQualityBlock(status=FieldStatus.FALLBACK, source=source)
    if _is_vision_spot_source(source):
        return DataQualityBlock(status=FieldStatus.FALLBACK, source=source)
    return DataQualityBlock(status=FieldStatus.AVAILABLE, source=source or "ohlcv")


def _dict_status(value: Any, meta: dict) -> DataQualityBlock:
    if meta.get("error"):
        return DataQualityBlock(status=FieldStatus.FETCH_FAILED, detail=str(meta.get("error")))
    if meta.get("skipped"):
        return DataQualityBlock(status=FieldStatus.MISSING)
    if value is None:
        return DataQualityBlock(status=FieldStatus.MISSING)
    if isinstance(value, dict):
        status = value.get("status")
        if status == "placeholder":
            return DataQualityBlock(status=FieldStatus.PLACEHOLDER, source=str(value.get("source", "")))
        if status == "fetch_failed":
            return DataQualityBlock(status=FieldStatus.FETCH_FAILED, source=str(value.get("source", "")))
        if status == "partial":
            return DataQualityBlock(status=FieldStatus.PARTIAL, source=str(value.get("source", "")))
    if meta.get("cache_hit"):
        return DataQualityBlock(
            status=FieldStatus.AVAILABLE,
            source=str(meta.get("source", "cache")),
            detail="cached_within_ttl",
        )
    source = str(meta.get("source", ""))
    if "fallback" in source:
        return DataQualityBlock(status=FieldStatus.FALLBACK, source=source)
    return DataQualityBlock(status=FieldStatus.AVAILABLE, source=source or str(value))


def _scalar_status(value: Any, meta: dict, *, placeholder_check: Any = None) -> DataQualityBlock:
    if meta.get("error"):
        return DataQualityBlock(status=FieldStatus.FETCH_FAILED, detail=str(meta.get("error")))
    if meta.get("skipped"):
        return DataQualityBlock(status=FieldStatus.MISSING)
    if placeholder_check is not None:
        if isinstance(placeholder_check, dict) and placeholder_check.get("status") == "placeholder":
            return DataQualityBlock(status=FieldStatus.PLACEHOLDER, source="placeholder")
    if value is None:
        return DataQualityBlock(status=FieldStatus.MISSING)
    if meta.get("cache_hit"):
        return DataQualityBlock(
            status=FieldStatus.AVAILABLE,
            source=str(meta.get("source", "cache")),
            detail="cached_within_ttl",
        )
    return DataQualityBlock(status=FieldStatus.AVAILABLE, source=str(meta.get("source", "")))


def assess_data_quality(snapshot: MarketSnapshot) -> DataQualityReport:
    blocks: dict[str, DataQualityBlock] = {}
    warnings: list[str] = []

    blocks["ohlcv"] = _ohlcv_status(snapshot, _meta(snapshot, "ohlcv"))
    blocks["orderbook"] = _scalar_status(snapshot.orderbook, _meta(snapshot, "orderbook"))
    blocks["orderflow"] = _scalar_status(snapshot.orderflow, _meta(snapshot, "orderflow"))
    blocks["funding"] = _scalar_status(snapshot.funding_rate, _meta(snapshot, "funding"))
    blocks["open_interest"] = _scalar_status(snapshot.open_interest, _meta(snapshot, "open_interest"))
    blocks["social"] = _scalar_status(snapshot.fear_greed_index, _meta(snapshot, "social"))
    blocks["news"] = _scalar_status(
        snapshot.news,
        _meta(snapshot, "news"),
    )
    if snapshot.news and snapshot.news[0].source == "sigforge_fallback":
        blocks["news"] = DataQualityBlock(status=FieldStatus.FALLBACK, source="sigforge_fallback")
    blocks["onchain"] = _dict_status(snapshot.onchain, _meta(snapshot, "onchain"))
    blocks["derivatives"] = _dict_status(snapshot.derivatives, _meta(snapshot, "derivatives"))
    blocks["defi"] = _dict_status(snapshot.defi, _meta(snapshot, "defi"))
    blocks["macro"] = _dict_status(snapshot.macro, _meta(snapshot, "macro"))

    for name, block in blocks.items():
        if block.status in {
            FieldStatus.STALE,
            FieldStatus.FALLBACK,
            FieldStatus.MISSING,
            FieldStatus.FETCH_FAILED,
            FieldStatus.PLACEHOLDER,
        }:
            warnings.append(f"{name}:{block.status.value}")

    ohlcv_source = blocks["ohlcv"].source or str(_meta(snapshot, "ohlcv").get("source", ""))
    tier_score = ohlcv_source_tier_score(ohlcv_source)

    core_block_scores = {
        name: _STATUS_SCORES[blocks[name].status]
        for name in ("ohlcv", "funding", "open_interest")
    }
    core_block_scores["ohlcv_source_tier"] = tier_score
    core_score = _weighted_score(_CORE_WEIGHTS, core_block_scores)

    context_block_scores = {
        name: _STATUS_SCORES[blocks[name].status] for name in _CONTEXT_WEIGHTS
    }
    context_score = _weighted_score(_CONTEXT_WEIGHTS, context_block_scores)

    score = round(0.7 * core_score + 0.3 * context_score)
    return DataQualityReport(
        score=score,
        core_score=core_score,
        context_score=context_score,
        ohlcv_source_tier_score=tier_score,
        blocks=blocks,
        warnings=warnings,
    )
