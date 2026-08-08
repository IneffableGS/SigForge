"""Admin Emergency Flatten CLI — Phase 2B-4."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
)


def run_flatten(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    mode: str = "demo",
    reason: str = "ops_flatten",
    operator: str = "ops",
    confirm: str = "",
    symbols: str = "",
    json_out: bool = False,
) -> tuple[int, dict]:
    from sigforge.application.factory import build_demo_app, build_live_app

    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "action": "flatten",
        "data_dir": str(data_dir),
        "mode": mode,
    }

    if mode == "testnet":
        report["ok"] = False
        report["error"] = (
            "classic Binance Futures Testnet is retired and fail-closed; "
            "use --mode demo as the test environment"
        )
        return 3, report

    if mode == "live":
        app = build_live_app(config_dir=config_dir, data_dir=data_dir)
    else:
        app = build_demo_app(config_dir=config_dir, data_dir=data_dir)

    pipe = app.pipeline
    if pipe is None or pipe.oms is None:
        report["ok"] = False
        report["error"] = "no_execution_pipeline"
        return 1, report

    sym_list = tuple(
        s.strip() for s in (symbols or "").split(",") if s.strip()
    )
    if not sym_list:
        # Prefer configured watchlist / empty → engine no-op symbols
        try:
            from sigforge.cli.helpers import symbol_registry

            reg = symbol_registry(app)
            sym_list = tuple(reg.watchlist()[:20]) if hasattr(reg, "watchlist") else ()
        except Exception:  # noqa: BLE001
            sym_list = ()

    eng = EmergencyFlatten(
        pipe.oms.repository or app.repository,
        pipe.oms.exchange,
        symbols=sym_list,
        oms=pipe.oms,
    )
    try:
        result = eng.request(
            reason=reason,
            source="cli",
            operator=operator,
            confirm=confirm,
            trigger="ops_manual",
        )
    except FlattenConfirmError as exc:
        report["ok"] = False
        report["error"] = str(exc)
        report["hint"] = f"pass --confirm={CONFIRM_FLATTEN}"
        return 2, report
    except FlattenInFlightError as exc:
        report["ok"] = False
        report["error"] = str(exc)
        return 1, report

    report["ok"] = result.ok
    report["campaign_id"] = result.campaign_id
    report["result"] = result.result
    report["message"] = result.message
    report["error"] = result.error
    report["position_before"] = result.position_before
    report["orders_cancelled"] = result.orders_cancelled
    report["flatten_orders"] = result.flatten_orders
    report["event"] = result.event
    return (0 if result.ok else 1), report


def cmd_flatten(args) -> int:
    code, report = run_flatten(
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
        mode=getattr(args, "mode", "testnet"),
        reason=getattr(args, "reason", "ops_flatten"),
        operator=getattr(args, "operator", "ops"),
        confirm=getattr(args, "confirm", "") or "",
        symbols=getattr(args, "symbols", "") or "",
        json_out=bool(getattr(args, "json", False)),
    )
    if bool(getattr(args, "json", False)):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if report.get("error") and not report.get("ok"):
            print(f"flatten: ERROR {report['error']}")
            if report.get("hint"):
                print(f"  hint: {report['hint']}")
        else:
            print(
                f"flatten: ok={report.get('ok')} result={report.get('result')} "
                f"campaign={report.get('campaign_id', '')[:8]} "
                f"{report.get('message', '')}"
            )
    return code
