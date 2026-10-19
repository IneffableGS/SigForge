"""MOM-1 IC falsifiability contract — focused verification (Post-Gate).

Verifies only the approved contract surface (HG-MOM-1-IC-FALSIFIABILITY):

1. ``both`` direction canonicalization is identity (raw directional IC is
   already canonical; no double normalization).
2. ``long`` / ``short`` / ``neutral`` behaviour is unchanged (regression).
3. The evaluator carries the authoritative **bar timestamp** (never wall-clock)
   and the deriver's daily bucket keys on it.
4. The falsifiable range contract (-0.020, +0.020) holds under identity
   semantics.

These are contract tests, not new research trials: MOM-1 stays one hypothesis /
one declared test cell (``tests_conducted_max = 1``).
"""

from __future__ import annotations

import inspect
from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.alpha.canonical import (
    VALID_DIRECTIONS,
    canonical_ic_value,
    canonicalize_ic_series,
)
from sigforge.layer7_evolution.alpha.claim_stats import (
    decide_falsified,
    evaluate_window,
    normalize_ics,
    window_claim_stats,
)
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
from sigforge.layer7_evolution.alpha.measure import signal_ic_series_with_returns
from sigforge.layer7_evolution.research.evaluator import (
    TradeRecord,
    evaluate_signal_array,
)

MOM1_RANGE = (-0.020, 0.020)

# 1h bars starting 2026-01-01T20:00:00Z so the sampled signals straddle the
# UTC day boundary (t=0..3 on 01-01, t=4..7 on 01-02).
_BASE_MS = int(datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc).timestamp() * 1000)
_CLOSES = [100.0, 101.0, 99.0, 102.0, 98.0, 103.0, 97.0, 104.0, 100.0, 100.0]


def _bars() -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    for i, close in enumerate(_CLOSES):
        open_ = 100.0 if i == 0 else _CLOSES[i - 1]
        bars.append(
            OHLCVBar(
                timestamp=_BASE_MS + i * 3600_000,
                open=open_,
                high=max(open_, close) * 1.001,
                low=min(open_, close) * 0.999,
                close=close,
                volume=1000.0,
            )
        )
    return bars


def _raw_forward_return(index: int) -> float:
    """entry = bars[t+1].open, exit = bars[t+1+horizon].close, horizon = 1."""
    entry = 100.0 if index == 0 else _CLOSES[index]
    return (_CLOSES[index + 2] - entry) / entry


def _mom1_records() -> list[TradeRecord]:
    """MOM-1-like both-direction signals aligned with the realised return sign."""
    bars = _bars()
    signals = [-1 if _raw_forward_return(t) < 0 else 1 for t in range(len(bars) - 2)]
    records: list[TradeRecord] = []
    evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=None,
        horizon=1,
        cost_bps=0.0,
        start_idx=0,
        sampling_interval=1,
        direction_scope="both",
        records=records,
    )
    return records


# --------------------------------------------------------------------------
# 1. both-direction identity canonicalization
# --------------------------------------------------------------------------

def test_both_direction_is_identity_canonicalization() -> None:
    assert "both" in VALID_DIRECTIONS
    for ic in (0.03, -0.03, 0.005, 0.0):
        assert canonical_ic_value(ic, "both") == ic

    series = [0.05, -0.02, 0.0, -0.031]
    assert canonicalize_ic_series(series, "both") == series
    assert normalize_ics(series, "both") == series

    # no auto sign flip: a negative raw IC stays negative
    assert canonical_ic_value(-0.03, "both") < 0

    # the contract carrier accepts the approved vocabulary
    hypothesis = AlphaHypothesis(
        hypothesis_id="MOM-1",
        name="Time-series momentum",
        source="signal:STRAT-MOM-1-SOLUSDT-1H",
        expected_direction="both",
        effective_regime="all",
        falsifiable_ic_range=MOM1_RANGE,
        invalidation_condition="IC inside the noise band for 200+ samples OOS",
    )
    assert hypothesis.expected_direction == "both"


