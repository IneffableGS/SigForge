"""EventShock contract -- directional major-event detection with tiered
veto / sizing effects.

NOT a rename of the old regime ``event_risk``: this contract is
direction-aware, evidence-attributable, coverage-scoped, and its
severity/confidence/impact dimensions are independently thresholded.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts

_VOL_THRESHOLD = 0.035


@dataclass(frozen=True)
class EventShockConfig:
    severity_medium: float = 0.4
    severity_major: float = 0.7
    confidence_medium: float = 0.5
    confidence_major: float = 0.8
    impact_medium: float = 0.5
    impact_major: float = 1.5
    keyword_conf_cap: float = 0.5
    size_mult_medium: float = 0.5
    size_mult_major_same_side: float = 0.75
    conf_cap_medium: float = 0.6
    conf_cap_major: float = 0.5
    decay_half_life_per_asset_h: float = 4.0
    decay_half_life_global_macro_h: float = 12.0
    novelty_scheduled_factor: float = 0.5
    live_fail_closed_on_missing_news: bool = True


def load_event_shock_config(config_dir: str = "config") -> EventShockConfig:
    """Config-file override (sigforge_event_shock) with code defaults."""
    try:
        from sigforge.core.config.center import ConfigCenter

        raw = ConfigCenter(config_dir).load("sigforge_event_shock")
    except Exception:  # noqa: BLE001 - absent config -> defaults
        return EventShockConfig()
    if not isinstance(raw, dict):
        return EventShockConfig()
    known = {
        k: v
        for k, v in raw.items()
        if k in EventShockConfig.__dataclass_fields__ and isinstance(v, (int, float, bool))
    }
    return EventShockConfig(**known)


@dataclass(frozen=True)
class EventShockVerdict:
    symbol: str
    ts: str
    version: str = "event_shock_v1"
    tier: str = "none"
    blocked_directions: frozenset[str] = field(default_factory=frozenset)
    block_all_opens: bool = False
    size_mult: float = 1.0
    confidence_cap: float | None = None
    effective_severity: float = 0.0
    severity: float = 0.0
    confidence: float = 0.0
    direction: str = "unknown"
    novelty: float = 1.0
    market_impact: float = 0.0
    coverage_scope: str = "global_macro"
    evidence: tuple[str, ...] = ()
    source_available: bool = True
    requires_news: bool = True
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "ts": self.ts,
            "version": self.version,
            "tier": self.tier,
            "blocked_directions": sorted(self.blocked_directions),
            "block_all_opens": self.block_all_opens,
            "size_mult": self.size_mult,
            "confidence_cap": self.confidence_cap,
            "effective_severity": self.effective_severity,
            "severity": self.severity,
            "confidence": self.confidence,
            "direction": self.direction,
            "novelty": self.novelty,
            "market_impact": self.market_impact,
            "coverage_scope": self.coverage_scope,
            "evidence": list(self.evidence),
            "source_available": self.source_available,
            "requires_news": self.requires_news,
            "reason": self.reason,
        }


def _vol_ratio(snapshot: MarketSnapshot) -> float:
    """Phase-0 impact proxy: severity x max(1, vol/vol_threshold)."""
    if not snapshot.ohlcv:
        return 1.0
    ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
    vol = float(ind.get("volatility") or 0.0)
    return max(1.0, vol / _VOL_THRESHOLD) if _VOL_THRESHOLD > 0 else 1.0


def _decay_factor(snapshot: MarketSnapshot, coverage: str, cfg: EventShockConfig) -> float:
    items = snapshot.news or []
    ts_list = [it.published_at for it in items if it.published_at is not None]
    if not ts_list:
        return 1.0
    newest = max(ts_list)
    dt_h = max(0.0, (datetime.now(timezone.utc) - newest).total_seconds() / 3600.0)
    half_life = (
        cfg.decay_half_life_per_asset_h
        if coverage == "per_asset"
        else cfg.decay_half_life_global_macro_h
    )
    return math.exp(-dt_h / half_life) if half_life > 0 else 1.0


def evaluate_event_shock(
    snapshot: MarketSnapshot,
    *,
    config: EventShockConfig | None = None,
    live: bool = True,
) -> EventShockVerdict:
    cfg = config or load_event_shock_config()
    ts = datetime.now(timezone.utc).isoformat()
    meta = snapshot.metadata or {}
    ni = meta.get("news_intelligence") or {}
    source_available = bool(ni.get("news_available", False))
    urgency = float(ni.get("urgency") or 0.0)
    engine = str(ni.get("engine") or "keyword")
    news_signal = float(ni.get("news_signal") or 0.0)

    evidence = tuple(
        it.url or it.title
        for it in (snapshot.news or [])
        if (it.url or it.title)
    )[:5]
    coverage = "global_macro"
    severity = max(0.0, min(1.0, urgency))
    impact = severity * _vol_ratio(snapshot)

    def _base(
        *,
        tier: str,
        direction: str,
        reason: str,
        size_mult: float = 1.0,
        conf_cap: float | None = None,
        block_all: bool = False,
        blocked: frozenset[str] = frozenset(),
        source_ok: bool = True,
    ) -> EventShockVerdict:
        return EventShockVerdict(
            symbol=snapshot.symbol,
            ts=ts,
            tier=tier,
            blocked_directions=blocked,
            block_all_opens=block_all,
            size_mult=size_mult,
            confidence_cap=conf_cap,
            effective_severity=severity,
            severity=severity,
            confidence=_confidence(engine, cfg),
            direction=direction,
            novelty=1.0,
            market_impact=impact,
            coverage_scope=coverage,
            evidence=evidence,
            source_available=source_ok,
            requires_news=True,
            reason=reason,
        )

    if not source_available:
        if cfg.live_fail_closed_on_missing_news and live:
            return _base(
                tier="major",
                direction="unknown",
                reason="missing_evidence",
                conf_cap=cfg.conf_cap_major,
                block_all=True,
                source_ok=False,
            )
        return _base(
            tier="none",
            direction="unknown",
            reason="news_unavailable_degraded",
            source_ok=False,
        )

    direction = "long" if news_signal >= 0.1 else ("short" if news_signal <= -0.1 else "unknown")
    confidence = _confidence(engine, cfg)
    decay = _decay_factor(snapshot, coverage, cfg)
    s_eff = severity * decay  # novelty factor default 1.0 (scheduled tagging deferred)

    if s_eff < cfg.severity_medium or confidence < cfg.confidence_medium or impact < cfg.impact_medium:
        return _base(tier="none", direction=direction, reason="ordinary_news")
    if s_eff < cfg.severity_major or confidence < cfg.confidence_major or impact < cfg.impact_major:
        return _base(
            tier="medium",
            direction=direction,
            reason="medium_event",
            size_mult=cfg.size_mult_medium,
            conf_cap=cfg.conf_cap_medium,
        )
    # major
    if direction == "unknown":
        return _base(
            tier="major",
            direction=direction,
            reason="major_unknown_direction",
            conf_cap=cfg.conf_cap_major,
            block_all=True,
        )
    blocked = frozenset({"long"} if direction == "short" else {"short"})
    return _base(
        tier="major",
        direction=direction,
        reason=f"major_directional_{direction}",
        size_mult=cfg.size_mult_major_same_side,
        blocked=blocked,
    )


def _confidence(engine: str, cfg: EventShockConfig) -> float:
    if engine == "llm":
        return 0.9
    if engine == "keyword+llm":
        return 0.75
    return min(cfg.keyword_conf_cap, 0.5)
