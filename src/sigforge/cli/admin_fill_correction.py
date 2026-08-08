"""Admin CLI: audited fill correction (P1-4).

Creates ONLY an audited ``VOID`` correction via ``FillCorrectionService``.
The original fill row is never deleted or modified; the OMS position
recomputes on effective fills and the normal reconciliation path re-verifies
truth. Never bypasses safety gate; never writes truth directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def run_fill_correction(
    *,
    config_dir: str | Path = "config/soak_testnet",
    data_dir: str | Path = "data/soak_testnet_v2",
    fill_id: str,
    reason: str,
    source: str,
    evidence: str = "",
    correction_type: str = "VOID",
    json_out: bool = False,
    _sf: Any = None,
) -> tuple[int, dict]:
    """Void a fill through the audited correction path (read/ledger only)."""

    report: dict = {
        "action": "fill-correction",
        "config_dir": str(config_dir),
        "data_dir": str(data_dir),
        "fill_id": fill_id,
        "correction_type": correction_type,
    }

    if _sf is None:
        from sigforge.application.factory import build_testnet_app
        from sigforge.core.config.binance_env import BinanceEnvironment

        try:
            _sf = build_testnet_app(
                config_dir=config_dir,
                data_dir=data_dir,
                with_execution=True,
                environment=BinanceEnvironment.DEMO,
                confirm_live=False,
            )
        except Exception as exc:  # noqa: BLE001
            report.update({"ok": False, "error": f"app build failed: {exc}"})
            return 1, report

    if getattr(getattr(_sf, "pipeline", None), "oms", None) is None:
        report.update({"ok": False, "error": "no execution pipeline (oms)"})
        return 1, report

    from sigforge.application.trading_runtime import run_trading_startup_recovery
    from sigforge.layer5_execution.recovery.fill_correction import FillCorrectionService

    svc = FillCorrectionService(
        _sf.repository,
        oms=_sf.pipeline.oms,
        audit=getattr(_sf.pipeline, "audit", None),
        reconciliation_fn=lambda: run_trading_startup_recovery(_sf),
    )
    try:
        result = svc.void_fill(
            original_fill_id=fill_id,
            reason=reason,
            source=source,
            evidence=evidence,
        )
    except ValueError as exc:
        report.update({"ok": False, "error": str(exc)})
        return 1, report

    report.update(
        {
            "ok": True,
            "correction": result["correction"],
            "recompute_position": result["recompute_position"],
            "reconciliation": result["reconciliation"],
        }
    )
    return 0, report


def cmd_fill_correction(args) -> int:
    code, report = run_fill_correction(
        config_dir=getattr(args, "config_dir", "config/soak_testnet"),
        data_dir=getattr(args, "data_dir", "data/soak_testnet_v2"),
        fill_id=args.fill_id,
        reason=args.reason,
        source=args.source,
        evidence=getattr(args, "evidence", "") or "",
        correction_type=getattr(args, "type", "VOID"),
        json_out=bool(getattr(args, "json", False)),
    )
    if bool(getattr(args, "json", False)):
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        if report.get("ok"):
            corr = report.get("correction") or {}
            print(
                f"fill-correction: ok correction={corr.get('correction_id')} "
                f"fill={corr.get('original_fill_id')} type={corr.get('correction_type')} "
                f"recompute={report.get('recompute_position')} "
                f"reconcile_phase={report.get('reconciliation', {}).get('phase')}"
            )
        else:
            print(f"fill-correction: ERROR {report.get('error')}")
    return code
