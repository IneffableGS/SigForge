"""Read-only cross-sectional diagnostics on in-memory factor vintages.

The IC label is the long, fixed-horizon simple return between two executable
prices. It measures association, never net strategy economics. Missing or late
labels can reduce diagnostic coverage but cannot change the input universe.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np

from sigforge.contracts.feature_label_time import FeatureLabelTimeRecord, validate_feature_label_times
from sigforge.layer2_factor.ic import pearson, spearman
from sigforge.layer2_factor.multiscale import EPSILON, HOUR, WINDOWS_HOURS, FactorFrame
from sigforge.layer2_factor.neutralize import neutralize_against_benchmark

MIN_ASSETS = 10
GROUPS = 4
HORIZONS_H = (24, 72, 168)


@dataclass(frozen=True)
class HorizonLabel:
    """An observed long-side label anchored to a specific decision vintage."""

    symbol: str
    decision_ms: int
    entry_ms: int
    exit_ms: int
    available_at_ms: int
    entry_price: float
    exit_price: float
    frame_sha256: str

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not re.fullmatch("[0-9a-f]{64}", self.frame_sha256):
            raise ValueError("INVALID_LABEL_IDENTITY")
        times = self.decision_ms, self.entry_ms, self.exit_ms, self.available_at_ms
        if any(type(t) is not int for t in times) or not 0 <= self.decision_ms < self.entry_ms < self.exit_ms <= self.available_at_ms:
            raise ValueError("INVALID_EXECUTABLE_LABEL_TIME")
        if self.exit_ms - self.entry_ms not in {h * HOUR for h in HORIZONS_H}:
            raise ValueError("INVALID_LABEL_HORIZON")
        if any(isinstance(p, bool) or not math.isfinite(p) or p <= 0 for p in (self.entry_price, self.exit_price)):
            raise ValueError("INVALID_LABEL_PRICE")
        if not math.isfinite(self.simple_return) or self.simple_return <= -1:
            raise ValueError("INVALID_LABEL_RETURN")

    @property
    def simple_return(self) -> float:
        return self.exit_price / self.entry_price - 1


@dataclass(frozen=True)
class SectionStatistics:
    n: int
    status: str
    ic: float | None = None
    rank_ic: float | None = None
    quartile_returns: tuple[float | None, ...] = ()
    monotonicity: float | None = None
    eligible: int = 0
    quartile_observed: tuple[int, ...] = ()


def evaluate_cross_section(
    signal: Mapping[str, float | None], observed: Mapping[str, float | None]
) -> SectionStatistics:
    """Use the common finite pairs. Ties share average IC ranks, quartiles use symbol order."""
    original = sorted((s for s, v in signal.items() if v is not None and math.isfinite(v)),
                      key=lambda s: (signal[s], s))
    names = [s for s in original if observed.get(s) is not None and math.isfinite(observed[s])]
    n = len(names)
    if n < MIN_ASSETS:
        return SectionStatistics(n, "INSUFFICIENT_ASSETS", eligible=len(original))
    x, y = [float(signal[s]) for s in names], [float(observed[s]) for s in names]
    if any(math.isclose(min(a), max(a), rel_tol=EPSILON, abs_tol=EPSILON) for a in (x, y)):
        return SectionStatistics(n, "UNINFORMATIVE_CROSS_SECTION", eligible=len(original))
    pairs = dict(zip(names, y, strict=True))
    groups = [[pairs[s] for s in g if s in pairs] for g in np.array_split(original, GROUPS)]
    means = tuple(math.fsum(g) / len(g) if g else None for g in groups)
    trend = None if None in means else spearman(list(range(GROUPS)), list(means))
    return SectionStatistics(
        n, "OK" if n == len(original) else "PARTIAL_LABELS", pearson(x, y), spearman(x, y),
        means, trend, len(original), tuple(map(len, groups)),
    )


def _column(frame: FactorFrame, fid: str) -> dict[str, float]:
    if fid not in WINDOWS_HOURS:
        raise ValueError("UNKNOWN_FACTOR")
    return {
        s: float(row[fid]) for s, row in frame.values.items()
        if frame.status[s][fid] == "OK" and row[fid] is not None and math.isfinite(row[fid])
    }


def evaluate_factor_history(
    frames: Sequence[FactorFrame], labels: Sequence[HorizonLabel], *, factor_id: str, evaluated_at_ms: int,
    entry_delay_ms: int,
) -> dict[int, dict[int, SectionStatistics]]:
    """Group by full UTC decision day, then by horizon measured from the fill.

    A second vintage for the same decision day is ambiguous. Data with a later
    availability timestamp is invisible, including corrections and duplicates.
    """
    if type(evaluated_at_ms) is not int or evaluated_at_ms < 0:
        raise ValueError("INVALID_EVALUATION_TIME")
    if type(entry_delay_ms) is not int or not 0 < entry_delay_ms <= 24 * HOUR:
        raise ValueError("INVALID_EXECUTION_DELAY")
    known = [frame for frame in frames if frame.as_of_ms <= evaluated_at_ms]
    if len({frame.bar_end_ms for frame in known}) != len(known):
        raise ValueError("DUPLICATE_DECISION_DAY")
    if len({(f.version, f.standardization, f.benchmark, f.vintage) for f in known}) > 1:
        raise ValueError("INCOMPARABLE_FACTOR_VINTAGES")
    available = {frame.as_of_ms: frame for frame in known}
    observed = {}
    for label in labels:
        if label.available_at_ms > evaluated_at_ms or label.decision_ms not in available:
            continue
        frame = available[label.decision_ms]
        if label.entry_ms != label.decision_ms + entry_delay_ms:
            raise ValueError("INCOMPARABLE_ENTRY_DELAY")
        if label.frame_sha256 != frame.data_sha256 or label.symbol not in frame.values:
            raise ValueError("LABEL_VINTAGE_MISMATCH")
        clock = FeatureLabelTimeRecord(frame.bar_end_ms, label.decision_ms, label.available_at_ms, label.symbol)
        if not validate_feature_label_times([clock]).valid:
            raise ValueError("INVALID_FEATURE_LABEL_ORDER")
        horizon = (label.exit_ms - label.entry_ms) // HOUR
        point = observed.setdefault((frame.bar_end_ms, horizon), {})
        if label.symbol in point:
            raise ValueError("DUPLICATE_OBSERVED_LABEL")
        point[label.symbol] = label.simple_return
    result = {h: {} for h in HORIZONS_H}
    for frame in sorted(known, key=lambda f: f.bar_end_ms):
        signal = _column(frame, factor_id)
        for h in HORIZONS_H:
            day = frame.bar_end_ms
            result[h][day] = evaluate_cross_section(signal, observed.get((day, h), {}))
    return result


def factor_dependence(frame: FactorFrame, factors: Sequence[str]) -> dict[str, Any]:
    """Pairwise rank correlation and complete-case condition diagnostics with an intercept."""
    ids = tuple(factors)
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise ValueError("EXPECTED_DISTINCT_FACTORS")
    columns = {fid: _column(frame, fid) for fid in ids}
    pairs = []
    for a, b in combinations(ids, 2):
        sample = evaluate_cross_section(columns[a], columns[b])
        pairs.append({"left": a, "right": b, "n": sample.n, "spearman": sample.rank_ic, "status": sample.status})
    names = sorted(set.intersection(*(set(c) for c in columns.values())))
    report = {"pairs": pairs, "n": len(names), "vif": None, "condition": None}
    if len(names) < max(MIN_ASSETS, len(ids) + 2):
        return {**report, "status": "INSUFFICIENT_ASSETS"}
    x = np.array([[columns[fid][s] for fid in ids] for s in names])
    sd = x.std(axis=0, ddof=1)
    if np.any(sd <= EPSILON):
        return {**report, "status": "UNINFORMATIVE_FACTOR"}
    z = (x - x.mean(axis=0)) / sd
    try:
        _, singular, vt = np.linalg.svd(z, full_matrices=False)
    except np.linalg.LinAlgError:
        return {**report, "status": "DECOMPOSITION_FAILED"}
    if not np.isfinite(singular).all() or singular[-1] <= singular[0] * math.sqrt(np.finfo(float).eps):
        return {**report, "status": "COLLINEAR"}
    vif = (len(names) - 1) * np.sum((vt / singular[:, None]) ** 2, axis=0)
    return {
        **report, "status": "OK", "condition": float(singular[0] / singular[-1]),
        "vif": dict(zip(ids, vif.tolist(), strict=True)),
    }


def neutralize_scores(
    scores: Mapping[str, float], controls: Mapping[str, Mapping[str, float]]
) -> dict[str, float]:
    """Contemporaneous risk residuals. Never substitute these for time-series innovations.

    Require four complete assets per coefficient (including the intercept),
    the IC minimum and no unobserved exposures on the supplied cross section.
    """
    names, factors = sorted(scores), sorted(controls)
    if not factors or len(names) < max(MIN_ASSETS, 4 * (len(factors) + 1)):
        raise ValueError("INSUFFICIENT_CROSS_SECTION_FOR_CONTROLS")
    if any(not scores.keys() <= exposure.keys() for exposure in controls.values()):
        raise ValueError("MISSING_CONTROL")
    x = np.asarray([[controls[k][s] for k in factors] for s in names], dtype=float)
    y = np.asarray([scores[s] for s in names], dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("INVALID_CROSS_SECTION")
    sd = x.std(axis=0, ddof=1)
    if np.any(sd <= EPSILON):
        raise ValueError("DEGENERATE_CONTROLS")
    design = np.column_stack((np.ones(len(y)), (x - x.mean(axis=0)) / sd))
    if np.linalg.cond(design) >= 1e8:
        raise ValueError("DEGENERATE_CONTROLS")
    if len(factors) == 1:
        # Standardization prevents the legacy low-variance fallback.
        exposure = dict(zip(names, design[:, 1].tolist(), strict=True))
        residual = neutralize_against_benchmark(dict(scores), exposure)
    else:
        coef = np.linalg.lstsq(design, y, rcond=None)[0]
        residual = dict(zip(names, (y - design @ coef).tolist(), strict=True))
    if np.std(list(residual.values())) <= EPSILON:
        raise ValueError("UNINFORMATIVE_RESIDUAL")
    return residual
