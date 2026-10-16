"""Research-owned expected-economic producer (VS-01).

Semantic owner: Research (STOP-7 Q1=B / Q2-cost: ``expected_*`` are
Historical Research Statistics; HG-C1-1: cost carrier is a Research-owned
artifact, value ``17.0`` bps, source class ``CONSERVATIVE_MODEL``).

This is a pure pass-through map from the Research evidence envelope
(``AlphaEvidence``: gross = OOS mean, cost = ``conservative_tca`` total,
net = mean - cost, CI = net +/- 1.96 se) onto the five
``StrategyDecision`` economic fields. It computes nothing new and it can
only read Research inputs: the ``evidence`` argument is duck-typed on
purpose, so this module has no import edge to ExecutionTruth,
EconomicSample, OMS, fills or any venue adapter (see T6).

``17bps conservative model`` stays a model assumption here: it is carried
as ``cost_bps`` with ``source_class = CONSERVATIVE_MODEL`` and must never
be presented as realized execution truth.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

EXPECTED_ECONOMICS_VERSION = "vs01-expected-economics-v1"
EXPECTED_ECONOMICS_OWNER = "Research"
EXPECTED_COST_SOURCE_CLASS = "CONSERVATIVE_MODEL"

_CONSISTENCY_TOLERANCE_BPS = Decimal("0.01")


class CanonicalEconomicsError(RuntimeError):
    """Expected economics cannot be produced from the given evidence."""


@dataclass(frozen=True)
class ExpectedEconomics:
    expected_gross_edge_bps: Decimal
    expected_cost_bps: Decimal
    expected_net_edge_bps: Decimal
    net_edge_ci_low_bps: Decimal
    net_edge_ci_high_bps: Decimal


def _field(evidence: Any, name: str) -> Any:
    if isinstance(evidence, dict):
        value = evidence.get(name)
    else:
        value = getattr(evidence, name, None)
    if value is None or isinstance(value, bool):
        raise CanonicalEconomicsError(f"EXPECTED_ECONOMICS_MISSING:{name}")
    return value


def _to_decimal(value: Any, *, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, ArithmeticError) as exc:
        raise CanonicalEconomicsError(
            f"EXPECTED_ECONOMICS_INVALID:{field}"
        ) from exc
    if not result.is_finite():
        raise CanonicalEconomicsError(f"EXPECTED_ECONOMICS_NON_FINITE:{field}")
    return result


def _read(evidence: Any, name: str) -> Decimal:
    return _to_decimal(_field(evidence, name), field=name)


def produce_expected_economics(evidence: Any) -> ExpectedEconomics:
    """Carry Research edge statistics onto the decision economic fields."""
    if evidence is None:
        raise CanonicalEconomicsError("EXPECTED_ECONOMICS_MISSING:evidence")
    gross = _read(evidence, "gross_edge_bps")
    cost = _read(evidence, "tca_bps")
    net = _read(evidence, "net_edge_bps")
    ci_low = _read(evidence, "ci_low")
    ci_high = _read(evidence, "ci_high")
    if cost <= 0:
        raise CanonicalEconomicsError("EXPECTED_COST_BASIS_INVALID")
    if ci_low > ci_high:
        raise CanonicalEconomicsError("EXPECTED_CI_INVERTED")
    if abs((gross - cost) - net) > _CONSISTENCY_TOLERANCE_BPS:
        raise CanonicalEconomicsError("EXPECTED_ECONOMICS_INCONSISTENT")
    return ExpectedEconomics(
        expected_gross_edge_bps=gross,
        expected_cost_bps=cost,
        expected_net_edge_bps=net,
        net_edge_ci_low_bps=ci_low,
        net_edge_ci_high_bps=ci_high,
    )


def economics_provenance(evidence: Any, *, value: ExpectedEconomics) -> dict[str, Any]:
    """Traceable record of how one expected-economic set was derived."""
    def text(name: str) -> str:
        raw = evidence.get(name) if isinstance(evidence, dict) else getattr(
            evidence, name, None
        )
        return str(raw)

    return {
        "producer": "sigforge.application.canonical_expected_economics",
        "version": EXPECTED_ECONOMICS_VERSION,
        "owner": EXPECTED_ECONOMICS_OWNER,
        "cost_source_class": EXPECTED_COST_SOURCE_CLASS,
        "inputs": {
            "gross_edge_bps": text("gross_edge_bps"),
            "tca_bps": text("tca_bps"),
            "net_edge_bps": text("net_edge_bps"),
            "ci_low": text("ci_low"),
            "ci_high": text("ci_high"),
        },
        "value": {
            "expected_gross_edge_bps": str(value.expected_gross_edge_bps),
            "expected_cost_bps": str(value.expected_cost_bps),
            "expected_net_edge_bps": str(value.expected_net_edge_bps),
            "net_edge_ci_low_bps": str(value.net_edge_ci_low_bps),
            "net_edge_ci_high_bps": str(value.net_edge_ci_high_bps),
        },
    }
