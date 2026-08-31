"""C4 — production run manifest determinism / reproducibility contract."""
from __future__ import annotations

import json
from pathlib import Path

from sigforge.persistence.manifest import build_run_manifest, reproducible_hash


def _seed(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "schema").mkdir()
    (tmp_path / "config" / "sigforge.yaml").write_text("a: 1\n", encoding="utf-8")
    (tmp_path / "models" / "m1.joblib").write_text("model-bytes", encoding="utf-8")
    (tmp_path / "schema" / "s1.sql").write_text("CREATE TABLE t(x);", encoding="utf-8")
    return tmp_path


def _manifest(root: Path) -> dict:
    return build_run_manifest(
        root=root,
        config_files=("config/sigforge.yaml",),
        model_artifact_dir="models",
        schema_files=("schema/s1.sql",),
        mode="paper",
    )


def test_manifest_reproducible_hash_stable(tmp_path: Path) -> None:
    root = _seed(tmp_path)
    m1 = _manifest(root)
    m2 = _manifest(root)
    assert m1["reproducible_hash"] == m2["reproducible_hash"]
    assert m1["code"]["git_head"] == m2["code"]["git_head"]
    assert "run_id" in m1


def test_manifest_changes_with_config(tmp_path: Path) -> None:
    root = _seed(tmp_path)
    base = _manifest(root)["reproducible_hash"]
    (root / "config" / "sigforge.yaml").write_text("a: 2\n", encoding="utf-8")
    changed = _manifest(root)["reproducible_hash"]
    assert changed != base


def test_reproducible_hash_is_deterministic_bytes() -> None:
    payload = {"a": 1, "b": "x"}
    assert reproducible_hash(payload) == reproducible_hash(dict(payload))
    assert len(reproducible_hash(payload)) == 64


def test_manifest_fields_present(tmp_path: Path) -> None:
    root = _seed(tmp_path)
    m = _manifest(root)
    for key in ("code", "config", "model", "schema", "environment", "mode", "run_id", "reproducible_hash"):
        assert key in m, key
    assert m["mode"] == "paper"
    assert isinstance(m["config"], dict) and m["config"]
    assert isinstance(m["model"], dict) and m["model"]
