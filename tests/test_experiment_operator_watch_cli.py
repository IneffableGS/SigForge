# tests/test_experiment_operator_watch_cli.py
from __future__ import annotations

import argparse
from types import SimpleNamespace

from sigforge.cli import experiment_operator as cli
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFuturesOHLCVSource,
)


def _args(tmp_path, **overrides) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", default="config/research/experiment0")
    parser.add_argument("--data-dir", default=str(tmp_path))
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--once", action="store_true", default=False)
    args = parser.parse_args([])
    args.config_dir = "config/research/experiment0"
    args.data_dir = str(tmp_path)
    args.interval = 30
    args.once = False
    for key, value in overrides.items():
        setattr(args, key, value)
    return args


def test_watch_subcommand_exists() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["watch", "--data-dir", "data/experiment0"])
    assert args.command == "watch"
    assert args.interval == 30
    assert not hasattr(args, "consent_real")


def test_cmd_watch_runs_once_with_fake_app(tmp_path, monkeypatch, capsys) -> None:
    import sigforge.experiments.watcher as watcher_module

    calls: list[str] = []

    class _FakeLedger:
        pass

    async def _fake_loop(app, ledger, definition, **kwargs):
        calls.append((app, ledger, definition, kwargs))
        return None

    monkeypatch.setattr(cli, "_build_observation_app", lambda args: SimpleNamespace())
    monkeypatch.setattr(
        cli, "_watch_ledger", lambda data_dir: _FakeLedger()
    )
    monkeypatch.setattr(watcher_module, "run_watch_loop", _fake_loop)

    code = cli.cmd_watch(_args(tmp_path, once=True))
    assert code == 0
    assert len(calls) == 1
    assert calls[0][3]["once"] is True
    assert calls[0][3]["interval_sec"] == 30


def test_cmd_watch_blocks_second_instance(tmp_path, monkeypatch, capsys) -> None:
    import sigforge.runtime.single_instance as single_instance_module

    class _Locked:
        def acquire(self) -> bool:
            return False

        def release(self) -> None:
            return None

        def holder(self) -> dict | None:
            return None

    monkeypatch.setattr(
        single_instance_module, "SingleInstanceLock", lambda *a, **k: _Locked()
    )
    code = cli.cmd_watch(_args(tmp_path))
    assert code == 1
    out = capsys.readouterr().out
    assert "already running" in out


def test_build_observation_app_pins_futures_ohlcv_and_stays_execution_isolated(
    tmp_path,
) -> None:
    args = _args(tmp_path)
    app = cli._build_observation_app(args)

    assert app.pipeline is None
    assert app.repository is None
    assert app.intent_handler is None
    assert app.mode_runtime is None
    assert app.risk_state_service is None

    assert isinstance(app.hub, MarketDataHub)
    assert type(app.hub).fetch_kind is MarketDataHub.fetch_kind

    ohlcv_source = app.hub._sources[DataKind.OHLCV]  # noqa: SLF001
    assert isinstance(ohlcv_source, PublicBinanceFuturesOHLCVSource)
    assert ohlcv_source.source_id == "binance_futures_ohlcv"
