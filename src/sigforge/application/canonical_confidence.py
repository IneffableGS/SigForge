"""Canonical StrategyDecision confidence producer (VS-01).

Semantic owner: Strategy Decision plane (HG-D-1 Q1=B: "该 StrategyDecision 对
当前策略决策本身的 canonical confidence"). This module consumes Research
statistics as *measurement* only; it never binds any same-name field
(Prediction.confidence / Research.confidence / Signal.confidence) and it
never reads ExecutionTruth / EconomicSample / Binance fills.

Formula ``vs01-confidence-v1`` (deterministic, bounded, explainable;
calibration explicitly deferred by the VS-01 mandate):

    strength      = ci_low_bps / 22
    sample_factor = min(sample_count, 50) / 50
    raw           = 0.5 + 0.5 * strength * sample_factor
    confidence    = clamp(raw, 0.05, 0.95)

``22`` and ``50`` are *scale references* reused from the already-approved
bars (``PRODUCTION_MIN_EDGE_BPS = 22.0``,
``layer7_evolution/alpha/production_contract.py:3``; certification
``n >= 50``, ``research_certification.py:122``). Reusing them as a
measurement scale neither redefines, relaxes nor re-derives any
certification criterion. Quality gating stays where it belongs:
Certification / Authority planes, never inside this mapping.

Fail-closed: any missing / non-finite input raises instead of defaulting.
This module contains no silent-default path by construction.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

CANONICAL_CONFIDENCE_VERSION = "vs01-confidence-v1"
CONFIDENCE_OWNER = "StrategyDecision"

CONFIDENCE_MIN = Decimal("0.05")
CONFIDENCE_MAX = Decimal("0.95")

_CERT_BAR_BPS = Decimal("22")
_CERT_N = Decimal(50)


class CanonicalConfidenceError(RuntimeError):
    """Canonical confidence cannot be produced from the given source."""


@dataclass(frozen=True)
class ConfidenceSource:
    """Required Research-statistic inputs. All three must be present."""

    net_edge_bps: Any
    ci_low_bps: Any
    sample_count: Any


def _to_decimal(value: Any, *, field: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise CanonicalConfidenceError(f"CONFIDENCE_SOURCE_MISSING:{field}")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, ArithmeticError) as exc:
        raise CanonicalConfidenceError(
            f"CONFIDENCE_SOURCE_INVALID:{field}"
        ) from exc
    if not result.is_finite():
        raise CanonicalConfidenceError(f"CONFIDENCE_SOURCE_NON_FINITE:{field}")
    return result


def produce_canonical_confidence(source: ConfidenceSource) -> Decimal:
    """Map certified Research statistics to a Decision-Plane confidence."""
    if not isinstance(source, ConfidenceSource):
        raise CanonicalConfidenceError("CONFIDENCE_SOURCE_INVALID")
    _to_decimal(source.net_edge_bps, field="net_edge_bps")
    ci_low = _to_decimal(source.ci_low_bps, field="ci_low_bps")
    count_raw = source.sample_count
    if count_raw is None or isinstance(count_raw, bool):
        raise CanonicalConfidenceError("CONFIDENCE_SOURCE_MISSING:sample_count")
    try:
        count = int(count_raw)
    except (ValueError, TypeError) as exc:
        raise CanonicalConfidenceError(
            "CONFIDENCE_SOURCE_INVALID:sample_count"
        ) from exc
    if isinstance(count_raw, float) or count < 1:
        raise CanonicalConfidenceError("CONFIDENCE_SOURCE_INVALID:sample_count")

    strength = ci_low / _CERT_BAR_BPS
    sample_factor = min(Decimal(count), _CERT_N) / _CERT_N
    raw = Decimal("0.5") + Decimal("0.5") * strength * sample_factor
    bounded = max(CONFIDENCE_MIN, min(CONFIDENCE_MAX, raw))
    return bounded.quantize(Decimal("0.0001"))


def confidence_provenance(
    source: ConfidenceSource, *, value: Decimal
) -> dict[str, Any]:
    """Traceable record of how one confidence value was derived."""
    return {
        "producer": "sigforge.application.canonical_confidence",
        "version": CANONICAL_CONFIDENCE_VERSION,
        "owner": CONFIDENCE_OWNER,
        "formula": "0.5 + 0.5 * (ci_low_bps / 22) * min(sample_count, 50) / 50",
        "scale_refs": {"cert_bar_bps": "22", "cert_n": "50"},
        "inputs": {
            "net_edge_bps": str(source.net_edge_bps),
            "ci_low_bps": str(source.ci_low_bps),
            "sample_count": str(source.sample_count),
        },
        "value": str(value),
    }

