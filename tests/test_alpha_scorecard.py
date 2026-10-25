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
        # HG-AUDIT-1025-05: annualized metrics, None unless horizon + spacing are known
        "sharpe_annualized", "calmar_annualized", "annualization",
    }
    assert d["sharpe_annualized"] is None and d["annualization"]["basis"] == "UNKNOWN"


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


def test_annualized_metrics_thin_overlapping_samples():
    from sigforge.layer7_evolution.alpha.scorecard import annualized_metrics
    from sigforge.layer2_forecast.risk_metrics import sharpe

    rets = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.005, 0.01, -0.002, 0.012, 0.004, -0.003]
    # 24h returns sampled every 4h overlap 6x: keep every 6th return, one per day.
    ann = annualized_metrics(rets, horizon_hours=24, spacing_hours=4)
    assert (ann["basis"], ann["thinning_step"], ann["samples_used"]) == ("non_overlapping", 6, 2)
    assert ann["sharpe_annualized"] == sharpe(rets[::6], periods_per_year=365)
    # Non-overlapping 4h returns on a 4h grid: every sample, 2190 periods a year.
    ann4 = annualized_metrics(rets, horizon_hours=4, spacing_hours=4)
    assert ann4["thinning_step"] == 1 and ann4["periods_per_year"] == 2190
    assert ann4["sharpe_annualized"] == sharpe(rets, periods_per_year=2190)


def test_annualized_metrics_unknown_frequency_is_never_guessed():
    from sigforge.layer7_evolution.alpha.scorecard import annualized_metrics

    assert annualized_metrics([0.01, 0.02], horizon_hours=None, spacing_hours=4)["basis"] == "UNKNOWN"
    card = build_scorecard(hypothesis_id="H", ics=[0.1, 0.2], window_returns=[0.01, 0.02, -0.01],
                           is_oos="OOS", return_horizon_hours=4, sample_spacing_hours=4)
    assert card.sharpe_annualized is not None
    assert card.sharpe == build_scorecard(hypothesis_id="H", ics=[0.1, 0.2],
                                          window_returns=[0.01, 0.02, -0.01], is_oos="OOS").sharpe
