"""Explicit Native Recovery CLI — fill recover + position sync (thin wrapper)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.trading_context import TradingMode


_RECOVERABLE = frozenset({OrderStatus.SUBMITTED, OrderStatus.PARTIAL_FILLED})


def _active_exposure_symbols(repo) -> list[str]:
    symbols: set[str] = set()
    for pos in repo.list_open_positions():
        if pos.size != 0:
            symbols.add(pos.symbol)
    for row in repo.list_orders(statuses=_RECOVERABLE):
        symbols.add(row["symbol"])
    return sorted(symbols)


def run_native_recovery(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    mode: str = "testnet",
    all_symbols: bool = False,
    skip_recover: bool = False,
    skip_sync: bool = False,
    report_path: str | Path | None = None,
) -> tuple[int, dict]:
    from sigforge.application.factory import build_live_app, build_testnet_app

    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    if mode == "live":
        app = build_live_app(config_dir=config_dir, data_dir=data_dir)
    else:
        app = build_testnet_app(config_dir=config_dir, data_dir=data_dir)

    pipe = app.pipeline
    report: dict = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "mode": app.mode,
        "backend": app.settings.execution.backend,
        "config_dir": str(config_dir),
        "data_dir": str(data_dir),
        "flags": {
            "recovery_v0": app.settings.execution.recovery_v0,
            "oms_lifecycle_v0": app.settings.execution.oms_lifecycle_v0,
            "native_alpha_projection_v0": app.settings.execution.native_alpha_projection_v0,
        },
    }

    if pipe is None:
        report["verdict"] = "ERROR"
        report["reason"] = "no_execution_pipeline"
        return 1, report

    report["adapter"] = type(pipe.oms.exchange).__name__
    report["signal_bridge"] = pipe.signal_bridge is not None

    if app.settings.execution.backend != "native" or pipe.signal_bridge is not None:
        report["verdict"] = "ERROR"
        report["reason"] = "not_native_path"
        return 1, report

    if not pipe.recovery_v0 or pipe.position_sync is None or pipe.fill_recovery is None:
        report["verdict"] = "ERROR"
        report["reason"] = "recovery_not_wired"
        return 1, report

    recover_count = 0
    if not skip_recover:
        try:
            recover_count = pipe.fill_recovery.recover_open_orders()
        except Exception as exc:
            pipe.position_sync.mark_failed(f"fill_recovery_failed: {exc}")
            report["verdict"] = "ERROR"
            report["recover_error"] = str(exc)
            report["recover_count"] = 0
            report["opens_blocked"] = pipe.position_sync.opens_blocked
            report["recovery_state"] = str(pipe.position_sync.recovery_state)
            _write_report(data_dir, report, report_path)
            return 1, report

    report["recover_count"] = recover_count

    if all_symbols:
        symbols = list(app.settings.symbols)
    else:
        symbols = _active_exposure_symbols(pipe.repo)

    symbol_rows: list[dict] = []
    if not skip_sync:
        if not symbols:
            pipe.position_sync.mark_empty_exposure_synced()
            report["empty_exposure_pass"] = True
        else:
            mode_enum = TradingMode(app.mode)
            for symbol in symbols:
                try:
                    venue_size = pipe.oms.exchange.fetch_position_size(symbol)
                except Exception as exc:
                    pipe.position_sync.mark_failed(f"venue_fetch_failed:{symbol}:{exc}")
                    report["verdict"] = "ERROR"
                    report["venue_error"] = str(exc)
                    report["symbols"] = symbol_rows
                    report["opens_blocked"] = pipe.position_sync.opens_blocked
                    report["recovery_state"] = str(pipe.position_sync.recovery_state)
                    _write_report(data_dir, report, report_path)
                    return 1, report

                result = pipe.position_sync.sync(
                    symbol,
                    venue_size=venue_size,
                    mode=mode_enum,
                )
                symbol_rows.append(
                    {
                        "symbol": symbol,
                        "oms_size": str(result.oms_size),
                        "venue_size": str(result.venue_size),
                        "matched": result.matched,
                        "alert": result.alert,
                    }
                )
                if not result.matched:
                    break

    report["symbols"] = symbol_rows
    report["opens_blocked"] = pipe.position_sync.opens_blocked
    report["recovery_state"] = str(pipe.position_sync.recovery_state)
    report["last_alert"] = pipe.position_sync.last_alert

    if pipe.position_sync.opens_blocked:
        report["verdict"] = "BLOCKED"
        _write_report(data_dir, report, report_path)
        return 2, report

    report["verdict"] = "PASS"
    _write_report(data_dir, report, report_path)
    return 0, report


def _write_report(data_dir: Path, report: dict, report_path: str | Path | None) -> Path:
    ops = data_dir / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    if report_path is not None:
        path = Path(report_path)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = ops / f"recovery-report-{ts}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["report_path"] = str(path)
    return path


def cmd_native_recovery(args) -> int:
    code, report = run_native_recovery(
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
        mode=getattr(args, "mode", "testnet"),
        all_symbols=getattr(args, "all_symbols", False),
        skip_recover=getattr(args, "skip_recover", False),
        skip_sync=getattr(args, "skip_sync", False),
        report_path=getattr(args, "report_path", None),
    )
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"native-recovery: {report.get('verdict')} opens_blocked={report.get('opens_blocked')}")
        if report.get("report_path"):
            print(f"report: {report['report_path']}")
    return code
