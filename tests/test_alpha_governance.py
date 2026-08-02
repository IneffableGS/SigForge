from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.alpha.governance import evaluate_gate, GateVerdict


def _card(**kw):
    base = dict(
        hypothesis_id="H01", ic_mean=0.05, ic_ir=0.5, sharpe=1.5,
        max_dd=0.10, calmar=0.8, stability=0.9, decay=None,
        execution_quality=0.85,
        sample_n=250, is_oos="IS",
    )
    base.update(kw)
    return AlphaScorecard(**base)


def test_gate_all_pass():
    v = evaluate_gate(_card(), min_sample_n=200)
    assert v.status == "passed"
    assert v.failed_checks == []


def test_gate_low_ic_fails():
    v = evaluate_gate(_card(ic_mean=0.01), min_sample_n=200)
    assert v.status == "killed"
    assert "ic_mean" in v.failed_checks


def test_gate_high_drawdown_fails():
    v = evaluate_gate(_card(max_dd=0.35), min_sample_n=200)
    assert v.status == "killed"
    assert "max_dd" in v.failed_checks


def test_gate_insufficient_sample_is_backlog_not_killed():
    v = evaluate_gate(_card(sample_n=50), min_sample_n=200)
    assert v.status == "backlog"
    assert "sample_n" in v.failed_checks


def test_gate_none_metric_is_backlog():
    v = evaluate_gate(_card(sharpe=None), min_sample_n=200)
    assert v.status == "backlog"
    assert "sharpe" in v.failed_checks