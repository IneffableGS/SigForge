"""Generic IC measurement bridge (ADR-EP1 #6).

SourceSpec -> IC series. Factor specs use the single-pass cross-sectional
factor-panel path (factor_ic_series_with_returns; parity with
build_factor_report.ic_series preserved via oracle tests). Signal specs use
the directional-Pearson path (decay.information_coefficient).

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
from datetime import datetime

from sigforge.layer2_factor.ic import (
    cross_sectional_ic_at_ts,
    information_ratio,
)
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
    since_iso: str | None = None,
) -> list[IcPoint]:
    """Measure an IC series for any SourceSpec without bespoke evaluator code.

    - factor_id spec: per-timestamp cross-sectional IC from the factor panel.
    - signal_spec spec: LEGACY batch-level directional IC (single point).
    """
    if source_spec.factor_id is not None:
        if factor_store is None:
            raise ValueError("factor_store is required for factor source specs")
        points, _returns = factor_ic_series_with_returns(
            factor_store,
            exchange=exchange,
            factor_id=source_spec.factor_id,
            horizon=source_spec.horizon,
            window_days=source_spec.window_days,
            since_iso=since_iso,
        )
        return points

    if source_spec.signal_spec is not None:
        if signals is None:
            raise ValueError("signals are required for signal source specs (directional IC is batch-level)")
        ic = information_coefficient(signals)
        if ic is None:
            return []
        return [IcPoint(ts="batch", ic=ic)]

    raise ValueError("source spec must declare factor_id or signal_spec")


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def factor_ic_series_with_returns(
    factor_store,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    window_days: int,
    regime: str = "all",
    label_provider=None,
    since_iso: str | None = None,
    min_points: int | None = None,
) -> tuple[list[IcPoint], list[float]]:
    """Single-pass factor IC series + aligned window returns.

    One pass over the factor panel timestamps: per-ts cross-sectional IC plus
    the equal-weight forward-return mean aligned to that ts. Skip rules mirror
    ``research._ic_series`` exactly (len(forward) < 3; pearson None -> skip).
    Aggregates (ic_mean / ic_ir / hit_rate / sample_n) are recomputed from the
    series and persisted via store.save_ic (D5/D2) when non-empty; empty series
    returns ([], []) with no writes. ``factor_window_returns`` stays the
    legacy/reference implementation (P4 parity oracle) and is not called here.

    Regime slicing (ADR-0509 AD-3 / HR-1): regime='all' (default) does NOT
    filter timestamps - the IC series is identical to the pre-slicing baseline.
    Non-all regimes keep only timestamps whose point-in-time label matches
    (label_provider(ts) == regime); unlabelled timestamps are excluded
    (AD-1 shrink). label_provider: Callable[[str], str | None].
    """
    timestamps = factor_store.list_timestamps(
        exchange=exchange, limit=max(window_days, 10)
    )
    if since_iso is not None:
        cutoff = _parse_ts(since_iso)
        timestamps = [ts for ts in timestamps if _parse_ts(ts) > cutoff]
    if regime != "all" and label_provider is not None:
        timestamps = [
            ts for ts in timestamps if label_provider(ts) == regime
        ]
    points: list[IcPoint] = []
    returns: list[float] = []
    for ts in timestamps:
        panel = factor_store.load_panel(ts=ts, exchange=exchange)
        forward = factor_store.load_forward_returns(
            ts=ts, exchange=exchange, horizon=horizon
        )
        if len(forward) < 3:
            continue
        ic = cross_sectional_ic_at_ts(panel, forward, factor_id)
        if ic is None:
            continue
        points.append(IcPoint(ts=ts, ic=ic))
        vals = [v for v in forward.values() if v is not None]
        returns.append(sum(vals) / len(vals) if vals else 0.0)

    # H07 OOS campaign hardening: when an explicit floor is provided (only set
    # for cutoff-filtered runs), a sub-floor measurement is fail-closed and
    # must NOT persist a factor_ic row. Default (min_points=None) keeps the
    # pre-existing save behavior byte-for-byte.
    if points and (min_points is None or len(points) >= min_points):
        ics = [p.ic for p in points]
        mean_ic = sum(ics) / len(ics)
        ic_ir = information_ratio(ics)
        hit_rate = sum(1 for x in ics if x > 0) / len(ics)
        factor_store.save_ic(
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
            ic_mean=mean_ic,
            ic_ir=ic_ir,
            hit_rate=hit_rate,
            sample_n=len(ics),
        )
    return points, returns


LONG_SHORT_QUANTILE = 0.3
# Tie handling of factor_long_short_returns (OI-42). FRACTIONAL (v2): a group of
# equal factor values that straddles a leg boundary is held with equal fractional
# weights, so the result never depends on forward returns inside a tie.
# BY_FORWARD_RETURN reproduces factor_long_short_q30_v1 evidence only: it ordered
# a tie by the forward return itself (look-ahead).
TIES_FRACTIONAL = "fractional"
TIES_BY_FORWARD_RETURN = "by_forward_return"


def factor_long_short_returns(
    factor_store,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    timestamps: list[str],
    expected_direction: str = "long",
    quantile: float = LONG_SHORT_QUANTILE,
    cost_bps: float = 0.0,
    ties: str = TIES_FRACTIONAL,
) -> list[float]:
    """Per-timestamp net return of a factor long-short portfolio (OI-26, HG-OPEN-1025).

    At each timestamp the symbols with both a factor value and a forward return
    are sorted by factor value; the portfolio holds the top ``quantile`` long and
    the bottom ``quantile`` short (equal weights, at least one symbol per leg), so
    its return is mean(top) - mean(bottom). ``expected_direction == "short"``
    flips it (bottom long, top short), matching ``canonical_ic_value``. Each
    period both legs are assumed to turn over completely, so ``2 * cost_bps`` is
    charged per period (a conservative upper bound on trading cost).

    Unlike the equal-weight market mean (``factor_ic_series_with_returns``), this
    series depends on the factor, so the risk gate can tell factors apart.
    One return per given timestamp; a timestamp without two usable symbols
    contributes 0.0 so the series stays aligned with the IC points.

    Equal factor values are handled by ``ties`` (see ``TIES_FRACTIONAL``); the
    default never lets a forward return decide which leg a tied symbol joins.
    """
    if not 0 < quantile <= 0.5:
        raise ValueError(f"quantile must be in (0, 0.5]: {quantile}")
    if ties not in (TIES_FRACTIONAL, TIES_BY_FORWARD_RETURN):
        raise ValueError(f"unknown tie policy: {ties!r}")
    sign = -1.0 if expected_direction == "short" else 1.0
    cost = 2 * cost_bps / 10_000
    out: list[float] = []
    for ts in timestamps:
        panel = factor_store.load_panel(ts=ts, exchange=exchange)
        forward = factor_store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        pairs = sorted(
            (float(panel[sym][factor_id]), float(ret))
            for sym, ret in forward.items()
            if ret is not None and factor_id in panel.get(sym, {})
        )
        if len(pairs) < 2:
            out.append(0.0)
            continue
        if ties == TIES_BY_FORWARD_RETURN:
            k = min(max(1, int(len(pairs) * quantile)), len(pairs) // 2)
            top = sum(r for _, r in pairs[-k:]) / k
            bottom = sum(r for _, r in pairs[:k]) / k
        else:
            usable = {sym: float(panel[sym][factor_id]) for sym, ret in forward.items()
                      if ret is not None and factor_id in panel.get(sym, {})}
            top_w, bottom_w = long_short_leg_weights(usable, quantile)
            top = sum(w * forward[sym] for sym, w in top_w.items())
            bottom = sum(w * forward[sym] for sym, w in bottom_w.items())
        out.append(sign * (top - bottom) - cost)
    return out


Legs = tuple[dict[str, float], dict[str, float]]  # (long weights, short weights), each summing to 1


def leg_turnover(new: Legs, prev: Legs | None) -> float:
    """Share of the long-short book replaced: 1.0 for the first period, else the mean over
    the two legs of ``sum |w_new - w_old| / 2``. A full replacement of both legs is 1.0,
    i.e. one round trip of each leg's notional (``2 x cost_bps`` per period)."""
    if prev is None:
        return 1.0
    moved = [sum(abs(n.get(s, 0.0) - o.get(s, 0.0)) for s in set(n) | set(o)) / 2
             for n, o in ((new[0], prev[0]), (new[1], prev[1]))]
    return sum(moved) / 2


