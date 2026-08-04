# tests/test_alpha_scorecard.py
from dataclasses import asdict
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard, build_scorecard


def test_build_scorecard_from_ics_and_returns():
    ics = [0.05, 0.10, 0.15]           # mean 0.10, ic_ir = 2.0
    returns = [0.01, 0.02, 0.03]        # sharpe(1yr) = 2.0, maxdd = 0.0
    card = build_scorecard(
        hypothesis_id="H01",
        ics=ics,
        window_returns=returns,
        is_oos="OOS",
        periods_per_year=1,
    )
    assert card.hypothesis_id == "H01"
    assert abs(card.ic_mean - 0.10) < 1e-9
    assert abs(card.ic_ir - 2.0) < 1e-9
    assert abs(card.sharpe - 2.0) < 1e-9
    assert card.max_dd == 0.0
    assert card.calmar is None          # maxdd 0 -> calmar None
    assert card.stability == 1.0        # all IC positive
    assert card.sample_n == 3
    assert card.is_oos == "OOS"
    assert card.ic_series == ics  # raw IC evidence carried for Alpha Memory


def test_build_scorecard_empty_is_safe():
    card = build_scorecard(hypothesis_id="H02", ics=[], window_returns=[], is_oos="IS")
    assert card.ic_mean is None
    assert card.ic_ir is None
    assert card.sharpe is None
    assert card.max_dd is None
    assert card.calmar is None
    assert card.stability is None
    assert card.sample_n == 0


def test_scorecard_is_serializable():
    card = build_scorecard(hypothesis_id="H03", ics=[0.1, 0.2], window_returns=[0.01, 0.02], is_oos="IS")
    d = asdict(card)
    assert d["hypothesis_id"] == "H03"
    assert set(d.keys()) == {
        "hypothesis_id", "ic_mean", "ic_ir", "sharpe", "max_dd",
        "calmar", "stability", "decay", "execution_quality", "sample_n", "is_oos", "ic_series",
    }


def test_scorecard_with_execution_quality():
    """Test execution_quality field integration in scorecard."""
    card = build_scorecard(
        hypothesis_id="H04",
        ics=[0.05, 0.10],
        window_returns=[0.01, 0.02],
        is_oos="OOS",
        execution_quality=0.85,
    )
    assert card.execution_quality == 0.85
    assert card.hypothesis_id == "H04"
