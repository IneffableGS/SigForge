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
    btc_macro_symbols: frozenset[str] = frozenset({"BTC/USDT"})


def load_event_shock_config(config_dir: str = "config") -> EventShockConfig:
    """Config-file override (sigforge_event_shock) with code defaults."""
    try:
        from sigforge.core.config.center import ConfigCenter

        raw = ConfigCenter(config_dir).load("sigforge_event_shock")
    except Exception:  # noqa: BLE001 - absent config -> defaults
        return EventShockConfig()
    if not isinstance(raw, dict):
        return EventShockConfig()
    known: dict[str, Any] = {}
    for k, v in raw.items():
        if k not in EventShockConfig.__dataclass_fields__:
            continue
        if k == "btc_macro_symbols" and isinstance(v, list):
            known[k] = frozenset(str(x) for x in v)
        elif isinstance(v, (int, float, bool)):
            known[k] = v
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
    applies_to_target: bool = True
    formula_version: str = "event_shock_v1.0"
    reference_price: float | None = None
    volatility: float | None = None
    impact_proxy: float | None = None
    decay_half_life_h: float | None = None
    decay_factor: float = 1.0
    novelty_factor: float = 1.0
    age_hours: float | None = None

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
            "applies_to_target": self.applies_to_target,
            "formula_version": self.formula_version,
            "reference_price": self.reference_price,
            "volatility": self.volatility,
            "impact_proxy": self.impact_proxy,
            "decay_half_life_h": self.decay_half_life_h,
            "decay_factor": self.decay_factor,
            "novelty_factor": self.novelty_factor,
            "age_hours": self.age_hours,
        }


def _impact_inputs(snapshot: MarketSnapshot) -> tuple[float, float, float]:
    """(volatility, reference_price, impact_proxy) -- Phase-0 impact proxy."""
    if not snapshot.ohlcv:
        return 0.0, 0.0, 1.0
    ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
    vol = float(ind.get("volatility") or 0.0)
    price = float(snapshot.ohlcv[-1].close)
    proxy = max(1.0, vol / _VOL_THRESHOLD) if _VOL_THRESHOLD > 0 else 1.0
    return vol, price, proxy


def _decay_inputs(
    snapshot: MarketSnapshot,
    coverage: str,
    cfg: EventShockConfig,
) -> tuple[float, float, float | None]:
    """(decay_factor, half_life_h, age_hours)."""
    items = snapshot.news or []
    ts_list = [it.published_at for it in items if it.published_at is not None]
    half_life = (
        cfg.decay_half_life_per_asset_h
        if coverage == "per_asset"
        else cfg.decay_half_life_global_macro_h
    )
    if not ts_list:
        return 1.0, half_life, None
    newest = max(ts_list)
    dt_h = max(0.0, (datetime.now(timezone.utc) - newest).total_seconds() / 3600.0)
    decay = math.exp(-dt_h / half_life) if half_life > 0 else 1.0
    return decay, half_life, dt_h


