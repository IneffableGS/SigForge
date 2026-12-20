"""Research-only hourly inputs and daily cross-sectional factors.

The caller supplies the eligible universe and the data vintage actually available
at decision time. OHLCVSeries does not encode receipt times. A close check here
is additional to, and cannot replace, that upstream availability check. There
is no data loader, forward return, strategy registry or execution dependency.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Context, Decimal
from numbers import Integral
from types import MappingProxyType

import numpy as np

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.bar_integrity import check_open_times
from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer2_factor.ic import average_ranks

VERSION = "multiscale_hourly/4"
HOUR = DAY_MS // 24
EPSILON = 1e-12
BETA_HISTORY = 60
MIN_BETA_HISTORY = 40
RVOL_HISTORY = 20
MIN_SECTOR_PEERS = 3
# Return horizons. Residuals also use a lagged daily fit. Participation uses
# the preceding 20 non-overlapping volume buckets at each frequency.
WINDOWS_HOURS = MappingProxyType({
    "F1": (24, 72, 120),
    "F2": (24, 48),
    "F3": (168, 720),
    "F4": (24, 168),
    "F5": (720, 2160),
    "F6": (4, 24),
    "F7": (24, 72),
    "F8": (24, 168),
})
_MAX_BARS = max(max(w) for w in WINDOWS_HOURS.values()) + 1


@dataclass(frozen=True)
class SectorMembership:
    """One versioned classification valid on a half-open effective interval."""

    symbol: str
    sector: str
    effective_from_ms: int
    available_at_ms: int
    source_version: str
    effective_until_ms: int | None = None
    weight: float = 1.0

    def __post_init__(self) -> None:
        if not all(x.strip() for x in (self.symbol, self.sector, self.source_version)):
            raise ValueError("MISSING_CLASSIFICATION_IDENTITY")
        if any(type(t) is not int for t in (self.effective_from_ms, self.available_at_ms)):
            raise ValueError("INVALID_CLASSIFICATION_TIME")
        until = self.effective_until_ms
        if until is not None and (type(until) is not int or until <= self.effective_from_ms):
            raise ValueError("INVALID_CLASSIFICATION_INTERVAL")
        if not math.isfinite(self.weight) or self.weight <= 0:
            raise ValueError("INVALID_CLASSIFICATION_WEIGHT")


@dataclass(frozen=True)
class FactorFrame:
    """Factor values and validity on one decision vintage. Missing values stay None."""

    as_of_ms: int
    bar_end_ms: int
    benchmark: str
    standardization: str
    data_sha256: str
    values: Mapping[str, Mapping[str, float | None]]
    status: Mapping[str, Mapping[str, str]]
    details: Mapping[str, Mapping[str, float]]
    breadth: Mapping[str, float | None]
    version: str = VERSION
    vintage: str = "STATIC_VINTAGE_ONLY"

    def __post_init__(self) -> None:
        for field in ("values", "status", "details"):
            frozen = {s: MappingProxyType(dict(d)) for s, d in getattr(self, field).items()}
            object.__setattr__(self, field, MappingProxyType(frozen))
        object.__setattr__(self, "breadth", MappingProxyType(dict(self.breadth)))

    @property
    def windows_hours(self) -> Mapping[str, tuple[int, ...]]:
        return WINDOWS_HOURS

    @property
    def has_daily_seals(self) -> bool:
        return self.vintage == "DAILY_SEALS"


@dataclass(frozen=True)
class DailyClose:
    """A UTC daily close sealed from a caller's contemporaneous universe snapshot."""

    end_ms: int
    as_of_ms: int
    snapshot_sha256: str
    closes: Mapping[str, float]

    def __post_init__(self) -> None:
        if (type(self.end_ms) is not int or type(self.as_of_ms) is not int or self.end_ms % DAY_MS
                or not self.end_ms <= self.as_of_ms < self.end_ms + DAY_MS
                or len(self.snapshot_sha256) != 64 or set(self.snapshot_sha256) - set("0123456789abcdef")
                or any(not s.strip() or not math.isfinite(v) or v <= 0 for s, v in self.closes.items())):
            raise ValueError("INVALID_DAILY_SEAL")
        object.__setattr__(self, "closes", MappingProxyType(dict(self.closes)))


def _sealed_returns(seals: Sequence[DailyClose], symbol: str, end: int) -> np.ndarray:
    prices = []
    for seal in reversed(seals):
        if seal.end_ms != end - DAY_MS * len(prices) or symbol not in seal.closes:
            break
        prices.append(seal.closes[symbol])
    return np.diff(np.log(np.asarray(prices[::-1], dtype=float)))


