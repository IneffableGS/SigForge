"""Production Alpha Signal Pipeline - Phase A: signal production core.

Converts a REAL factor panel into a ``ProductionAlphaSignal`` with full
provenance (symbol / horizon / factor_ids / config_fingerprint /
data_provenance). Fail-closed semantics:

- no usable factor data        -> no signal (reasons returned)
- no verifiable edge           -> ``expected_edge_bps=None`` (NEVER invented;
  research metrics such as IC/confidence are never masqueraded as edge)
- no real IC/OOS evidence      -> no S27 closure receipt

Reuses S26 (AlphaGenerationRegistry), S27 (FactorHypothesisSignalClosureRegistry)
and S28 (realtime alpha evidence) - no new governance registries.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Literal

# Composite weights mirror ``orderbook_alpha._FACTOR_WEIGHTS`` for the static
# orderbook factor set (sums to 1.0). Timeseries factors are carried in the
# provenance and factor_ids but are not part of the composite unless explicit
# weights are supplied.
_ORDERBOOK_STATIC_WEIGHTS: dict[str, float] = {
    "ob_imbalance": 0.30,
    "ob_microprice_dev": 0.25,
    "ob_spread_bps": 0.15,
    "ob_depth_slope": 0.15,
    "ob_tob_concentration": 0.15,
}

_BIAS_THRESHOLD = 0.10
_MICROPRICE_CLAMP_BPS = 50.0


def build_alpha_ref(
    *,
    hypothesis_id: str,
    symbol: str,
    horizon: int,
    config_fingerprint: str,
) -> str:
    """Deterministic alpha_ref for a production signal.

    Derived from hypothesis + symbol + horizon + config fingerprint so the SAME
    ref can be registered in the H1 lifecycle registry by humans. The symbol is
    sanitized so the ref is filesystem/log friendly.
    """
    raw = f"{hypothesis_id}|{symbol}|{horizon}|{config_fingerprint}"
    fp = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    safe_symbol = symbol.replace("/", "_")
    return f"ob_{hypothesis_id}_{safe_symbol}_{horizon}_{fp}"


def _usable_factors(factors: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for fid, value in factors.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            out[fid] = float(value)
    return out


@dataclass(frozen=True)
class ProductionAlphaSignal:
    """A governed, provenance-bearing alpha signal produced from real data."""

    alpha_ref: str
    symbol: str
    horizon: int
    bias: Literal["long", "short", "neutral"] | None
    confidence: float | None
    composite_score: float | None
    expected_edge_bps: float | None
    factors: dict[str, float]
    factor_ids: tuple[str, ...]
    config_fingerprint: str
    hypothesis_id: str
    model_id: str
    data_provenance: dict[str, Any]
    evidence_fingerprints: dict[str, str]
    produced_at: str
    source: str = "orderbook"

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "symbol": self.symbol,
            "horizon": int(self.horizon),
            "bias": self.bias,
            "confidence": self.confidence,
            "composite_score": self.composite_score,
            "expected_edge_bps": self.expected_edge_bps,
            "factors": dict(self.factors),
            "factor_ids": list(self.factor_ids),
            "config_fingerprint": self.config_fingerprint,
            "hypothesis_id": self.hypothesis_id,
            "model_id": self.model_id,
            "data_provenance": dict(self.data_provenance),
            "evidence_fingerprints": dict(self.evidence_fingerprints),
            "produced_at": self.produced_at,
            "source": self.source,
        }

    def to_alpha_signal(self):
        from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal

        return AlphaSignal(
            alpha_ref=self.alpha_ref,
            provider_id=self.source,
            strategy_id=self.hypothesis_id,
            symbol=self.symbol,
            horizon=int(self.horizon),
            timestamp=self.produced_at,
            direction=self.bias,
            confidence=self.confidence,
            predicted_edge_bps=None,
            factors=dict(self.factors),
            factor_ids=tuple(self.factor_ids),
            data_provenance=dict(self.data_provenance),
            produced_at=self.produced_at,
            hypothesis_id=self.hypothesis_id,
            model_id=self.model_id,
        )


def _composite_score(
    factors: dict[str, float],
    weights: dict[str, float],
) -> float | None:
    usable = {fid: w for fid, w in weights.items() if fid in factors}
    total = sum(usable.values())
    if not usable or total <= 0:
        return None
    return sum(factors[fid] * w for fid, w in usable.items()) / total


def _directional(
    factors: dict[str, float],
) -> tuple[Literal["long", "short", "neutral"] | None, float | None]:
    imbalance = factors.get("ob_imbalance")
    microprice = factors.get("ob_microprice_dev")
    if imbalance is None and microprice is None:
        return None, None
    imb = 0.0 if imbalance is None else float(imbalance)
    micro_norm = (
        0.0
        if microprice is None
        else max(-1.0, min(1.0, float(microprice) / _MICROPRICE_CLAMP_BPS))
    )
    directional = 0.6 * imb + 0.4 * micro_norm
    if directional > _BIAS_THRESHOLD:
        return "long", directional
    if directional < -_BIAS_THRESHOLD:
        return "short", directional
    return "neutral", directional


def _confidence(
    directional: float | None,
    factors: dict[str, float],
) -> float | None:
    if directional is None:
        return None
    spread = factors.get("ob_spread_bps", 0.0)
    spread_quality = max(0.1, min(1.0, 1.0 + float(spread) / 100.0))
    return min(1.0, abs(directional) * spread_quality * 2.0)


def produce_alpha_signal(
    factors: dict[str, Any],
    *,
    symbol: str,
    horizon: int,
    config_fingerprint: str,
    hypothesis_id: str,
    model_id: str = "",
    factor_ids: list[str] | tuple[str, ...] | None = None,
    weights: dict[str, float] | None = None,
    data_provenance: dict[str, Any] | None = None,
    min_factors: int = 1,
    expected_edge_bps: float | None = None,
) -> tuple[ProductionAlphaSignal | None, tuple[str, ...]]:
    """Build a ProductionAlphaSignal from real factor values (fail-closed).

    ``expected_edge_bps`` is a PASS-THROUGH of a certified measured edge
    (P0-A ``resolve_measured_edge``). Default None keeps the invariant that
    no edge is ever invented here; callers must prove provenance before
    supplying a value.
    """
    usable = _usable_factors(factors)
    if len(usable) < max(1, min_factors):
        return None, ("no usable factor data (fail-closed)",)
    ids = (
        tuple(sorted(set(factor_ids) & set(usable)))
        if factor_ids
        else tuple(sorted(usable))
    )
    if not ids:
        return None, ("no factor ids resolve to usable values (fail-closed)",)
    weights = _ORDERBOOK_STATIC_WEIGHTS if weights is None else weights
    composite = _composite_score(usable, weights)
    bias, directional = _directional(usable)
    confidence = _confidence(directional, usable)
    if composite is None and bias is None:
        return None, ("no scorable factors for composite or direction (fail-closed)",)
    signal = ProductionAlphaSignal(
        alpha_ref=build_alpha_ref(
            hypothesis_id=hypothesis_id,
            symbol=symbol,
            horizon=horizon,
            config_fingerprint=config_fingerprint,
        ),
        symbol=symbol,
        horizon=int(horizon),
        bias=bias,
        confidence=confidence,
        composite_score=composite,
        expected_edge_bps=expected_edge_bps,
        factors=dict(usable),
        factor_ids=ids,
        config_fingerprint=config_fingerprint,
        hypothesis_id=hypothesis_id,
        model_id=model_id,
        data_provenance=dict(data_provenance or {}),
        evidence_fingerprints={},
        produced_at=datetime.now(timezone.utc).isoformat(),
    )
    return signal, ()


def record_generation_run(
    generation_registry: Any,
    signal: ProductionAlphaSignal,
    *,
    generator: str,
    operator: str,
) -> Any:
    """Record the REAL production run in the S26 generation ledger."""
    from sigforge.layer7_evolution.alpha.generation import build_alpha_generation_run

    run = build_alpha_generation_run(
        generator=generator,
        config_fingerprint=signal.config_fingerprint,
        symbol=signal.symbol,
        horizon=signal.horizon,
        factor_ids=list(signal.factor_ids),
        signal_count=1,
        drafts=[signal.alpha_ref],
        data_provenance=signal.data_provenance,
        registered_by=operator,
    )
    return generation_registry.record_run(run=run)


def maybe_record_closure(
    closure_registry: Any,
    signal: ProductionAlphaSignal,
    *,
    ic_envelope_fp: str,
    hypothesis_exists: Callable[[str], bool],
    operator: str,
) -> Any | None:
    """Record an S27 closure ONLY when real IC/OOS evidence exists."""
    if not ic_envelope_fp:
        return None
    from sigforge.layer7_evolution.alpha.factor_closure import (
        build_factor_hypothesis_closure,
    )

    factor_id = signal.factor_ids[0] if signal.factor_ids else ""
    closure = build_factor_hypothesis_closure(
        factor_id=factor_id,
        ic_envelope_fp=ic_envelope_fp,
        hypothesis_id=signal.hypothesis_id,
        signal_spec=signal.alpha_ref,
        model_id=signal.model_id,
        registered_by=operator,
    )
    return closure_registry.record_closure(
        closure=closure,
        hypothesis_exists=hypothesis_exists,
    )


@dataclass(frozen=True)
class ProductionSignalResult:
    signal: ProductionAlphaSignal | None
    reasons: tuple[str, ...] = ()
    generation_run: Any | None = None
    closure: Any | None = None
    evidence: Any | None = None
    evidence_fingerprint: str | None = None


class ProductionSignalProducer:
    """End-to-end Phase A producer: panel -> signal -> S26/S27 recording."""

    def __init__(
        self,
        *,
        factor_store: Any,
        generation_registry: Any,
        closure_registry: Any,
        generator: str = "orderbook_v1",
        hypothesis_id: str = "ob_alpha_v1",
        weights: dict[str, float] | None = None,
        hypothesis_exists: Callable[[str], bool] | None = None,
    ) -> None:
        self._factor_store = factor_store
        self._generation_registry = generation_registry
        self._closure_registry = closure_registry
        self._generator = generator
        self._hypothesis_id = hypothesis_id
        self._weights = weights
        self._hypothesis_exists = hypothesis_exists or (lambda _hid: False)

    def produce(
        self,
        *,
        symbol: str,
        horizon: int,
        exchange: str,
        config_fingerprint: str,
        model_id: str = "",
        operator: str = "ops",
        min_factors: int = 1,
        expected_edge_bps: float | None = None,
    ) -> ProductionSignalResult:
        ts, panel = self._factor_store.load_latest_panel(exchange=exchange)
        if ts is None:
            return ProductionSignalResult(None, ("no factor panel (fail-closed)",))
        factors = panel.get(symbol)
        if not factors:
            return ProductionSignalResult(
                None,
                (f"no factor panel for symbol {symbol} (fail-closed)",),
            )
        provenance = {
            "exchange": exchange,
            "as_of_ts": ts,
            "factor_ids": sorted(factors),
            "store": str(self._factor_store.path),
            "source": "factor_panel_store",
        }
        signal, reasons = produce_alpha_signal(
            factors,
            symbol=symbol,
            horizon=horizon,
            config_fingerprint=config_fingerprint,
            hypothesis_id=self._hypothesis_id,
            model_id=model_id,
            weights=self._weights,
            data_provenance=provenance,
            min_factors=min_factors,
            expected_edge_bps=expected_edge_bps,
        )
        if signal is None:
            return ProductionSignalResult(None, reasons)
        run = record_generation_run(
            self._generation_registry,
            signal,
            generator=self._generator,
            operator=operator,
        )
        return ProductionSignalResult(signal=signal, generation_run=run)
