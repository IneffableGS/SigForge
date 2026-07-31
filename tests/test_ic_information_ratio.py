import math
from sigforge.layer2_factor.ic import information_ratio


def test_information_ratio_known_series():
    # ics with mean 0.10, sample std (n-1) = 0.05 -> IR = 2.0
    ics = [0.05, 0.10, 0.15]
    ir = information_ratio(ics)
    assert ir is not None
    assert abs(ir - 2.0) < 1e-9


def test_information_ratio_zero_std_returns_none():
    assert information_ratio([0.1, 0.1, 0.1]) is None


def test_information_ratio_too_few_returns_none():
    assert information_ratio([0.1]) is None
    assert information_ratio([]) is None