def standardize(values: Mapping[str, float | None], *, method: str = "rank") -> dict[str, float]:
    """Average tied ranks on [-1, 1] or contemporaneous 5/95% winsorized sample z-scores."""
    if method not in ("rank", "winsor_z"):
        raise ValueError("INVALID_STANDARDIZATION")
    names = sorted(s for s, v in values.items() if v is not None and math.isfinite(v))
    xs = [float(values[s]) for s in names]
    if len(xs) < 2 or math.isclose(min(xs), max(xs), rel_tol=EPSILON, abs_tol=EPSILON):
        return {}
    if method == "rank":
        scores = [(2 * r - len(xs) - 1) / (len(xs) - 1) for r in average_ranks(xs)]
    else:
        trimmed = np.clip(xs, *np.quantile(xs, [0.05, 0.95]))
        sd = float(trimmed.std(ddof=1))
        if sd <= EPSILON or not math.isfinite(sd):
            return {}
        scores = ((trimmed - trimmed.mean()) / sd).tolist()
    return dict(zip(names, scores, strict=True))


def mean_rank_score(values: Sequence[float], n: int, weights: Sequence[int] | None = None) -> float:
    """Combine ranks of the same n names using exact integer numerators.

    Twice an average tie rank is integral. Recover that numerator on the
    (n - 1) grid before adding, so a mathematical tie survives aggregation.
    """
    if weights is None:
        weights = (1,) * len(values)
    if n < 2 or not values or any(type(w) is not int or w <= 0 for w in weights):
        raise ValueError("INVALID_RANK_AGGREGATION")
    units = sum(round(v * (n - 1)) * w for v, w in zip(values, weights, strict=True))
    return units / ((n - 1) * sum(weights))


