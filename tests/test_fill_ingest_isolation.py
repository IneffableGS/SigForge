"""Sprint 1 S1-A: fill-ingest config/data isolation (RED tests).

Production behavior proved:
- ``fill-ingest`` must accept and honor explicit ``--config-dir/--data-dir``.
- Running fill-ingest against a temp data dir must never touch canonical
  repo data (chroma, evaluation ledger, signal bridge).
- ``with_memory=False`` must never create a Chroma store/directory.
- SignalBridge resolution must have exactly one convention per profile.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from pathlib import Path
from types import SimpleNamespace

from sigforge.application import factory
from sigforge.cli import admin as admin_mod


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fake_canonical(root: Path) -> dict[str, Path]:
    files = {
        "data/sigforge_chroma/chroma.sqlite3": b"canonical-chroma",
        "data/sigforge_signals.db": b"canonical-signals",
        "data/sigforge_evaluation.db": b"canonical-eval",
    }
    out: dict[str, Path] = {}
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        out[rel] = p
    return out


def _args(**overrides) -> SimpleNamespace:
    base = {
        "live": False,
        "testnet": False,
        "json": False,
        "config_dir": "config/soak_demo",
        "data_dir": "data/soak_testnet_v2",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _admin_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin_group = sub.add_parser("admin")
    admin_sub = admin_group.add_subparsers(dest="admin_cmd")
    admin_mod.register_admin_parsers(admin_sub)
    return parser


def test_fill_ingest_parser_has_dirs_and_defaults() -> None:
    parser = _admin_parser()
    ns = parser.parse_args(["admin", "fill-ingest"])
    assert ns.config_dir == "config/soak_demo"
    assert ns.data_dir == "data/soak_testnet_v2"
    assert not hasattr(ns, "paper")  # dead flag removed


def test_fill_ingest_explicit_dirs_do_not_touch_canonical(monkeypatch, tmp_path) -> None:
    canonical_root = tmp_path / "repo"
    canonical = _fake_canonical(canonical_root)
    before = {rel: _sha256(p) for rel, p in canonical.items()}

    run_dir = tmp_path / "run"
    config_dir = Path(__file__).resolve().parents[1] / "config" / "soak_demo"
    monkeypatch.chdir(canonical_root)

    rc = asyncio.run(
        admin_mod.cmd_fill_ingest(
            _args(config_dir=str(config_dir), data_dir=str(run_dir))
        )
    )

    assert rc == 0
    after = {rel: _sha256(p) for rel, p in canonical.items()}
    assert after == before
    existing = sorted(
        p.relative_to(canonical_root).as_posix()
        for p in canonical_root.rglob("*")
        if p.is_file()
    )
    assert existing == sorted(before)
    # bridge + ledger created under the explicit run dir, never canonical.
    assert (run_dir / "sigforge_evaluation.db").exists()
    assert (run_dir / "data" / "sigforge_signals.db").exists()


def test_fill_ingest_with_memory_false_creates_no_chroma(monkeypatch, tmp_path) -> None:
    run_dir = tmp_path / "run"
    config_dir = Path(__file__).resolve().parents[1] / "config" / "soak_demo"
    monkeypatch.chdir(tmp_path)

    rc = asyncio.run(
        admin_mod.cmd_fill_ingest(
            _args(config_dir=str(config_dir), data_dir=str(run_dir))
        )
    )

    assert rc == 0
    assert not (run_dir / "sigforge_chroma").exists()
    assert not (tmp_path / "sigforge_chroma").exists()


def test_build_app_with_memory_false_returns_in_memory_store(tmp_path) -> None:
    from sigforge.core.config.settings import load_sigforge_settings

    config_dir = Path(__file__).resolve().parents[1] / "config" / "soak_demo"
    settings = load_sigforge_settings(config_dir)
    store = factory._build_memory_store(settings, tmp_path, with_memory=False)
    from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore

    assert isinstance(store, InMemoryMemoryStore)
    assert not (tmp_path / "sigforge_chroma").exists()


def test_bridge_path_single_resolution(tmp_path) -> None:
    from sigforge.application.factory import (
        _resolve_bridge_path,
        _resolve_signal_bridge_path,
    )
    from sigforge.core.config.settings import ExecutionFreqtradeSettings

    settings = SimpleNamespace(
        execution=SimpleNamespace(freqtrade=ExecutionFreqtradeSettings())
    )
    profile_dir = tmp_path / "data" / "small_live"

    resolved = _resolve_signal_bridge_path(settings, profile_dir)
    # Pipeline / fill-ingest / bridge_paper all use the same convention.
    assert resolved == _resolve_bridge_path(
        Path("data/sigforge_signals.db"), profile_dir
    )
    # Default repo data dir keeps the repo-relative canonical path.
    assert _resolve_signal_bridge_path(settings, Path("data")) == Path(
        "data/sigforge_signals.db"
    )
    # Absolute config paths stay absolute.
    abs_path = tmp_path / "abs" / "bridge.db"
    assert _resolve_bridge_path(abs_path, profile_dir) == abs_path


def test_bridge_paper_fallback_matches_resolver(tmp_path) -> None:
    from sigforge.application.factory import _resolve_bridge_path
    from sigforge.workflow.nodes.bridge_paper import _bridge_for_app

    profile_dir = tmp_path / "data" / "small_live"
    bridge = _bridge_for_app(None, profile_dir)
    expected = _resolve_bridge_path(Path("data/sigforge_signals.db"), profile_dir)
    assert bridge._path == expected
