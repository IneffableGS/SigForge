"""Isolated cross-sectional research intent tests, never an execution or return experiment."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.multiscale import compute_factor_frame, standardize
from sigforge.layer7_evolution.research.cross_sectional_momentum import Holding, generate_targets
from tests.test_multiscale import END, tags, universe


def _ordered_frame(n=10):
    panel = universe(n)
    panel.pop("BTCUSDT")
    frame = compute_factor_frame(panel, END)
    details = {s: dict(d) for s, d in frame.details.items()}
    for i, s in enumerate(sorted(panel)):
        details[s].update(
            log_return_120h=n / 2 - 0.5 - i, beta=1.0, beta_se=0.02, sigma_24h=(1 + i) * 0.001,
        )
    return replace(frame, details=details)


def _change(frame, symbols, **values):
    details = {s: dict(d) for s, d in frame.details.items()}
    for s in symbols:
        for key, value in values.items():
            if value is None:
                details[s].pop(key)
            else:
                details[s][key] = value
    return replace(frame, details=details)


def test_cash_long_absolute_and_relative_controls_are_not_authority():
    frame = _ordered_frame()
    holdings = {"S02": Holding(1, END - 1)}
    cash = generate_targets(frame, model="A00_CASH", holdings=holdings)
    assert not cash.weights and cash.exits == ("S02",)
    long = generate_targets(frame, model="A00")
    assert long.weights == dict.fromkeys(frame.values, 0.1)
    absolute = generate_targets(frame, model="A01")
    assert absolute.weights == {s: 0.1 if i < 5 else -0.1 for i, s in enumerate(sorted(frame.values))}
    relative = generate_targets(frame, model="A02")
    assert relative.weights == {"S00": 0.25, "S01": 0.25, "S08": -0.25, "S09": -0.25}
    for result in (cash, long, absolute, relative):
        assert result.authorizes_orders is False
        assert result.risk_status == "NOT_EVALUATED"
        assert result.data_sha256 == frame.data_sha256
        assert result.as_of_ms == END
    # A cross-section's common benchmark shift cannot change its ranks.
    frame = replace(frame, details={s: dict(row, log_return_120h=row["log_return_120h"] - 20)
                                    for s, row in frame.details.items()})
    assert generate_targets(frame, model="A02").weights == relative.weights
    assert generate_targets(frame, model="A02", absolute_filter=True).weights == {"S08": -0.25, "S09": -0.25}
    assert generate_targets(frame, model="A02", variant="LO").weights == {"S00": 0.25, "S01": 0.25}


def test_hysteresis_uses_previous_side_and_integer_ceil_with_exit_priority():
    frame = _ordered_frame(11)
    holding = Holding(1, END - DAY_MS)
    # ceil(20% * 11)=3, ceil(35% * 11)=4.
    held = {
        "S00": holding, "S01": Holding(1, END - 7 * DAY_MS), "S03": holding, "S04": holding,
        "S07": Holding(-1, END - DAY_MS), "S09": holding, "OLD": holding,
    }
    result = generate_targets(frame, model="A02", holdings=held, risk_exits={"S00", "S10"})
    assert set(result.weights) == {"S02", "S03", "S07", "S08"}
    assert result.exits == ("OLD", "S00", "S01", "S04", "S09")
    assert result.reasons["S01"] == "MAX_HOLDING"
    assert result.reasons["S00"] == result.reasons["S10"] == "RISK_EXIT"
    assert result.reasons["S03"] == result.reasons["S07"] == "RETAIN"
    assert result.reasons["S09"] == "EXIT_BEFORE_REVERSAL"
    assert result.reasons["OLD"] == "INELIGIBLE"
    assert result.weights["S07"] < 0


def test_tie_order_symbol_permutations_small_cross_section_and_all_equal():
    frame = _ordered_frame()
    frame = _change(frame, ["S01"], log_return_120h=frame.details["S02"]["log_return_120h"])
    result = generate_targets(frame, model="A02")
    assert "S01" in result.weights and "S02" not in result.weights
    assert generate_targets(replace(frame, values=dict(reversed(frame.values.items()))), model="A02") == result
    assert generate_targets(_ordered_frame(4), model="A02").status == "INSUFFICIENT_CROSS_SECTION"
    frame = _change(frame, frame.values, log_return_120h=0.1)
    no_info = generate_targets(frame, model="A02")
    assert not no_info.weights and no_info.status == "UNINFORMATIVE_CROSS_SECTION"


def test_equal_minimal_score_missing_beta_and_direction_confirmation():
    data = universe()
    frame = compute_factor_frame(data, END)
    allowed = [s for s in data if s != frame.benchmark]
    first, residual = (standardize({s: frame.values[s][fid] for s in allowed}) for fid in ("F1", "F3"))
    result = generate_targets(frame)
    assert result.status == "OK" and result.model == "A07"
    assert result.scores == pytest.approx({s: (first[s] + residual[s]) / 2 for s in allowed})
    assert result.reasons["BTCUSDT"] == "SELF_BENCHMARK"
    assert generate_targets(frame, model="A03").status == "OK"
    assert generate_targets(frame, model="A04").scores == residual
    confirmation = generate_targets(frame, model="A07_ER")
    assert set(confirmation.contributions["S01"]) == {"F1", "F3", "F7"}
    data.pop("BTCUSDT")
    no_benchmark = compute_factor_frame(data, END)
    assert generate_targets(no_benchmark, model="A03").weights
    blocked = generate_targets(no_benchmark, holdings={"S01": Holding(1, END - 1)})
    assert blocked.status == "INSUFFICIENT_DATA" and not blocked.scores and not blocked.weights
    assert blocked.exits == ("S01",)
    assert blocked.reasons["S01"] == "F3:MISSING_BENCHMARK"


def test_eight_factor_reference_is_exactly_comparable_and_cannot_drop_inputs():
    data = universe()
    frame = compute_factor_frame(data, END, sectors=tags(data))
    ref = generate_targets(frame, model="A05")
    equal = generate_targets(frame, model="A06")
    grouped = generate_targets(frame, model="A07_GROUPS")
    assert ref.status == equal.status == grouped.status == "OK"
    assert set(ref.scores) == set(equal.scores) == set(data) - {frame.benchmark}
    original = (25, 20, 15, 10, 5, 10, 10, 5)
    for s in ref.scores:
        for i, w in enumerate(original, 1):
            assert ref.contributions[s][f"F{i}"] == pytest.approx(equal.contributions[s][f"F{i}"] * 8 * w / 100)
        assert ref.scores[s] == pytest.approx(sum(ref.contributions[s].values()))
        assert "F8" not in grouped.contributions[s]
        assert grouped.contributions[s]["F6"] == pytest.approx(2 * equal.contributions[s]["F6"])
    assert ref.contributions["S00"]["F8"] == pytest.approx(
        0.05 * standardize({s: frame.details[s]["signed_stability"] for s in ref.scores})["S00"]
    )
    data["S01"] = replace(data["S01"], taker_buy_volume=None)
    for incomplete in (compute_factor_frame(data, END, sectors=tags(data)), compute_factor_frame(data, END)):
        for model in ("A05", "A06", "A07_GROUPS"):
            blocked = generate_targets(incomplete, model=model)
            assert blocked.status == "BLOCKED_INCOMPLETE_FACTORS" and not blocked.weights
        assert generate_targets(incomplete).status == "OK"


def test_inverse_volatility_and_beta_shrinkage_preserve_sign_and_cash():
    frame = _ordered_frame()
    result = generate_targets(frame, model="A02", weighting="inverse_vol")
    assert max(map(abs, result.weights.values())) <= 0.25
    assert sum(map(abs, result.weights.values())) <= 1
    assert result.weights["S08"] / result.weights["S09"] == pytest.approx(10 / 9)
    frame = _change(frame, ["S00", "S01"], beta=2.0)
    neutral = generate_targets(frame, model="A02", variant="BN")
    assert neutral.status == "OK"
    assert neutral.weights == {"S00": 0.125, "S01": 0.125, "S08": -0.25, "S09": -0.25}
    assert neutral.beta_exposure == pytest.approx(0, abs=1e-12)
    assert neutral.beta_se_bound == pytest.approx(0.015)
    frame = _change(frame, ["S00", "S01"], beta=-1.0)
    assert generate_targets(frame, model="A02", variant="BN").status == "BLOCKED_BETA_NEUTRALITY"
    frame = _change(frame, ["S00"], beta=np.nan)
    assert generate_targets(frame, model="A02", variant="BN").status == "BLOCKED_BETA_ESTIMATE"
    frame = _change(frame, ["S00"], sigma_24h=None)
    assert generate_targets(frame, model="A02", weighting="inverse_vol").status == "BLOCKED_VOLATILITY"


def test_disabled_enhancement_and_invalid_controls_never_fall_back_to_long_short():
    frame = _ordered_frame()
    blocked = generate_targets(frame, model="A02", variant="REGIME",
                               holdings={"S00": Holding(1, END - 1)}, risk_exits=["S00"])
    assert blocked.status == "BLOCKED_REGIME_EVIDENCE"
    assert blocked.exits == ("S00",) and not blocked.weights
    assert blocked.reasons["S00"] == "RISK_EXIT"
    with pytest.raises(ValueError, match="UNKNOWN_MOMENTUM"):
        generate_targets(frame, model="UNAPPROVED")
    with pytest.raises(ValueError, match="UNSUPPORTED_MOMENTUM"):
        generate_targets(frame, weighting="kelly")
    with pytest.raises(ValueError, match="FUTURE_HOLDING"):
        generate_targets(frame, holdings={"S00": Holding(1, END + 1)})
    with pytest.raises(ValueError, match="INVALID_HOLDING_SIDE"):
        Holding(True, END)
    with pytest.raises(ValueError, match="INVALID_BENCHMARK_OVERRIDE"):
        generate_targets(frame, model="A00", weighting="inverse_vol")


def test_future_price_and_taker_corruption_cannot_change_prior_candidates():
    panel = universe()
    t = END - 3 * DAY_MS
    previous = {s: bars.slice(0, -72) for s, bars in panel.items()}
    expected = generate_targets(compute_factor_frame(previous, t))
    assert expected.weights
    panel["S01"].close[-72:] = np.nan
    panel["BTCUSDT"].taker_buy_volume[-72:] = -1
    assert generate_targets(compute_factor_frame(panel, t)) == expected
