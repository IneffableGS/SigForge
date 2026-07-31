from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability


def test_stability_all_same_sign_is_one():
    assert rolling_ic_stability([0.1, 0.2, 0.05, 0.3]) == 1.0


def test_stability_half_flipped():
    # 4 samples: signs +,+,-,-  -> dominant sign count 2/4 = 0.5
    assert abs(rolling_ic_stability([0.1, 0.2, -0.1, -0.3]) - 0.5) < 1e-9


def test_stability_ignores_zeros():
    # zeros excluded; remaining +,+ -> 1.0
    assert rolling_ic_stability([0.0, 0.1, 0.2, 0.0]) == 1.0


def test_stability_too_few_returns_none():
    assert rolling_ic_stability([0.1]) is None
    assert rolling_ic_stability([]) is None
    assert rolling_ic_stability([0.0, 0.0]) is None