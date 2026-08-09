"""Sprint 2A: admin doctor must honor --config-dir/--data-dir and must not
construct canonical Chroma for static layer-health checks."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from types import SimpleNamespace

from sigforge.cli import admin as admin_mod


def _args(**overrides) -> SimpleNamespace:
    base = {
        "env": "demo",
        "symbol": "BTC/USDT",
        "json": True,
        "market_data": False,
        "news_feeds": False,
        "secrets": False,
        "layer_health": True,
        "model_health": False,
        "model_health_runtime": False,
        "model_health_embedding": False,
        "config_dir": "config",
        "data_dir": "data",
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


def test_doctor_parser_has_config_data_dirs() -> None:
    ns = _admin_parser().parse_args(["admin", "doctor", "--layer-health"])
    assert ns.config_dir == "config"
    assert ns.data_dir == "data"


def test_doctor_layer_health_does_not_touch_canonical_or_create_chroma(
    monkeypatch, tmp_path
) -> None:
    canonical_root = tmp_path / "repo"
    chroma_dir = canonical_root / "data" / "sigforge_chroma"
    chroma_dir.mkdir(parents=True)
    marker = chroma_dir / "chroma.sqlite3"
    marker.write_bytes(b"canonical")
    before = marker.read_bytes()

    run_dir = tmp_path / "run"
    config_dir = Path(__file__).resolve().parents[1] / "config"
    monkeypatch.chdir(canonical_root)

    rc = asyncio.run(
        admin_mod.cmd_doctor(
            _args(config_dir=str(config_dir), data_dir=str(run_dir))
        )
    )

    assert isinstance(rc, int)
    assert marker.read_bytes() == before
    assert not (run_dir / "sigforge_chroma").exists()
    # No new canonical files beyond the pre-existing marker.
    assert sorted(p.name for p in (canonical_root / "data").rglob("*") if p.is_file()) == [
        "chroma.sqlite3"
    ]
