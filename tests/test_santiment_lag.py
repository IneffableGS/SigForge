from datetime import date

from sigforge.layer1_data.sources.santiment.lag import compute_lag_days, lag_confidence_multiplier


def test_compute_lag_days():
    assert compute_lag_days(date(2026, 6, 13), today=date(2026, 7, 13)) == 30


def test_lag_confidence_multiplier():
    assert lag_confidence_multiplier(0, floor=0.25) == 1.0
    assert lag_confidence_multiplier(30, floor=0.25) == max(0.25, 1 - 30 / 60)
    assert lag_confidence_multiplier(100, floor=0.25) == 0.25
