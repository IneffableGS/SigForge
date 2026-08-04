# src/sigforge/layer7_evolution/alpha/measure.py
"""Generic IC measurement bridge (ADR-EP1 #6 / I9).

SourceSpec -> IC series. Factor specs use the cross-sectional factor-panel
path (build_factor_report kept as the factor adapter; parity preserved).
Signal specs use the directional-Pearson path (decay.information_coefficient),
currently batch-level (single point per evaluation window).
"""
from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer7_evolution.alpha.decay import information_coefficient
from sigforge.layer7_evolution.alpha.spec import SourceSpec


@dataclass(frozen=True)
class IcPoint:
    """One IC observation in an IC series."""

    ts: str
    ic: float


def measure_ic_series(
    source_spec: SourceSpec,
    *,
    factor_store=None,
    signals=None,
    exchange: str = "binance",
) -> list[IcPoint]:
    """Measure an IC series for any SourceSpec without bespoke evaluator code.

    - factor_id spec: per-timestamp cross-sectional IC from the factor panel.
    - signal_spec spec: batch-level directional IC from the supplied signals.
    """
    if source_spec.factor_id is not None:
        if factor_store is None:
            raise ValueError("factor_store is required for factor source specs")
        report = build_factor_report(
            factor_store,
            exchange=exchange,
            factor_id=source_spec.factor_id,
            horizon=source_spec.horizon,
            window_days=source_spec.window_days,
            include_ic_series=True,
        )
        return [IcPoint(ts=p.ts, ic=p.ic) for p in report.ic_series]

    if source_spec.signal_spec is not None:
        if signals is None:
            raise ValueError("signals are required for signal source specs (directional IC is batch-level)")
        ic = information_coefficient(signals)
        if ic is None:
            return []
        return [IcPoint(ts="batch", ic=ic)]

    raise ValueError("source spec must declare factor_id or signal_spec")