def test_long_short_neutral_behaviour_unchanged() -> None:
    assert canonical_ic_value(-0.03, "long") == -0.03
    assert canonical_ic_value(0.05, "long") == 0.05
    assert canonical_ic_value(-0.03, "short") == 0.03
    assert canonical_ic_value(0.03, "short") == -0.03
    assert canonical_ic_value(-0.03, "neutral") == -0.03
    assert normalize_ics([0.05, -0.02], "short") == [-0.05, 0.02]
    assert canonicalize_ic_series([0.05, -0.02], "long") == [0.05, -0.02]
    assert canonicalize_ic_series([0.05, -0.02], "neutral") == [0.05, -0.02]
    with pytest.raises(ValueError):
        canonical_ic_value(0.1, "sideways")


# --------------------------------------------------------------------------
# 2. authoritative bar timestamp (never wall-clock)
# --------------------------------------------------------------------------

def test_bar_timestamp_is_preserved_on_trade_records() -> None:
    bars = _bars()
    records = _mom1_records()
    assert records, "expected sampled trades"

    for record in records:
        expected = datetime.fromtimestamp(
            bars[record.index].timestamp / 1000, tz=timezone.utc
        ).isoformat()
        assert record.bar_timestamp == expected
        # the signal datetime is the BAR time, not the execution wall clock
        assert record.created_at == record.bar_timestamp
        assert str(record.created_at)[:10] in {"2026-01-01", "2026-01-02"}


def test_return_pct_bridge_exposes_raw_unsigned_forward_return() -> None:
    records = _mom1_records()
    for record in records:
        assert record.return_pct == pytest.approx(
            _raw_forward_return(record.index), abs=1e-12
        )

    # Direction-adjusted P&L and the raw market return disagree in sign for a
    # short: the IC evidence must carry the raw (unsigned) return.
    short_record = next(r for r in records if r.direction == -1)
    assert short_record.net_bps > 0
    assert short_record.return_pct < 0


def test_daily_bucket_alignment_uses_bar_timestamp() -> None:
    records = _mom1_records()
    points, returns = signal_ic_series_with_returns(records)

    assert [p.ts for p in points] == ["2026-01-01", "2026-01-02"]
    assert len(returns) == len(points)
    assert all(p.ic > 0 for p in points)

    wall_clock_day = datetime.now(timezone.utc).isoformat()[:10]
    assert wall_clock_day not in {p.ts for p in points}


# --------------------------------------------------------------------------
# 3. falsifiable range contract under identity semantics
# --------------------------------------------------------------------------

def test_falsifiable_range_contract_matches_claim_plane_default() -> None:
    default = inspect.signature(evaluate_claim).parameters["falsifiable_ic_range"].default
    assert default == MOM1_RANGE


def test_identity_semantics_preserve_falsifiability() -> None:
    policy = ClaimPolicy()
    n = 200

    inside_band = normalize_ics([0.005 + ((i % 11) - 5) * 0.001 for i in range(n)], "both")
    mean_inside = sum(inside_band) / len(inside_band)
    stats_inside = window_claim_stats(inside_band, policy, window_seed=7)
    assert MOM1_RANGE[0] <= mean_inside <= MOM1_RANGE[1]
    assert decide_falsified(stats_inside, mean_inside, MOM1_RANGE) is True

    positive = normalize_ics([0.030 + ((i % 7) - 3) * 0.002 for i in range(n)], "both")
    mean_positive = sum(positive) / len(positive)
    stats_positive = window_claim_stats(positive, policy, window_seed=11)
    assert mean_positive > MOM1_RANGE[1]
    assert stats_positive.ci_lower > 0.0
    assert evaluate_window(stats_positive, mean_positive, MOM1_RANGE, policy) is True
    assert decide_falsified(stats_positive, mean_positive, MOM1_RANGE) is False

    negative = normalize_ics([-0.030 + ((i % 7) - 3) * 0.002 for i in range(n)], "both")
    mean_negative = sum(negative) / len(negative)
    stats_negative = window_claim_stats(negative, policy, window_seed=13)
    assert mean_negative < 0.0
    assert stats_negative.ci_upper < 0.0
    assert decide_falsified(stats_negative, mean_negative, MOM1_RANGE) is True


def test_identity_normalization_equals_raw_directional_ic() -> None:
    records = _mom1_records()
    points, _returns = signal_ic_series_with_returns(records)
    raw = [p.ic for p in points]
    normalized = normalize_ics(raw, "both")
    assert normalized == raw
    assert sum(normalized) / len(normalized) == pytest.approx(sum(raw) / len(raw))
