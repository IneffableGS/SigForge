"""Synthetic point-in-time factor calculations. No market files or returns are read."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer2_factor.multiscale import (
    DailyClose,
    SectorMembership,
    compute_factor_frame,
    standardize,
)

HOUR = DAY_MS // 24
END = 100 * DAY_MS


def hourly(seed: int, end: int = END, days: int = 91) -> OHLCVSeries:
    rng = np.random.default_rng(seed)
    ts = np.arange(end - days * DAY_MS, end, HOUR, dtype=np.int64)
    returns = rng.normal(seed * 0.00001, 0.002, size=len(ts))
    close = 30 * np.exp(returns.cumsum())
    volume = rng.uniform(1, 15, size=len(ts))
    return OHLCVSeries(
        ts, close, close * 1.01, close * 0.99, close, volume,
        timeframe_minutes=60, taker_buy_volume=volume * rng.random(size=len(ts)),
    )


def test_hourly_returns_momentum_path_and_taker_participation_against_independent_calculations():
    data = universe()
    frame = compute_factor_frame(data, END + 5, sectors=tags(data))
    assert frame.bar_end_ms == END and frame.as_of_ms == END + 5
    assert len(frame.data_sha256) == 64
    symbol = "S00"
    assert set(frame.status[symbol].values()) == {"OK"}
    row = frame.details[symbol]
    series = data[symbol]
    log_returns = np.log(series.close[1:] / series.close[:-1])

    def m(x):
        return sum(x) / (np.sqrt(sum(x * x)) + 1e-12)

    for h in (24, 72, 120, 720, 2160):
        assert row[f"momentum_{h}h"] == pytest.approx(m(log_returns[-h:]), abs=1e-10)
    assert row["acceleration"] == pytest.approx(m(log_returns[-24:]) - m(log_returns[-48:-24]))
    for fid, windows in (("F1", (24, 72, 120)), ("F5", (720, 2160))):
        # A continuous random sample has no ties, so its empirical mid-rank
        # can be verified independently by counting strictly smaller values.
        expected = []
        for h in windows:
            raw = [d[f"momentum_{h}h"] for d in frame.details.values()]
            rank = sum(v < row[f"momentum_{h}h"] for v in raw)
            expected.append(2 * rank / (len(raw) - 1) - 1)
        assert frame.values[symbol][fid] == pytest.approx(np.mean(expected))
    confirmation = []
    for h in (24, 72):
        changes = np.diff(series.close[-h - 1:])
        confirmation.append(float(changes.sum() / np.abs(changes).sum()))
    assert frame.values[symbol]["F7"] == pytest.approx(np.mean(confirmation))
    shift = abs(np.log((log_returns[-24:].std(ddof=1) + 1e-12) / (log_returns[-168:].std(ddof=1) + 1e-12)))
    assert frame.values[symbol]["F8"] == pytest.approx(shift)
    expected_flow = []
    for h in (4, 24):
        volumes = series.volume[-21 * h:].reshape(21, h).sum(axis=1)
        imbalance = 2 * sum(series.taker_buy_volume[-h:]) / volumes[-1] - 1
        rvol = volumes[-1] / np.median(volumes[:-1])
        assert row[f"imbalance_{h}h"] == pytest.approx(imbalance)
        assert row[f"rvol_{h}h"] == pytest.approx(rvol)
        expected_flow.append(imbalance * rvol)
    assert frame.values[symbol]["F6"] == pytest.approx(np.mean(expected_flow))


@pytest.mark.parametrize("periods", [70, 75, 90])
def test_daily_residuals_use_only_the_preceding_complete_days(periods):
    panel = {s: data.slice(-periods * 24 - 1) for s, data in universe(4).items()}
    result = compute_factor_frame(panel, END)
    assert result.status["BTCUSDT"]["F3"] == "SELF_BENCHMARK"
    assert result.values["BTCUSDT"]["F3"] is None
    market = np.diff(np.log(panel["BTCUSDT"].close[::24]))
    y = np.diff(np.log(panel["S01"].close[::24]))
    residuals = []
    for t in range(periods - 30, periods):
        x = market[max(0, t - 60):t]
        design = np.column_stack((np.ones_like(x), x))
        coefficients = np.linalg.lstsq(design, y[max(0, t - 60):t], rcond=None)[0]
        residuals.append(y[t] - coefficients @ [1, market[t]])
    row = result.details["S01"]
    assert row["beta"] == pytest.approx(coefficients[1])
    assert row["intercept"] == pytest.approx(coefficients[0])
    assert row["beta_se"] > 0
    assert row["residual_7d"] == pytest.approx(sum(residuals[-7:]), abs=1e-12)
    assert row["residual_30d"] == pytest.approx(sum(residuals), abs=1e-12)
    assert result.status["S01"]["F3"] == "OK"
    # The most recent shock is out-of-sample for the latest coefficient.
    for price in ("open", "close", "high", "low"):
        col = getattr(panel["S01"], price).copy()
        col[-1] *= 1.05
        panel["S01"] = replace(panel["S01"], **{price: col})
    changed = compute_factor_frame(panel, END)
    assert changed.details["S01"]["beta"] == row["beta"]
    assert changed.details["S01"]["residual_7d"] - row["residual_7d"] == pytest.approx(np.log(1.05))


def test_warmup_flat_prices_missing_benchmark_and_flat_benchmark_cannot_make_scores():
    data = universe(4)
    s = data["S00"]
    data["S00"] = s.slice(-70 * 24)
    flat = np.ones_like(s.close) * 10
    data["S01"] = replace(s, open=flat, high=flat, low=flat, close=flat)
    data["S02"] = replace(data["S02"], taker_buy_volume=None)
    data["S03"] = replace(data["S03"], taker_buy_volume=2 * s.volume)
    frame = compute_factor_frame(data, END)
    assert frame.status["S00"]["F3"] == "WARMUP"
    assert frame.status["S00"]["F5"] == "WARMUP"
    assert frame.status["S01"]["F7"] == "DEGENERATE_WINDOW"
    assert frame.values["S01"]["F1"] is None
    assert frame.values["S01"]["F8"] is None
    assert frame.status["S02"]["F6"] == "MISSING_TAKER_SIDE"
    assert frame.status["S03"]["F6"] == "INVALID_TAKER_VOLUME"
    assert frame.status["S03"]["F4"] == "MISSING_CLASSIFICATION"
    data.pop("BTCUSDT")
    assert compute_factor_frame(data, END).status["S02"]["F3"] == "MISSING_BENCHMARK"
    data["BTCUSDT"] = data["S01"]
    assert compute_factor_frame(data, END).status["S02"]["F3"] == "LOW_BENCHMARK_VARIANCE"


def test_data_and_classification_prefixes_exclude_future_and_preserve_identity():
    data = universe(6)
    classification = tags(data)
    for days in (25, 9, 3, 1):
        end = END - days * DAY_MS
        prefix = {s: bars.slice(0, -24 * days) for s, bars in data.items()}
        expected = compute_factor_frame(prefix, end, sectors=classification)
        appended = compute_factor_frame(data, end, sectors=classification)
        assert appended == expected
        future = replace(data["S01"], close=data["S01"].close.copy())
        future.close[-24 * days:] = np.nan
        later = classification + (
            SectorMembership("S01", "future", end - 1, end + 1, "delayed"),
            SectorMembership("S02", "future", end + 1, end - 1, "scheduled"),
            SectorMembership("S03", "expired", end - 2, end - 1, "old", end),
        )
        assert compute_factor_frame({**data, "S01": future}, end, sectors=later) == expected
    assert compute_factor_frame(dict(reversed(data.items())), END, sectors=classification[::-1]) == (
        compute_factor_frame(data, END, sectors=classification)
    )
    base = compute_factor_frame(data, END)
    assert base.data_sha256 != compute_factor_frame(data, END, snapshot_sha256="f" * 64).data_sha256
    assert base.data_sha256 != compute_factor_frame(data, END, sectors=classification).data_sha256


def test_sector_excludes_target_from_standardization_and_requires_three_other_members():
    series = universe(9)
    labels = tags(series)
    result = compute_factor_frame(series, END, sectors=labels)
    target = "S01"
    assert result.status[target]["F4"] == "OK"
    changed = compute_factor_frame({**series, target: hourly(999)}, END, sectors=labels)
    assert result.values[target]["F4"] == changed.values[target]["F4"]
    assert result.details[target]["sector_breadth_24h"] == changed.details[target]["sector_breadth_24h"]
    few = tuple(SectorMembership(s, "small", 0, 0, "test") for s in (target, "S00", "S02"))
    multi = compute_factor_frame(series, END, sectors=labels + few)
    assert multi.status[target]["F4"] == "INSUFFICIENT_SECTOR_PEERS"
    assert multi.values[target]["F4"] is None
    assert multi.breadth == result.breadth
    # A second fully covered tag retains its stated relative weight.
    extra = few + (SectorMembership("S03", "small", 0, 0, "test"),)
    hybrid = compute_factor_frame(series, END, sectors=labels + extra)
    other = compute_factor_frame(series, END, sectors=extra)
    assert hybrid.values[target]["F4"] == pytest.approx(
        (result.values[target]["F4"] + other.values[target]["F4"]) / 2
    )
    with pytest.raises(ValueError, match="AMBIGUOUS"):
        compute_factor_frame(series, END, sectors=labels + (labels[0],))


def test_hourly_integrity_bad_values_and_missing_hour_break_dependent_windows():
    data = universe(4)
    bars = data["S00"]
    keep = np.arange(len(bars)) != len(bars) - 140
    names = ("ts", "open", "high", "low", "close", "volume", "taker_buy_volume")
    data["S00"] = replace(bars, **{name: getattr(bars, name)[keep] for name in names})
    data["S01"].volume[-20] = 0.0
    data["S02"] = data["S02"].slice(0, -1)
    data["S03"].high[-10] = 0.1
    frame = compute_factor_frame(data, END)
    assert frame.status["S00"]["F1"] == "OK"
    assert frame.status["S00"]["F3"] == "GAP"
    assert frame.status["S00"]["F5"] == "GAP"
    assert frame.status["S01"]["F1"] == "INVALID_BAR"
    assert frame.status["S02"]["F2"] == "STALE"
    assert frame.status["S03"]["F2"] == "INVALID_BAR"
    with pytest.raises(ValueError, match="MISALIGNED"):
        compute_factor_frame({"S": replace(bars, ts=bars.ts - 1)}, END)
    with pytest.raises(ValueError, match="EXPECTED_HOURLY"):
        compute_factor_frame({"S": replace(bars, timeframe_minutes=15)}, END)
    with pytest.raises(ValueError, match="INVALID_SNAPSHOT"):
        compute_factor_frame({}, END, snapshot_sha256="fake")


def universe(n: int = 12) -> dict[str, OHLCVSeries]:
    return {"BTCUSDT": hourly(1), **{f"S{i:02d}": hourly(i + 2) for i in range(n)}}


def sealed_frame(panel, end=END, **kwargs):
    """Synthetic consecutive day vintages independent of bars received after end."""
    seals = []
    for lag in range(90, -1, -1):
        day = end - lag * DAY_MS
        prices = {}
        for symbol, bars in panel.items():
            i = np.searchsorted(bars.ts, day - HOUR)
            if i < len(bars) and bars.ts[i] == day - HOUR:
                prices[symbol] = float(bars.close[i])
        seals.append(DailyClose(day, day, f"{day:064x}", prices))
    return compute_factor_frame(panel, end, daily_closes=seals, snapshot_sha256=seals[-1].snapshot_sha256,
                                **kwargs)


def tags(series: dict[str, OHLCVSeries]) -> tuple[SectorMembership, ...]:
    return tuple(
        SectorMembership(s, f"group_{i % 2}", 0, 0, "synthetic-v1")
        for i, s in enumerate(sorted(series))
    )


def test_average_rank_boundaries_missing_and_constants():
    assert standardize({"C": 5.0, "A": 1.0, "B": 1.0, "D": None}) == {"A": -0.5, "B": -0.5, "C": 1.0}
    assert standardize({"A": 0.0, "B": 0.0}) == {}
    assert standardize({"A": np.nan, "B": 1.0}) == {}
    values = {"a": 0, "b": 2, "c": 100}
    clipped = np.array([0.2, 2.0, 90.2])
    assert list(standardize(values, method="winsor_z").values()) == pytest.approx(
        (clipped - clipped.mean()) / clipped.std(ddof=1)
    )
