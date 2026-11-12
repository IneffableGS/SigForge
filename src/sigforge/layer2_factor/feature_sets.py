"""Formula feature sets: fixed lists of expressions used together as model features (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-072). Research only.

A feature set is not a list of factors. Its expressions are not library entries, are not screened one by one and
claim nothing on their own: a model experiment takes the whole set as inputs and counts as one trial. An
expression that deserves to stand alone still goes through a factor proposal.

``alpha158_v1``: the 158 features of Qlib's Alpha158 in its default configuration (nine shapes of the daily bar,
four price ratios, twenty-nine rolling statistics at five windows), written as ``v2`` expressions and checked line
by line against ``qlib/contrib/data/loader.py`` (``Alpha158DL.get_feature_config``, read 2026-11-12). The
differences are the language's rules, not the formulas: where Qlib adds 1e-12 to a denominator the value here is
missing; a window needs every day (Qlib's rolling operators start with one); ``vwap`` is quote volume / volume;
``ts_rank`` gives tied values the mean of their ranks.

``alpha101_v1``: the formulaic alphas of Kakushadze (2016) that can be computed from daily bars
(``layer2_factor/alpha101.py``: 82 of the 101 are ported, the others need an industry classification or the
market capitalization; one of the 82 never has a value and is left out, so the set has 81). Thirteen of them are
longer or more deeply nested than a proposal typed into the form may be, so the set carries its own limits.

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

from sigforge.layer2_factor import alpha101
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


ALPHA101_LIMITS = ex.Limits(max_chars=600, max_nodes=100, max_depth=20)


def _rolling(d: int) -> tuple[tuple[str, str], ...]:
    up, down, moved = "emax(delta(close, 1), 0)", "emax(-delta(close, 1), 0)", "abs(delta(close, 1))"
    vup, vdown, vmoved = "emax(delta(volume, 1), 0)", "emax(-delta(volume, 1), 0)", "abs(delta(volume, 1))"
    weighted = f"abs({_RETURN}) * volume"
    return (
        ("ROC", f"delay(close, {d}) / close"),
        ("MA", f"ts_mean(close, {d}) / close"),
        ("STD", f"ts_std(close, {d}) / close"),
        ("BETA", f"ts_slope(close, {d}) / close"),
        ("RSQR", f"ts_rsquare(close, {d})"),
        ("RESI", f"ts_resid(close, {d}) / close"),
        ("MAX", f"ts_max(high, {d}) / close"),
        ("MIN", f"ts_min(low, {d}) / close"),
        ("QTLU", f"ts_quantile(close, 0.8, {d}) / close"),
        ("QTLD", f"ts_quantile(close, 0.2, {d}) / close"),
        ("RANK", f"ts_rank(close, {d})"),
        ("RSV", f"(close - ts_min(low, {d})) / (ts_max(high, {d}) - ts_min(low, {d}))"),
        ("IMAX", f"ts_argmax(high, {d}) / {d}"),
        ("IMIN", f"ts_argmin(low, {d}) / {d}"),
        ("IMXD", f"(ts_argmax(high, {d}) - ts_argmin(low, {d})) / {d}"),
        ("CORR", f"ts_corr(close, log(volume + 1), {d})"),
        ("CORD", f"ts_corr(close / delay(close, 1), log(volume / delay(volume, 1) + 1), {d})"),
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
    limits: ex.Limits = ex.DEFAULT_LIMITS  # how long one expression of the set may be

    def parse(self, text: str) -> ex.ParsedExpression:
        return ex.parse(text, set_version=self.set_version, limits=self.limits)

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(f"{self.name}:{fid}" for fid, _ in self.features)

    @property
    def fields(self) -> tuple[str, ...]:
        seen: list[str] = []
        for _, text in self.features:
            seen += [f for f in self.parse(text).fields if f not in seen]
        return tuple(seen)

    @property
    def lookback_days(self) -> int:
        return max(self.parse(text).lookback_days for _, text in self.features)


def _build(name: str, version: str, pairs: Sequence[tuple[str, str]], description: str, left_out: str,
           limits: ex.Limits = ex.DEFAULT_LIMITS) -> FeatureSet:
    ids = [fid for fid, _ in pairs]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{name}: feature ids repeat")
    canonical = tuple((fid, ex.parse(text, set_version=version, limits=limits).canonical) for fid, text in pairs)
    return FeatureSet(name, version, canonical, description, left_out, limits)


def _alpha158_v1() -> FeatureSet:
    pairs = [*_KBAR, *_PRICE]
    families = [_rolling(d) for d in ROLLING_WINDOWS]
    for k in range(len(families[0])):  # Qlib's order: one family over the five windows, then the next
        pairs += [(f"{family[k][0]}{d}", family[k][1]) for d, family in zip(ROLLING_WINDOWS, families)]
    return _build(
        "alpha158_v1", "v2", pairs,
        "the 158 features of Qlib's Alpha158 in its default configuration: nine shapes of the daily bar, four price "
        "ratios and twenty-nine rolling statistics of price and volume at windows of 5, 10, 20, 30 and 60 days",
        "nothing of Alpha158's default configuration; a window needs every day and a zero denominator is missing "
        "where Qlib adds 1e-12")


def _alpha101_v1() -> FeatureSet:
    pairs = [(f"A{number:03d}", text) for number, text in alpha101.EXPRESSIONS if number not in alpha101.NEVER_VALUED]
    return _build(
        "alpha101_v1", "v2", pairs,
        "the formulaic alphas of Kakushadze (2016) that daily bars can compute, transpiled from the paper's notation",
        f"{len(alpha101.NOT_PORTED)} of the 101 need an industry classification or the market capitalization; "
        f"{len(alpha101.NEVER_VALUED)} more is ported but never has a value under this language's rule that a window "
        "needs every day",
        ALPHA101_LIMITS)


FEATURE_SETS: Mapping[str, FeatureSet] = {fs.name: fs for fs in (_alpha158_v1(), _alpha101_v1())}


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
        values = xp.evaluate_inputs(fs.parse(text), inputs)
        weekly = np.where((take >= 0)[:, None] & member, values[np.maximum(take, 0)], np.nan)
        out[name] = WeeklyValues(weekly, mondays, inputs.symbols)
    return out
