#!/usr/bin/env python3
"""Optional in-process daily scheduler (APScheduler if installed; else prints Task Scheduler hint).

Prefer Windows Task Scheduler on this host:
  powershell -File scripts/ops/register_windows_tasks.ps1
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from sigforge.core.subproc import no_window_creation_flags

ROOT = Path(__file__).resolve().parents[2]


def _run(script: str) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "ops" / script)],
        cwd=str(ROOT),
        check=False,
        creationflags=no_window_creation_flags(),
    )


def main() -> int:
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        print("APScheduler not installed. Use Windows Task Scheduler:")
        print("  powershell -ExecutionPolicy Bypass -File scripts/ops/register_windows_tasks.ps1")
        print("Or: pip install apscheduler  # optional, ops-only dependency")
        return 1

    sched = BlockingScheduler(timezone="Asia/Shanghai")
    sched.add_job(_run, CronTrigger(hour=9, minute=30), args=["daily_check.py"], id="daily")
    sched.add_job(
        _run,
        CronTrigger(year=2026, month=7, day=25, hour=9, minute=45),
        args=["restart_drill.py"],
        id="drill3",
    )
    sched.add_job(
        _run,
        CronTrigger(year=2026, month=7, day=29, hour=9, minute=45),
        args=["restart_drill.py"],
        id="drill7",
    )
    sched.add_job(
        _run,
        CronTrigger(year=2026, month=8, day=3, hour=9, minute=45),
        args=["restart_drill.py"],
        id="drill12",
    )
    print("Soak ops scheduler started (Asia/Shanghai). Ctrl+C to stop.")
    sched.start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