def factor_long_short_periods(
    factor_store,
    *,
    exchange: str,
    factor_id: str,
    horizon: str,
    timestamps: list[str],
    expected_direction: str,
    quantile: float = LONG_SHORT_QUANTILE,
) -> list[tuple[str, float, float]]:
    """``(ts, gross_return, turnover)`` of the factor long-short book per timestamp that has at
    least two usable symbols; legs from ``long_short_leg_weights`` (ties held fractionally),
    flipped for ``expected_direction == "short"``. The turnover-scaled cost of a period is
    ``2 x cost_bps x turnover`` (cf. the full-turnover ``factor_long_short_returns``)."""
    out: list[tuple[str, float, float]] = []
    prev: Legs | None = None
    for ts in timestamps:
        panel = factor_store.load_panel(ts=ts, exchange=exchange)
        forward = factor_store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        usable = {sym: float(panel[sym][factor_id]) for sym, ret in forward.items()
                  if ret is not None and factor_id in panel.get(sym, {})}
        if len(usable) < 2:
            continue
        top, bottom = long_short_leg_weights(usable, quantile)
        legs = (bottom, top) if expected_direction == "short" else (top, bottom)
        gross = (sum(w * forward[s] for s, w in legs[0].items())
                 - sum(w * forward[s] for s, w in legs[1].items()))
        out.append((ts, gross, leg_turnover(legs, prev)))
        prev = legs
    return out