def evaluate_event_shock(
    snapshot: MarketSnapshot,
    *,
    config: EventShockConfig | None = None,
    live: bool = True,
    target_symbol: str | None = None,
) -> EventShockVerdict:
    cfg = config or load_event_shock_config()
    ts = datetime.now(timezone.utc).isoformat()
    meta = snapshot.metadata or {}
    ni = meta.get("news_intelligence") or {}
    source_available = bool(ni.get("news_available", False))
    urgency = float(ni.get("urgency") or 0.0)
    engine = str(ni.get("engine") or "keyword")
    news_signal = float(ni.get("news_signal") or 0.0)
    target = target_symbol or snapshot.symbol

    evidence = tuple(
        it.url or it.title
        for it in (snapshot.news or [])
        if (it.url or it.title)
    )[:5]
    coverage = _resolve_coverage_scope(snapshot)
    applies = _coverage_applies(coverage, target, cfg)
    severity = max(0.0, min(1.0, urgency))
    volatility, ref_price, impact_proxy = _impact_inputs(snapshot)
    impact = severity * impact_proxy
    decay, half_life_h, age_hours = _decay_inputs(snapshot, coverage, cfg)
    novelty_factor = 1.0  # scheduled-event novelty tagging is a later calibration

    if not applies:
        return EventShockVerdict(
            symbol=snapshot.symbol,
            ts=ts,
            tier="none",
            blocked_directions=frozenset(),
            block_all_opens=False,
            size_mult=1.0,
            confidence_cap=None,
            effective_severity=severity * decay * novelty_factor,
            severity=severity,
            confidence=_confidence(engine, cfg),
            direction="unknown",
            novelty=novelty_factor,
            market_impact=impact,
            coverage_scope=coverage,
            evidence=evidence,
            source_available=source_available,
            requires_news=True,
            reason="coverage_out_of_scope",
            applies_to_target=False,
            formula_version="event_shock_v1.0",
            reference_price=ref_price,
            volatility=volatility,
            impact_proxy=impact_proxy,
            decay_half_life_h=half_life_h,
            decay_factor=decay,
            novelty_factor=novelty_factor,
            age_hours=age_hours,
        )

    def _base(
        *,
        tier: str,
        direction: str,
        reason: str,
        s_eff: float,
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
            effective_severity=s_eff,
            severity=severity,
            confidence=_confidence(engine, cfg),
            direction=direction,
            novelty=novelty_factor,
            market_impact=impact,
            coverage_scope=coverage,
            evidence=evidence,
            source_available=source_ok,
            requires_news=True,
            reason=reason,
            applies_to_target=True,
            formula_version="event_shock_v1.0",
            reference_price=ref_price,
            volatility=volatility,
            impact_proxy=impact_proxy,
            decay_half_life_h=half_life_h,
            decay_factor=decay,
            novelty_factor=novelty_factor,
            age_hours=age_hours,
        )

    if not source_available:
        if cfg.live_fail_closed_on_missing_news and live:
            return _base(
                tier="major",
                direction="unknown",
                reason="missing_evidence",
                s_eff=severity,
                conf_cap=cfg.conf_cap_major,
                block_all=True,
                source_ok=False,
            )
        return _base(
            tier="none",
            direction="unknown",
            reason="news_unavailable_degraded",
            s_eff=severity,
            source_ok=False,
        )

    direction = "long" if news_signal >= 0.1 else ("short" if news_signal <= -0.1 else "unknown")
    confidence = _confidence(engine, cfg)
    s_eff = severity * decay * novelty_factor

    if s_eff < cfg.severity_medium or confidence < cfg.confidence_medium or impact < cfg.impact_medium:
        return _base(tier="none", direction=direction, reason="ordinary_news", s_eff=s_eff)
    if s_eff < cfg.severity_major or confidence < cfg.confidence_major or impact < cfg.impact_major:
        return _base(
            tier="medium",
            direction=direction,
            reason="medium_event",
            s_eff=s_eff,
            size_mult=cfg.size_mult_medium,
            conf_cap=cfg.conf_cap_medium,
        )
    # major
    if direction == "unknown":
        return _base(
            tier="major",
            direction=direction,
            reason="major_unknown_direction",
            s_eff=s_eff,
            conf_cap=cfg.conf_cap_major,
            block_all=True,
        )
    blocked = frozenset({"long"} if direction == "short" else {"short"})
    return _base(
        tier="major",
        direction=direction,
        reason=f"major_directional_{direction}",
        s_eff=s_eff,
        size_mult=cfg.size_mult_major_same_side,
        blocked=blocked,
    )


def _resolve_coverage_scope(snapshot: MarketSnapshot) -> str:
    """Coverage scope from the dominant event item's coverage_hint.

    Absent hints default to ``global_macro`` (current production behavior);
    per-asset tagging is additive via ``NewsItem.coverage_hint``.
    """

    for item in snapshot.news or []:
        hint = (getattr(item, "coverage_hint", "") or "").strip()
        if hint:
            return hint
    return "global_macro"


def _coverage_applies(
    scope: str,
    target: str,
    cfg: EventShockConfig,
) -> bool:
    if scope.startswith("per_asset"):
        asset = scope.split(":", 1)[1] if ":" in scope else ""
        return bool(asset) and asset == target
    if scope == "btc_macro":
        return target in cfg.btc_macro_symbols
    return True  # global_macro (and any unknown scope treated as global)


def _confidence(engine: str, cfg: EventShockConfig) -> float:
    if engine == "llm":
        return 0.9
    if engine == "keyword+llm":
        return 0.75
    return min(cfg.keyword_conf_cap, 0.5)
