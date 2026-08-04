"""Generic IC measurement bridge (ADR-EP1 #6 / I9).

SourceSpec -> IC series. Factor specs use the cross-sectional factor-panel
path (build_factor_report kept as the factor adapter; parity preserved).
Signal specs use the directional-Pearson path (decay.information_coefficient).

Dual-path note (ADR-0401 Alt-5 / ADR-0506):
- measure_ic_series keeps the LEGACY batch-level signal semantics (single
  IcPoint(ts="batch", ...)) so the existing signal-store consumers and parity
  tests stay byte-compatible.
- signal_ic_series / signal_ic_series_with_returns are the Phase-2 per-bucket
  serialization (ADR-0506 AD-1/AD-2) used by the validation_runner harness:
  one IC point per time bucket, scorecard.sample_n = bucket count, aligned
  bucket-mean returns for window_returns derivation.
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
    - signal_spec spec: LEGACY batch-level directional IC (single point).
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


def _signal_buckets(signals, *, bucket_width: str = "1d") -> list[tuple[str, list]]:
    """Group signals into ordered time buckets (v0.1: calendar day).

    Bucket key = ISO date part of `created_at` (first 10 chars). Signals
    without a parseable created_at are skipped. Returns buckets in ascending
    time order.
    """
    if bucket_width != "1d":
        raise ValueError("bucket_width v0.1 supports only '1d'")
    buckets: dict[str, list] = {}
    for sig in signals:
        ts = getattr(sig, "created_at", None) or ""
        key = str(ts)[:10]
        if key:
            buckets.setdefault(key, []).append(sig)
    return sorted(buckets.items(), key=lambda item: item[0])


def signal_ic_series_with_returns(
    signals,
    *,
    bucket_width: str = "1d",
) -> tuple[list[IcPoint], list[float]]:
    """Per-bucket directional IC series + aligned bucket-mean returns.

    ADR-0506 AD-1 / AD-2: one IC point per time bucket (information_coefficient
    on that bucket's signals); buckets with no computable IC (< 2 valid
    observations) are skipped, mirroring the factor path's len(forward) < 3
    skip rule. The returns list holds the per-bucket mean return_pct and is
    position-aligned with the IC points (same buckets, same order).
    """
    points: list[IcPoint] = []
    returns: list[float] = []
    for key, bucket in _signal_buckets(signals, bucket_width=bucket_width):
        ic = information_coefficient(bucket)
        if ic is None:
            continue
        points.append(IcPoint(ts=key, ic=ic))
        vals = [float(s.return_pct) for s in bucket if s.return_pct is not None]
        returns.append(sum(vals) / len(vals) if vals else 0.0)
    return points, returns


def signal_ic_series(signals, *, bucket_width: str = "1d") -> list[IcPoint]:
    """Per-bucket directional IC series (ADR-0506 AD-1), IC points only."""
    points, _returns = signal_ic_series_with_returns(signals, bucket_width=bucket_width)
    return points


def signal_bucket_returns(signals, *, bucket_width: str = "1d") -> list[float]:
    """Per-bucket mean returns aligned with signal_ic_series (ADR-0506 AD-2)."""
    _points, returns = signal_ic_series_with_returns(signals, bucket_width=bucket_width)
    return returns