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
    "ohlcv": 30,
    "funding": 15,
    "open_interest": 15,
    "social": 10,
    "news": 10,
    "onchain": 10,
    "macro": 10,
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
    blocks: dict[str, DataQualityBlock] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def _meta(snapshot: MarketSnapshot, key: str) -> dict[str, Any]:
    sources = snapshot.metadata.get("sources") or {}
    return sources.get(key) or {}


def _ohlcv_status(snapshot: MarketSnapshot, meta: dict) -> DataQualityBlock:
    if meta.get("error"):
        return DataQualityBlock(
            status=FieldStatus.FETCH_FAILED,
            source=str(meta.get("source", "")),
            detail=str(meta.get("error")),
        )
    if not snapshot.ohlcv:
        return DataQualityBlock(status=FieldStatus.MISSING)
    if meta.get("cache_hit"):
        return DataQualityBlock(status=FieldStatus.STALE, source="cache", detail="cached")
    if "fallback" in str(meta.get("source", "")):
        return DataQualityBlock(status=FieldStatus.FALLBACK, source=str(meta.get("source", "")))
    return DataQualityBlock(status=FieldStatus.AVAILABLE, source=str(meta.get("source", "ohlcv")))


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
        return DataQualityBlock(status=FieldStatus.STALE, source="cache")
    return DataQualityBlock(status=FieldStatus.AVAILABLE, source=str(meta.get("source", "")))


def assess_data_quality(snapshot: MarketSnapshot) -> DataQualityReport:
    blocks: dict[str, DataQualityBlock] = {}
    warnings: list[str] = []

    blocks["ohlcv"] = _ohlcv_status(snapshot, _meta(snapshot, "ohlcv"))
    blocks["funding"] = _scalar_status(snapshot.funding_rate, _meta(snapshot, "funding"))
    blocks["open_interest"] = _scalar_status(snapshot.open_interest, _meta(snapshot, "open_interest"))
    blocks["social"] = _scalar_status(snapshot.fear_greed_index, _meta(snapshot, "social"))
    blocks["news"] = _scalar_status(
        snapshot.news,
        _meta(snapshot, "news"),
    )
    if snapshot.news and snapshot.news[0].source == "sigforge_fallback":
        blocks["news"] = DataQualityBlock(status=FieldStatus.FALLBACK, source="sigforge_fallback")
    blocks["onchain"] = _scalar_status(
        snapshot.onchain,
        _meta(snapshot, "onchain"),
        placeholder_check=snapshot.onchain,
    )
    blocks["macro"] = _scalar_status(
        snapshot.macro,
        _meta(snapshot, "macro"),
        placeholder_check=snapshot.macro,
    )

    total_w = 0
    weighted = 0
    for name, block in blocks.items():
        w = _BLOCK_WEIGHTS.get(name, 5)
        total_w += w
        weighted += _STATUS_SCORES[block.status] * w
        if block.status in {
            FieldStatus.STALE,
            FieldStatus.FALLBACK,
            FieldStatus.MISSING,
            FieldStatus.FETCH_FAILED,
            FieldStatus.PLACEHOLDER,
        }:
            warnings.append(f"{name}:{block.status.value}")

    score = int(weighted / total_w) if total_w else 0
    return DataQualityReport(score=score, blocks=blocks, warnings=warnings)
