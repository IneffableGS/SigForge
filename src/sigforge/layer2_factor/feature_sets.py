"""Formula feature sets: fixed lists of expressions used together as model features (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-072). Research only.

A feature set is not a list of factors. Its expressions are not library entries, are not screened one by one and
claim nothing on their own: a model experiment takes the whole set as inputs and counts as one trial. An
expression that deserves to stand alone still goes through a factor proposal.

``kbar_rolling_v1``: 133 expressions on operator set ``v2`` - nine shapes of the daily bar, four price ratios
and twenty-four rolling statistics at five windows. The families follow Qlib's Alpha158; the expressions here are
this repository's own and were not checked line by line against Qlib's source. Five of its families are left out
because ``v2`` has no function for them: the slope, the R-squared and the residual of a regression on time, and
the two rolling quantiles. Where Qlib adds a small constant to a denominator, the value here is missing instead.

A set has a hash (``feature_set_sha256``: every id and canonical expression); a spec that uses it records the
hash, so a set that changed since refuses to run under an approved spec.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor import expression_panels as xp

ROLLING_WINDOWS = (5, 10, 20, 30, 60)
_RETURN = "(close / delay(close, 1) - 1)"
_RANGE = "(high - low)"
_KBAR = (
    ("KMID", "(close - open) / open"),
    ("KLEN", f"{_RANGE} / open"),
    ("KMID2", f"(close - open) / {_RANGE}"),
    ("KUP", "(high - emax(open, close)) / open"),
    ("KUP2", f"(high - emax(open, close)) / {_RANGE}"),
    ("KLOW", "(emin(open, close) - low) / open"),
    ("KLOW2", f"(emin(open, close) - low) / {_RANGE}"),
    ("KSFT", "(2 * close - high - low) / open"),
    ("KSFT2", f"(2 * close - high - low) / {_RANGE}"),
)
_PRICE = (("OPEN0", "open / close"), ("HIGH0", "high / close"), ("LOW0", "low / close"), ("VWAP0", "vwap / close"))


def _rolling(d: int) -> tuple[tuple[str, str], ...]:
    up, down, moved = "emax(delta(close, 1), 0)", "emax(-delta(close, 1), 0)", "abs(delta(close, 1))"
    vup, vdown, vmoved = "emax(delta(volume, 1), 0)", "emax(-delta(volume, 1), 0)", "abs(delta(volume, 1))"
    weighted = f"abs({_RETURN}) * volume"
    return (
        ("ROC", f"delay(close, {d}) / close"),
        ("MA", f"ts_mean(close, {d}) / close"),
        ("STD", f"ts_std(close, {d}) / close"),
        ("MAX", f"ts_max(high, {d}) / close"),
        ("MIN", f"ts_min(low, {d}) / close"),
        ("RANK", f"ts_rank(close, {d})"),
        ("RSV", f"(close - ts_min(low, {d})) / (ts_max(high, {d}) - ts_min(low, {d}))"),
        ("IMAX", f"ts_argmax(high, {d}) / {d}"),
        ("IMIN", f"ts_argmin(low, {d}) / {d}"),
        ("IMXD", f"(ts_argmax(high, {d}) - ts_argmin(low, {d})) / {d}"),
        ("CORR", f"ts_corr(close, log(volume), {d})"),
        ("CORD", f"ts_corr(close / delay(close, 1), log(volume / delay(volume, 1)), {d})"),
        ("CNTP", f"ts_mean(gt(close, delay(close, 1)), {d})"),
        ("CNTN", f"ts_mean(lt(close, delay(close, 1)), {d})"),
        ("CNTD", f"ts_mean(gt(close, delay(close, 1)), {d}) - ts_mean(lt(close, delay(close, 1)), {d})"),
        ("SUMP", f"ts_sum({up}, {d}) / ts_sum({moved}, {d})"),
        ("SUMN", f"ts_sum({down}, {d}) / ts_sum({moved}, {d})"),
        ("SUMD", f"(ts_sum({up}, {d}) - ts_sum({down}, {d})) / ts_sum({moved}, {d})"),
        ("VMA", f"ts_mean(volume, {d}) / volume"),
        ("VSTD", f"ts_std(volume, {d}) / volume"),
        ("WVMA", f"ts_std({weighted}, {d}) / ts_mean({weighted}, {d})"),
        ("VSUMP", f"ts_sum({vup}, {d}) / ts_sum({vmoved}, {d})"),
        ("VSUMN", f"ts_sum({vdown}, {d}) / ts_sum({vmoved}, {d})"),
        ("VSUMD", f"(ts_sum({vup}, {d}) - ts_sum({vdown}, {d})) / ts_sum({vmoved}, {d})"),
    )


@dataclass(frozen=True)
class FeatureSet:
    name: str
    set_version: str
    features: tuple[tuple[str, str], ...]  # (id, canonical expression), in the one order the set keeps
    description: str
    left_out: str

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(f"{self.name}:{fid}" for fid, _ in self.features)

    @property
    def fields(self) -> tuple[str, ...]:
        seen: list[str] = []
        for _, text in self.features:
            seen += [f for f in ex.parse(text, set_version=self.set_version).fields if f not in seen]
        return tuple(seen)

    @property
    def lookback_days(self) -> int:
        return max(ex.parse(text, set_version=self.set_version).lookback_days for _, text in self.features)


def _build(name: str, version: str, pairs: Sequence[tuple[str, str]], description: str, left_out: str) -> FeatureSet:
    ids = [fid for fid, _ in pairs]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{name}: feature ids repeat")
    return FeatureSet(name, version, tuple((fid, ex.parse(text, set_version=version).canonical) for fid, text in pairs),
                      description, left_out)


def _kbar_rolling_v1() -> FeatureSet:
    pairs = [*_KBAR, *_PRICE]
    for d in ROLLING_WINDOWS:
        pairs += [(f"{fid}{d}", text) for fid, text in _rolling(d)]
    return _build(
        "kbar_rolling_v1", "v2", pairs,
        "nine shapes of the daily bar, four price ratios and twenty-four rolling statistics of price and volume at "
        "windows of 5, 10, 20, 30 and 60 days (the families of Qlib's Alpha158, written as this repository's own "
        "expressions)",
        "the slope, the R-squared and the residual of a regression on time and the two rolling quantiles (25 of "
        "Alpha158's 158); the 101 formulaic alphas of Kakushadze (2016) are not ported")


FEATURE_SETS: Mapping[str, FeatureSet] = {fs.name: fs for fs in (_kbar_rolling_v1(),)}


def feature_set_sha256(fs: FeatureSet) -> str:
    """The identity of a set: its operator set version and every id with its canonical expression."""
    body = "\n".join([fs.set_version, *(f"{fid}\t{text}" for fid, text in fs.features)])
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def describe(fs: FeatureSet) -> dict:
    return {"name": fs.name, "expression_set": fs.set_version, "features": len(fs.features),
            "sha256": feature_set_sha256(fs), "fields": list(fs.fields), "lookback_days": fs.lookback_days,
            "description": fs.description, "left_out": fs.left_out,
            "examples": [{"id": fid, "expression": text} for fid, text in fs.features[:: max(1, len(fs.features) // 6)][:6]]}


class WeeklyValues(Mapping):
    """One feature's values as ``Monday -> {symbol: value}``, read from a ``weeks x symbols`` matrix when asked.

    What ``ml_factor.feature_rows`` takes for a feature, without holding a dictionary per week and symbol for a
    hundred features at once."""

    def __init__(self, matrix: np.ndarray, mondays: Sequence[date], symbols: Sequence[str]) -> None:
        self._matrix, self._symbols = matrix, tuple(symbols)
        self._row = {day: i for i, day in enumerate(mondays)}

    def __getitem__(self, day: date) -> dict[str, float]:
        row = self._matrix[self._row[day]]
        return {self._symbols[j]: float(row[j]) for j in np.flatnonzero(np.isfinite(row))}

    def __iter__(self) -> Iterator[date]:
        return iter(self._row)

    def __len__(self) -> int:
        return len(self._row)


def weekly_feature_values(data_dir: Path | str, members: Mapping[str, Sequence[str]], fs: FeatureSet,
                          mondays: Sequence[date]) -> dict[str, WeeklyValues]:
    """Feature id (``<set>:<id>``) -> the feature's value on each Monday for that month's members.

    As for an expression factor, the value on a Monday is the expression's row of the Sunday before it, and the
    cross-sectional functions see that day's members only."""
    if not mondays:
        return {}
    inputs = xp.load_inputs(data_dir, members, end=max(mondays) - timedelta(days=1), set_version=fs.set_version,
                            names=fs.fields)
    row = {day: i for i, day in enumerate(inputs.days)}
    take = np.array([row.get(day - timedelta(days=1), -1) for day in mondays])
    member = np.zeros((len(mondays), len(inputs.symbols)), dtype=bool)
    column = {sym: j for j, sym in enumerate(inputs.symbols)}
    for w, day in enumerate(mondays):
        for sym in members.get(day.strftime("%Y-%m")) or ():
            if sym in column:
                member[w, column[sym]] = True
    out: dict[str, WeeklyValues] = {}
    for (fid, text), name in zip(fs.features, fs.ids):
        values = xp.evaluate_inputs(ex.parse(text, set_version=fs.set_version), inputs)
        weekly = np.where((take >= 0)[:, None] & member, values[np.maximum(take, 0)], np.nan)
        out[name] = WeeklyValues(weekly, mondays, inputs.symbols)
    return out