def long_short_leg_weights(
    values: dict[str, float], quantile: float = LONG_SHORT_QUANTILE,
) -> tuple[dict[str, float], dict[str, float]]:
    """(top, bottom) leg weights by factor value, each summing to 1 (empty with fewer than two symbols).

    Each leg holds ``k = min(max(1, int(n * quantile)), n // 2)`` slots filled from
    its end of the ranking; a group of equal values that straddles the slot boundary
    shares the remaining slots equally (``TIES_FRACTIONAL``).
    """
    n = len(values)
    if n < 2:
        return {}, {}
    k = min(max(1, int(n * quantile)), n // 2)
    groups: list[list[str]] = []
    previous: float | None = None
    for sym, value in sorted(values.items(), key=lambda kv: kv[1]):
        if groups and value == previous:
            groups[-1].append(sym)
        else:
            groups.append([sym])
        previous = value

    def fill(ordered_groups) -> dict[str, float]:
        weights: dict[str, float] = {}
        remaining = float(k)
        for syms in ordered_groups:
            if remaining <= 0:
                break
            share = min(1.0, remaining / len(syms))
            for sym in syms:
                weights[sym] = share / k
            remaining -= share * len(syms)
        return weights

    return fill(reversed(groups)), fill(groups)


def risk_balanced_leg_weights(
    values: dict[str, float], risk: dict[str, float], quantile: float = LONG_SHORT_QUANTILE,
) -> tuple[dict[str, float], dict[str, float]]:
    """(top, bottom) legs of ``long_short_leg_weights`` reweighted by inverse risk.

    A position's weight is its slot share divided by its ``risk`` (e.g. trailing
    volatility), with one common scale so the gross of both legs is 2: every full slot
    then carries the same weight x risk, and the calmer leg carries more notional.
    """
    top, bottom = long_short_leg_weights(values, quantile)
    held = [*top, *bottom]
    if any(not risk.get(s, 0.0) > 0 for s in held):
        raise ValueError("every held symbol needs a positive risk")
    raw = [{s: w / risk[s] for s, w in leg.items()} for leg in (top, bottom)]
    total = sum(sum(leg.values()) for leg in raw)
    if not total:
        return {}, {}
    return tuple({s: 2 * w / total for s, w in leg.items()} for leg in raw)  # type: ignore[return-value]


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
