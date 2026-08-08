"""Production Hardening Phase 3: small-live data isolation checks."""

from __future__ import annotations

import hashlib

from sigforge.application.data_isolation import (
    data_dir_is_isolated,
    diff_isolation,
    snapshot_isolation,
)


def _write(root, rel, data=b"x"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_snapshot_and_diff_detect_all_changes(tmp_path) -> None:
    root = tmp_path / "repo"
    canonical = _write(root, "data/alpha_lifecycle.db", b"v1")
    before = snapshot_isolation(root)
    assert "data/alpha_lifecycle.db" in before
    assert before["data/alpha_lifecycle.db"]["sha256"] == hashlib.sha256(b"v1").hexdigest()

    canonical.write_bytes(b"v2")
    _write(root, "data/phase13_status.json", b"new")
    after = snapshot_isolation(root)
    diff = diff_isolation(before, after)
    assert diff["changed"] == ["data/alpha_lifecycle.db"]
    assert diff["added"] == ["data/phase13_status.json"]
    assert diff["removed"] == []

    canonical.unlink()
    diff2 = diff_isolation(before, snapshot_isolation(root))
    assert diff2["removed"] == ["data/alpha_lifecycle.db"]


def test_data_dir_isolation_matrix(tmp_path) -> None:
    root = tmp_path
    (root / "data").mkdir(parents=True)
    (root / "data" / "soak_testnet").mkdir(parents=True)

    ok, _ = data_dir_is_isolated(root / "data" / "small_live", root)
    assert ok is True

    for bad in (
        root / "data",
        root / "data" / "soak_testnet",
        root / "data" / "other",
    ):
        ok, reason = data_dir_is_isolated(bad, root)
        assert ok is False, bad
        assert reason

    # A fully external data dir is allowed.
    ok, _ = data_dir_is_isolated(tmp_path / "elsewhere" / "data", root)
    assert ok is True


def test_canonical_patterns_cover_small_live_cwd_leak_paths() -> None:
    from sigforge.application.data_isolation import CANONICAL_REL_PATTERNS

    for pattern in (
        "data/santiment",
        "data/traces",
        "etf_flow",
        "liquidation_rollup.db",
    ):
        assert pattern in CANONICAL_REL_PATTERNS, pattern