def _window(series: OHLCVSeries, end: int) -> tuple[OHLCVSeries, str, str]:
    """Keep the complete, positive-volume hourly suffix. Never jump across gaps."""
    if series.timeframe_minutes != 60 or series.ts.ndim != 1 or series.ts.dtype.kind not in "iu":
        raise ValueError("EXPECTED_HOURLY_OPEN_TIMES_MS")
    lo, hi = np.searchsorted(series.ts, [end - _MAX_BARS * HOUR, end])
    part = series.slice(int(lo), int(hi))
    check_open_times(part.ts, HOUR)
    digest = hashlib.sha256()
    for name in ("ts", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume"):
        arr = getattr(part, name)
        if arr is None:
            digest.update(f"{name}:absent".encode())
            continue
        if arr.ndim != 1:
            raise ValueError("INVALID_HOURLY_SHAPE")
        digest.update(f"{name}:{len(arr)}:".encode())
        digest.update(np.asarray(arr, dtype="<i8" if name == "ts" else "<f8").tobytes())
    fingerprint = digest.hexdigest()
    if not len(part) or int(part.ts[-1]) + HOUR != end:
        return part.slice(0, 0), "STALE", fingerprint
    valid = np.ones(len(part), dtype=bool)
    for arr in (part.open, part.high, part.low, part.close, part.volume):
        valid &= np.isfinite(arr) & (arr > 0)
    valid &= (part.low <= np.minimum(part.open, part.close)) & (part.high >= np.maximum(part.open, part.close))
    bad = np.flatnonzero(~valid)
    gaps = np.flatnonzero(np.diff(part.ts) != HOUR)
    start = max(int(bad[-1]) + 1 if bad.size else 0, int(gaps[-1]) + 1 if gaps.size else 0)
    if start:
        reason = "INVALID_BAR" if not valid[start - 1] else "GAP"
        return part.slice(start), reason, fingerprint
    return part, "WARMUP", fingerprint


def normalized_momentum(returns: np.ndarray) -> float | None:
    """Log-return momentum on a caller-validated complete time window."""
    if (returns.ndim != 1 or len(returns) < 2 or not np.isfinite(returns).all()
            or float(returns.std(ddof=1)) <= EPSILON):
        return None
    return float(returns.sum()) / (float(np.linalg.norm(returns)) + EPSILON)


def _technical(series: OHLCVSeries) -> dict[str, float]:
    row = {"history_hours": len(series)}
    if not len(series):
        return row
    row["close"] = float(series.close[-1])
    log_prices = np.log(np.asarray(series.close, dtype=np.float64))
    returns = np.diff(log_prices)
    ctx = Context(prec=50)
    end = Decimal(str(row["close"]))
    for hours in (4, 24, 72, 120, 168, 720, 2160):
        if len(returns) < hours:
            continue
        tail = returns[-hours:]
        # Compare quoted decimal endpoints before rounding to float. Equal
        # decimal ratios tie, while a small but real tick retains its sign.
        ratio = ctx.divide(end, Decimal(str(float(series.close[-hours-1]))))
        if Decimal("0.5") <= ratio <= 2:
            change = math.log1p(float(ctx.subtract(ratio, Decimal(1))))
        else:
            scaled = float(ratio)
            change = (math.log(scaled) if 0 < scaled < math.inf
                      else float(log_prices[-1] - log_prices[-hours-1]))
        row[f"log_return_{hours}h"] = change
        momentum = normalized_momentum(tail)
        if momentum is None:
            continue
        row[f"momentum_{hours}h"] = momentum
        if hours in WINDOWS_HOURS["F8"]:
            row[f"sigma_{hours}h"] = float(tail.std(ddof=1))
        if hours in WINDOWS_HOURS["F7"]:
            prices = series.close[-hours - 1:].astype(np.float64)
            path = float(np.abs(np.diff(prices)).sum())
            if path > 0 and math.isfinite(path):
                er = abs(float(prices[-1] - prices[0])) / path
                row[f"er_{hours}h"] = er
                row[f"signed_er_{hours}h"] = float(np.sign(momentum)) * er
    if "momentum_24h" in row and len(returns) >= 48:
        previous = normalized_momentum(returns[-48:-24])
        if previous is not None:
            row["acceleration"] = row["momentum_24h"] - previous
    if "sigma_24h" in row and "sigma_168h" in row:
        shift = abs(math.log((row["sigma_24h"] + EPSILON) / (row["sigma_168h"] + EPSILON)))
        row["volatility_shift"] = shift
        row["signed_stability"] = row["momentum_24h"] / (1.0 + shift)
    return row


def _participation(series: OHLCVSeries, row: dict[str, float], unavailable: str) -> str:
    """Use exchange taker-buy base volume, never infer the aggressor from price."""
    if series.taker_buy_volume is None:
        return "MISSING_TAKER_SIDE"
    if len(series) < (RVOL_HISTORY + 1) * max(WINDOWS_HOURS["F6"]):
        return unavailable
    for h in WINDOWS_HOURS["F6"]:
        volume = series.volume[-(RVOL_HISTORY + 1) * h:].astype(np.float64)
        taker = series.taker_buy_volume[-h:].astype(np.float64)
        if not np.isfinite(taker).all() or np.any(taker < 0) or np.any(taker > volume[-h:]):
            return "INVALID_TAKER_VOLUME"
        buckets = volume.reshape(RVOL_HISTORY + 1, h).sum(axis=1)
        median = float(np.median(buckets[:-1]))
        if not np.isfinite(buckets).all() or median <= 0:
            return "INVALID_VOLUME"
        imbalance = 2.0 * float(taker.sum() / buckets[-1]) - 1.0
        rvol = float(buckets[-1]) / median
        if not math.isfinite(rvol):
            return "INVALID_VOLUME"
        row[f"imbalance_{h}h"] = imbalance
        row[f"rvol_{h}h"] = rvol
        row[f"flow_{h}h"] = imbalance * rvol
        row[f"aligned_flow_{h}h"] = float(np.sign(row[f"log_return_{h}h"])) * imbalance * rvol
    return "OK"


def _daily_returns(series: OHLCVSeries) -> np.ndarray:
    # Walk backwards from the last complete UTC day, retaining one anchoring close.
    return np.diff(np.log(np.asarray(series.close[::-24][::-1], dtype=np.float64)))


def lagged_residuals(
    asset: np.ndarray, market: np.ndarray, row: dict[str, float], unavailable: str, *,
    hourly: bool = False,
) -> str:
    """Daily 60/40 observations or hourly 30 days, ending before each residual."""
    train, minimum = (720, 720) if hourly else (BETA_HISTORY, MIN_BETA_HISTORY)
    windows, unit = ((4, 12, 24), "h") if hourly else ((7, 30), "d")
    n = min(len(asset), len(market))
    if n <= minimum:
        return unavailable
    asset, market = asset[-n:], market[-n:]
    if not np.isfinite(asset).all() or not np.isfinite(market).all():
        return "INVALID_OBSERVATION"
    errors = []
    for t in range(max(minimum, n - max(windows)), n):
        start = max(0, t - train)
        x, y = market[start:t], asset[start:t]
        dx, dy = x - x.mean(), y - y.mean()
        ss = float(dx @ dx)
        if ss / (len(x) - 1) <= 1e-16:
            return "LOW_BENCHMARK_VARIANCE"
        beta = float(dx @ dy) / ss
        intercept = float(y.mean() - beta * x.mean())
        errors.append(float(asset[t] - intercept - beta * market[t]))
        if t == n - 1:
            fit_errors = dy - beta * dx
            row["beta"] = beta
            row["beta_n"] = len(x)
            row["beta_se"] = math.sqrt(float(fit_errors @ fit_errors) / ((len(x) - 2) * ss))
            row["intercept"] = intercept
    if len(errors) < max(windows):
        return unavailable
    if float(np.std(errors, ddof=1)) <= EPSILON:
        return "NO_RESIDUAL_VARIATION"
    for window in windows:
        row[f"residual_{window}{unit}"] = math.fsum(errors[-window:])
    return "OK"


def _classifications(
    names: Sequence[str], rows: Sequence[SectorMembership], as_of: int
) -> dict[str, dict[str, SectorMembership]]:
    active: dict[str, dict[str, SectorMembership]] = {s: {} for s in names}
    for row in rows:
        if row.symbol not in active or row.available_at_ms > as_of or row.effective_from_ms > as_of:
            continue
        if row.effective_until_ms is not None and row.effective_until_ms <= as_of:
            continue
        if row.sector in active[row.symbol]:
            raise ValueError("AMBIGUOUS_CLASSIFICATION_VINTAGE")
        active[row.symbol][row.sector] = row
    return active


def _sectors(
    details: dict[str, dict[str, float]],
    membership: dict[str, dict[str, SectorMembership]],
    method: str,
) -> dict[str, float | None]:
    """Exclude the target from peer scores, peer standardization and the market mean."""
    breadth = {}
    for h in WINDOWS_HOURS["F4"]:
        key = f"momentum_{h}h"
        market = {s: d[key] for s, d in details.items() if key in d}
        breadth[f"{h}h"] = sum(v > 0 for v in market.values()) / len(market) if market else None
        for s in market:
            if not membership[s]:
                continue
            peers = standardize({p: v for p, v in market.items() if p != s}, method=method)
            if not peers:
                continue
            market_mean = math.fsum(peers.values()) / len(peers)
            weight_sum = math.fsum(entry.weight for entry in membership[s].values())
            relative = 0.0
            positive = 0.0
            for group, entry in sorted(membership[s].items()):
                members = [p for p in peers if group in membership[p]]
                if len(members) < MIN_SECTOR_PEERS:
                    break  # no silent renormalization around a missing sector
                weight = entry.weight / weight_sum
                relative += weight * (math.fsum(peers[p] for p in members) / len(members) - market_mean)
                positive += weight * sum(market[p] > 0 for p in members) / len(members)
            else:
                details[s][f"sector_relative_{h}h"] = relative
                details[s][f"sector_breadth_{h}h"] = positive
    return breadth


def compute_factor_frame(
    series_by_symbol: Mapping[str, OHLCVSeries],
    as_of_ms: int,
    *,
    benchmark: str = "BTCUSDT",
    sectors: Sequence[SectorMembership] = (),
    snapshot_sha256: str | None = None,
    standardization: str = "rank",
    daily_closes: Sequence[DailyClose] | None = None,
) -> FactorFrame:
    """Compute one daily snapshot on eligible, availability-filtered hourly series.

    Inputs after the UTC day boundary never enter the fingerprint or calculations.
    Missing benchmark, history, aggressor data or sectors disable only dependent
    features. The optional upstream fingerprint must describe the same vintage.
    """
    if not isinstance(as_of_ms, Integral) or isinstance(as_of_ms, bool) or as_of_ms < 0:
        raise ValueError("INVALID_DECISION_TIME")
    as_of_ms = int(as_of_ms)
    end = as_of_ms // DAY_MS * DAY_MS
    if snapshot_sha256 is not None and (
        len(snapshot_sha256) != 64 or set(snapshot_sha256) - set("0123456789abcdef")
    ):
        raise ValueError("INVALID_SNAPSHOT_SHA256")
    names = sorted(series_by_symbol)
    if not benchmark.strip() or any(not s.strip() for s in names):
        raise ValueError("MISSING_SYMBOL_ID")
    membership = _classifications(names, sectors, as_of_ms)
    inputs = {s: _window(series_by_symbol[s], end) for s in names}
    seals = []
    if daily_closes is not None:
        seals = sorted((v for v in daily_closes if v.as_of_ms <= as_of_ms
                        and end - 90 * DAY_MS <= v.end_ms <= end), key=lambda v: v.end_ms)
        if (not seals or len({v.end_ms for v in seals}) != len(seals)
                or seals[-1].end_ms != end or seals[-1].snapshot_sha256 != snapshot_sha256):
            raise ValueError("MISSING_OR_DUPLICATE_DAILY_SEAL")
        if any(not len(inputs[s][0]) or seals[-1].closes.get(s) != float(inputs[s][0].close[-1])
               for s in names):
            raise ValueError("DAILY_SEAL_CLOSE_MISMATCH")
    identity = {
        "version": VERSION, "as_of_ms": as_of_ms, "end_ms": end,
        "standardization": standardization, "benchmark": benchmark, "snapshot": snapshot_sha256,
        "slices": {s: inputs[s][2] for s in names},
        "sectors": [asdict(record) for s in names for _, record in sorted(membership[s].items())],
        "seals": [(v.end_ms, v.as_of_ms, v.snapshot_sha256, dict(v.closes)) for v in seals],
    }
    fingerprint = hashlib.sha256(canonical_json(identity).encode()).hexdigest()
    details = {s: _technical(inputs[s][0]) for s in names}
    values = {s: dict.fromkeys(WINDOWS_HOURS) for s in names}
    status = {s: {} for s in names}
    breadth = _sectors(details, membership, standardization)

    daily = {s: _sealed_returns(seals, s, end) if seals else _daily_returns(inputs[s][0]) for s in names}
    for s in names:
        row = details[s]
        series, unavailable, _ = inputs[s]
        for fid, windows in WINDOWS_HOURS.items():
            status[s][fid] = unavailable if len(series) <= max(windows) else "DEGENERATE_WINDOW"
        if s == benchmark:
            status[s]["F3"] = "SELF_BENCHMARK"
            # Self residuals have no information, but an observable market has unit beta to itself.
            prior = daily[s][-(BETA_HISTORY + 1):-1]
            if len(prior) >= MIN_BETA_HISTORY and prior.var(ddof=1) > 1e-16:
                row.update(beta=1.0, beta_se=0.0, beta_n=len(prior), intercept=0.0)
        elif benchmark not in daily:
            status[s]["F3"] = "MISSING_BENCHMARK"
        else:
            limiting = s if len(daily[s]) <= len(daily[benchmark]) else benchmark
            status[s]["F3"] = lagged_residuals(daily[s], daily[benchmark], row, inputs[limiting][1])
        if not membership[s]:
            status[s]["F4"] = "MISSING_CLASSIFICATION"
        elif "momentum_168h" in row and "momentum_24h" in row:
            status[s]["F4"] = "INSUFFICIENT_SECTOR_PEERS"
        status[s]["F6"] = _participation(series, row, unavailable)

    # Use a common complete-case cross section for all windows of each factor.
    # Status-only risk features retain their native scale and do not imply a side.
    components = {
        "F1": ("momentum_24h", "momentum_72h", "momentum_120h"),
        "F2": ("acceleration",),
        "F3": ("residual_7d", "residual_30d"),
        "F4": ("sector_relative_24h", "sector_relative_168h"),
        "F5": ("momentum_720h", "momentum_2160h"),
        "F6": ("flow_4h", "flow_24h"),
        "F7": ("signed_er_24h", "signed_er_72h"),
        "F8": ("volatility_shift",),
    }
    for fid, keys in components.items():
        eligible = [s for s in names if all(k in details[s] for k in keys)]
        columns = [{s: details[s][key] for s in eligible} for key in keys]
        if fid in ("F1", "F2", "F3", "F5"):
            columns = [standardize(c, method=standardization) for c in columns]
        for s in eligible:
            if all(s in column for column in columns):
                parts = [column[s] for column in columns]
                if fid in ("F1", "F2", "F3", "F5") and standardization == "rank":
                    values[s][fid] = mean_rank_score(parts, len(eligible))
                else:
                    values[s][fid] = math.fsum(parts) / len(parts)
                status[s][fid] = "OK"
            else:
                status[s][fid] = "UNINFORMATIVE_CROSS_SECTION"
    return FactorFrame(as_of_ms, end, benchmark, standardization, fingerprint, values, status, details,
                       breadth, vintage="DAILY_SEALS" if seals else "STATIC_VINTAGE_ONLY")
