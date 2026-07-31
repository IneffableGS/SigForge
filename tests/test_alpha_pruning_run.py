from pathlib import Path

from sigforge.layer7_evolution.alpha.pruning import GateSnapshot, PruningConfig
from sigforge.layer7_evolution.alpha.pruning_run import (
    load_gate_snapshots,
    render_pruning_report,
    run_pruning,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _make_ledger(tmp_path: Path) -> EvaluationLedger:
    return EvaluationLedger(tmp_path / "ledger.db")


def _append_snapshot(ledger: EvaluationLedger, hypothesis_id: str, status: str, seq: int) -> None:
    ledger.append(
        trace_id=f"{hypothesis_id}-{seq}",
        symbol="BTCUSDT",
        kind="alpha_gate_snapshot",
        payload={"hypothesis_id": hypothesis_id, "status": status},
    )


def test_consecutive_killed_produces_dry_run_downgrade(tmp_path):
    ledger = _make_ledger(tmp_path)
    for seq in range(8):
        _append_snapshot(ledger, "h1", "killed", seq)
    for seq in range(8, 10):
        _append_snapshot(ledger, "h1", "passed", seq)

    patch = run_pruning(ledger, PruningConfig())
    assert patch.dry_run is True
    assert "h1" in patch.downgrades
    assert patch.target_file == "sigforge_alpha_status.yaml"


def test_all_passed_produces_empty_downgrades(tmp_path):
    ledger = _make_ledger(tmp_path)
    for seq in range(10):
        _append_snapshot(ledger, "h1", "passed", seq)

    patch = run_pruning(ledger, PruningConfig())
    assert patch.downgrades == []
    assert patch.dry_run is True
    assert "no alpha meets downgrade threshold" in patch.message


def test_apply_true_sets_dry_run_false_but_writes_no_file(tmp_path):
    ledger = _make_ledger(tmp_path)
    for seq in range(8):
        _append_snapshot(ledger, "h1", "killed", seq)
    for seq in range(8, 10):
        _append_snapshot(ledger, "h1", "passed", seq)

    patch = run_pruning(ledger, PruningConfig(), apply=True)
    assert patch.dry_run is False
    assert "h1" in patch.downgrades

    # no yaml/status file was created anywhere under tmp_path or cwd
    assert not (tmp_path / "sigforge_alpha_status.yaml").exists()
    assert list(tmp_path.rglob("sigforge_alpha_status.yaml")) == []
    assert list(tmp_path.rglob("*.yaml")) == []
    assert not Path("sigforge_alpha_status.yaml").exists()


def test_load_gate_snapshots_groups_and_orders(tmp_path):
    ledger = _make_ledger(tmp_path)
    _append_snapshot(ledger, "h1", "killed", 0)
    _append_snapshot(ledger, "h2", "passed", 0)
    _append_snapshot(ledger, "h1", "passed", 1)
    _append_snapshot(ledger, "h2", "killed", 1)
    # a row without hypothesis_id should be skipped
    ledger.append(
        trace_id="noise",
        symbol="BTCUSDT",
        kind="alpha_gate_snapshot",
        payload={"status": "killed"},
    )
    # unrelated kind must be ignored
    ledger.append(
        trace_id="other",
        symbol="BTCUSDT",
        kind="live_alpha",
        payload={"hypothesis_id": "h1", "status": "killed"},
    )

    grouped = load_gate_snapshots(ledger)
    assert set(grouped.keys()) == {"h1", "h2"}
    assert len(grouped["h1"]) == 2
    assert [s.status for s in grouped["h1"]] == ["killed", "passed"]
    assert all(isinstance(s, GateSnapshot) for s in grouped["h1"])
    # created_at is monotonically non-decreasing within group
    assert grouped["h1"][0].created_at <= grouped["h1"][1].created_at


def test_render_report_lines_per_hypothesis(tmp_path):
    ledger = _make_ledger(tmp_path)
    for seq in range(10):
        _append_snapshot(ledger, "h1", "passed", seq)
    from sigforge.layer7_evolution.alpha.pruning import evaluate_pruning

    verdicts = evaluate_pruning(load_gate_snapshots(ledger), PruningConfig())
    report = render_pruning_report(verdicts)
    assert "hypothesis_id" in report
    assert "h1" in report