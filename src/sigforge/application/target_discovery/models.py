"""Data structures, constants, and evidence serialization for the Research Target Council.

Strictly separates *research candidate discovery* (identifying active, liquid, backtest-worthy
perpetuals and recommending suitable strategy archetypes) from live order execution or
trade intent emission. Every run freezes point-in-time evidence and enforces fail-closed
gating rules.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SCORER_VERSION = "target-council/1"
MAX_SCAN_LIMIT = 60
DEFAULT_SCAN_LIMIT = 30
DEFAULT_FINALIST_LIMIT = 6
MAX_FINALIST_LIMIT = 8
DEFAULT_MIN_QUOTE_VOL_24H = 15_000_000.0
DEFAULT_MAX_SPREAD_BPS = 15.0
DEFAULT_MIN_TOP10_DEPTH_USDT = 25_000.0
MIN_HOURLY_BARS = 60
MAX_LATEST_BAR_LAG_SEC = 7200

SEAT_IDS = (
    "catalyst",
    "structure",
    "derivatives",
    "onchain_whale",
    "feasibility",
    "risk_critique",
)

SEAT_META: dict[str, dict[str, Any]] = {
    "catalyst": {
        "name": "市场热点与催化席位",
        "domain": "catalyst",
        "base_weight": 0.15,
    },
    "structure": {
        "name": "多周期技术结构席位",
        "domain": "structure",
        "base_weight": 0.20,
    },
    "derivatives": {
        "name": "衍生品与资金流席位",
        "domain": "derivatives",
        "base_weight": 0.20,
    },
    "onchain_whale": {
        "name": "链上数据与鲸鱼行为席位",
        "domain": "onchain_whale",
        "base_weight": 0.15,
    },
    "feasibility": {
        "name": "流动性与回测可行性席位",
        "domain": "feasibility",
        "base_weight": 0.15,
    },
    "risk_critique": {
        "name": "风险识别与反向论证席位",
        "domain": "risk",
        "base_weight": 0.15,
    },
}

SELECTION_BIAS_WARNING = (
    "该标的由当前时点的全市场异动与结构评估选出；若直接回测入选前近期历史区间，"
    "天然存在入选前瞻偏差（Selection Bias）。历史回测仅作策略规则与微观结构适配诊断，"
    "正式检验需使用独立样本区间或入选后前瞻窗口并通过一次性保留样本核验（Holdout Verification）。"
)


@dataclass(frozen=True)
class EvidenceItem:
    """Atomic verifiable observation frozen inside a candidate's snapshot."""

    evidence_id: str
    domain: str
    label: str
    summary: str
    source: str
    fetched_at_utc: str
    lag_sec: float | None = None
    value: Any = None
    polarity: str = "neutral"  # "support" | "objection" | "neutral"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SourceProvenance:
    """Freshness and availability record for one contributing source."""

    source: str
    domain: str
    coverage: str  # "FULL" | "PARTIAL" | "STALE" | "UNAVAILABLE"
    fetched_at_utc: str | None = None
    lag_sec: float | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SeatAssessment:
    """Output of a domain-isolated council seat for one finalist symbol."""

    seat_id: str
    name: str
    domain: str
    base_weight: float
    effective_weight: float
    score: float | None
    confidence: float
    coverage: str  # "FULL" | "PARTIAL" | "STALE" | "UNAVAILABLE"
    method: str  # "deterministic" | "deterministic+llm"
    rationale: str
    support_evidence: list[dict[str, Any]] = field(default_factory=list)
    objection_evidence: list[dict[str, Any]] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    cited_evidence_ids: list[str] = field(default_factory=list)
    signals: dict[str, Any] = field(default_factory=dict)
    veto: bool = False
    risk_level: str | None = None  # Risk seat only: LOW | MEDIUM | HIGH | CRITICAL
    fallback_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def empty_rejection(
    *,
    symbol: str,
    base_asset: str,
    quote_volume_24h: float | None,
    last_price: float | None,
    price_change_pct_24h: float | None,
    hotspot_score: float | None,
    codes: list[str],
    reasons: list[str],
) -> dict[str, Any]:
    """Build a standardized Stage-2 rejection row."""
    return {
        "symbol": symbol,
        "base_asset": base_asset,
        "quote_volume_24h": quote_volume_24h,
        "last_price": last_price,
        "price_change_pct_24h": price_change_pct_24h,
        "hotspot_score": round(float(hotspot_score), 2) if hotspot_score is not None else None,
        "rejection_codes": list(codes),
        "rejection_reasons": list(reasons),
    }
