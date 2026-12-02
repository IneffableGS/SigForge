"""Monday universe quality gate and the 10% intraday leverage cap (owner 2026-11-30)."""
import pytest

from sigforge.application.universe_quality import (
    DailyBar,
    UniverseQuality,
    apply_intraday_leverage_cap,
    eligible,
    intraday_ranges,
)

SPEC = UniverseQuality(
    min_quote_volume_usdt=50_000_000,
    max_median_daily_range=0.08,
    max_median_wick_ratio=0.62,
    lookback_days=14,
    volume_days=7,
    min_history_days=90,
)


def _bar(i: int, *, open_=9.92, high=10.05, low=9.90, quote=80_000_000.0, complete=True) -> DailyBar:
    """A 1.5% day whose body is most of the range (wick share about 47%)."""
    return DailyBar(day=f"2026-01-{(i % 28) + 1:02d}", open=open_, high=high, low=low, close=10.0,
                    quote_volume=quote, complete=complete)


def _history(**kw) -> list[DailyBar]:
    return [_bar(i, **kw) for i in range(90)]


def test_a_liquid_calm_contract_passes():
    ok, why = eligible(_history(), SPEC)
    assert ok and why == ""


def test_thin_volume_new_listing_wide_range_and_wick_dominated_fail():
    assert eligible(_history(quote=1_000_000), SPEC)[0] is False
    assert eligible(_history()[:40], SPEC)[0] is False
    assert eligible(_history(high=12.0, low=8.0), SPEC)[0] is False
    wicky = _history(open_=10.0, high=10.3, low=9.7)  # 6% range (under the 8% gate) but the whole range is wick
    ok, why = eligible(wicky, SPEC)
    assert ok is False and "wick" in why


def test_a_day_wider_than_10_percent_caps_leverage_and_an_unknown_range_does_too():
    calm = _history()
    wide = _history()
    wide[-1] = DailyBar("2026-06-01", 10.0, 10.6, 9.4, 10.0, 80_000_000.0, True)
    assert max(intraday_ranges(wide)) == pytest.approx(0.12)
    capped, binding = apply_intraday_leverage_cap(28, intraday_ranges(wide), trigger=0.10, cap=10)
    assert (capped, binding) == (10, "INTRADAY_RANGE_CAP")
    kept, none = apply_intraday_leverage_cap(28, intraday_ranges(calm), trigger=0.10, cap=10)
    assert kept == 28 and none is None
    unknown, why = apply_intraday_leverage_cap(28, [], trigger=0.10, cap=10)
    assert (unknown, why) == (10, "RANGE_UNKNOWN_CAP")
    forming = list(calm)
    forming.append(DailyBar("2026-06-02", 10.0, 11.0, 9.5, 10.2, 0.0, False))
    assert apply_intraday_leverage_cap(16, intraday_ranges(forming), trigger=0.10, cap=10)[0] == 10
