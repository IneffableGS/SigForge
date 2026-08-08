"""Admin CLI: online adaptation tick (F2, Phase 1 - audit only, no retrain)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def run_online_adaptation_tick(
    *,
    config_dir: str | Path = "config/soak_testnet",
    data_dir: str | Path = "data/soak_testnet_v2",
    json_out: bool = False,
    _sf: Any = None,
) -> tuple[int, dict]:
    from sigforge.layer7_evolution.online_adaptation import run_adaptation_tick

    report: dict = {
        "action": "online-adaptation-tick",
        "config_dir": str(config_dir),
        "data_dir": str(data_dir),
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

    ledger = getattr(_sf, "evaluation_ledger", None)
    if ledger is None:
        report.update({"ok": False, "error": "evaluation ledger unavailable"})
        return 1, report

    result = run_adaptation_tick(ledger=ledger)
    report.update(
        {
            "ok": True,
            "result": {
                "window_outcomes": result.window_outcomes,
                "window_rewards": result.window_rewards,
                "mean_reward": result.mean_reward,
                "information_coefficient": result.information_coefficient,
                "decay_detected": result.decay_detected,
                "refresh_candidate": result.refresh_candidate,
                "reasons": list(result.reasons),
            },
        }
    )
    return 0, report


def cmd_online_adaptation_tick(args) -> int:
    code, report = run_online_adaptation_tick(
        config_dir=getattr(args, "config_dir", "config/soak_testnet"),
        data_dir=getattr(args, "data_dir", "data/soak_testnet_v2"),
        json_out=bool(getattr(args, "json", False)),
    )
    if bool(getattr(args, "json", False)):
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        if report.get("ok"):
            r = report["result"]
            print(
                f"online-adaptation-tick: outcomes={r['window_outcomes']} "
                f"rewards={r['window_rewards']} decay={r['decay_detected']} "
                f"refresh_candidate={r['refresh_candidate']} "
                f"reasons={'; '.join(r['reasons'])}"
            )
        else:
            print(f"online-adaptation-tick: ERROR {report.get('error')}")
    return code
