from sigforge.layer7_evolution.alpha.pruning import (
    GateSnapshot,
    PruningConfig,
    PruningVerdict,
    evaluate_pruning,
)


def _snaps(hypothesis_id: str, statuses: list[str]) -> list[GateSnapshot]:
    """Build snapshots with monotonically increasing created_at from statuses."""
    return [
        GateSnapshot(
            hypothesis_id=hypothesis_id,
            status=status,
            created_at=f"2026-07-31T00:{idx:02d}:00Z",
        )
        for idx, status in enumerate(statuses)
    ]


def test_insufficient_samples_never_downgrades():
    # 4 snapshots all killed, but window has < min_kill_count (6) samples
    snaps = {"h1": _snaps("h1", ["killed"] * 4)}
    verdicts = evaluate_pruning(snaps, PruningConfig())
    assert len(verdicts) == 1
    v = verdicts[0]
    assert v.should_downgrade is False
    assert v.kill_count == 4
    assert v.sample_in_window == 4
    assert "insufficient samples" in v.reason


def test_single_killed_does_not_downgrade():
    # 10 samples, only 1 killed -> count 1 < 6, ratio 0.1 < 0.6
    statuses = ["killed"] + ["passed"] * 9
    verdicts = evaluate_pruning({"h1": _snaps("h1", statuses)}, PruningConfig())
    v = verdicts[0]
    assert v.should_downgrade is False
    assert v.kill_count == 1
    assert v.sample_in_window == 10


def test_kill_count_reaches_min_triggers_downgrade():
    # exact numeric assertion: 8 killed / 10 window, ratio 0.80
    statuses = ["killed"] * 8 + ["passed"] * 2
    verdicts = evaluate_pruning({"h1": _snaps("h1", statuses)}, PruningConfig())
    v = verdicts[0]
    assert v.should_downgrade is True
    assert v.kill_count == 8
    assert v.sample_in_window == 10
    assert "8/10 killed in window" in v.reason


def test_ratio_triggers_at_count_boundary():
    # window=7, min_kill_count=6, kill_ratio=0.6
    # 5 killed / 7 -> count 5 < 6 (no count trigger),
    # ratio 5/7 = 0.714 >= 0.6 (ratio trigger) -> should_downgrade True
    config = PruningConfig(window=7, min_kill_count=6, kill_ratio=0.6)
    statuses = ["killed"] * 5 + ["passed"] * 2
    verdicts = evaluate_pruning({"h1": _snaps("h1", statuses)}, config)
    v = verdicts[0]
    assert v.kill_count == 5
    assert v.sample_in_window == 7
    assert v.should_downgrade is True
    assert abs(5 / 7 - 0.7142857) < 1e-6
    assert "ratio 0.71 >= 0.60" in v.reason


def test_only_recent_window_counts():
    # 6 early killed then 10 recent passed; window=10 keeps only the passed tail
    statuses = ["killed"] * 6 + ["passed"] * 10
    verdicts = evaluate_pruning({"h1": _snaps("h1", statuses)}, PruningConfig())
    v = verdicts[0]
    assert v.sample_in_window == 10
    assert v.kill_count == 0
    assert v.should_downgrade is False


def test_ordering_by_created_at_independent_of_input_order():
    # scramble input order; recent (higher created_at) all passed
    snaps = [
        GateSnapshot("h1", "passed", "2026-07-31T00:15:00Z"),
        GateSnapshot("h1", "killed", "2026-07-31T00:01:00Z"),
        GateSnapshot("h1", "passed", "2026-07-31T00:14:00Z"),
        GateSnapshot("h1", "killed", "2026-07-31T00:02:00Z"),
    ]
    # window=2 -> two most recent are the two passed
    config = PruningConfig(window=2, min_kill_count=2, kill_ratio=0.6)
    verdicts = evaluate_pruning({"h1": snaps}, config)
    v = verdicts[0]
    assert v.sample_in_window == 2
    assert v.kill_count == 0
    assert v.should_downgrade is False


def test_multiple_hypotheses_one_verdict_each():
    snaps = {
        "h1": _snaps("h1", ["killed"] * 8 + ["passed"] * 2),
        "h2": _snaps("h2", ["passed"] * 10),
    }
    verdicts = evaluate_pruning(snaps, PruningConfig())
    assert len(verdicts) == 2
    by_id = {v.hypothesis_id: v for v in verdicts}
    assert by_id["h1"].should_downgrade is True
    assert by_id["h2"].should_downgrade is False
    assert all(isinstance(v, PruningVerdict) for v in verdicts)