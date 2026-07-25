"""Admin Kill Switch CLI — Phase 2B-3."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer5_execution.safety.kill import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillSwitch,
)
from sigforge.persistence.repository import Repository


def _repo(data_dir: str | Path) -> Repository:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    return Repository(data_dir / "sigforge.db")


def run_kill(
    *,
    data_dir: str | Path = "data",
    reason: str = "ops_manual",
    operator: str = "ops",
    confirm: str = "",
    json_out: bool = False,
) -> tuple[int, dict]:
    repo = _repo(data_dir)
    ks = KillSwitch(repo)
    report: dict = {"action": "kill", "data_dir": str(data_dir)}
    try:
        result = ks.trigger(
            reason=reason,
            source="cli",
            operator=operator,
            confirm=confirm,
        )
    except KillConfirmError as exc:
        report["ok"] = False
        report["error"] = str(exc)
        report["hint"] = f"pass --confirm={CONFIRM_KILL}"
        return 2, report

    report["ok"] = result.ok
    report["status"] = ks.status()
    report["event"] = result.event
    report["message"] = result.message
    return (0 if result.ok else 1), report


def run_resume(
    *,
    data_dir: str | Path = "data",
    reason: str = "ops_resume",
    operator: str = "ops",
    confirm: str = "",
    json_out: bool = False,
) -> tuple[int, dict]:
    repo = _repo(data_dir)
    ks = KillSwitch(repo)
    report: dict = {"action": "resume", "data_dir": str(data_dir)}
    try:
        result = ks.resume(confirm=confirm, operator=operator, reason=reason)
    except KillConfirmError as exc:
        report["ok"] = False
        report["error"] = str(exc)
        report["hint"] = f"pass --confirm={CONFIRM_RESUME}"
        return 2, report

    report["ok"] = result.ok
    report["status"] = ks.status()
    report["event"] = result.event
    report["message"] = result.message
    return (0 if result.ok else 1), report


def run_kill_status(*, data_dir: str | Path = "data") -> tuple[int, dict]:
    repo = _repo(data_dir)
    ks = KillSwitch(repo)
    report = {"action": "kill-status", "status": ks.status(), "ok": True}
    return 0, report


def cmd_kill(args) -> int:
    code, report = run_kill(
        data_dir=getattr(args, "data_dir", "data"),
        reason=getattr(args, "reason", "ops_manual"),
        operator=getattr(args, "operator", "ops"),
        confirm=getattr(args, "confirm", "") or "",
        json_out=bool(getattr(args, "json", False)),
    )
    _print(report, json_out=bool(getattr(args, "json", False)))
    return code


def cmd_resume(args) -> int:
    code, report = run_resume(
        data_dir=getattr(args, "data_dir", "data"),
        reason=getattr(args, "reason", "ops_resume"),
        operator=getattr(args, "operator", "ops"),
        confirm=getattr(args, "confirm", "") or "",
        json_out=bool(getattr(args, "json", False)),
    )
    _print(report, json_out=bool(getattr(args, "json", False)))
    return code


def cmd_kill_status(args) -> int:
    code, report = run_kill_status(data_dir=getattr(args, "data_dir", "data"))
    _print(report, json_out=bool(getattr(args, "json", False)))
    return code


def _print(report: dict, *, json_out: bool) -> None:
    if json_out:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    status = report.get("status") or {}
    if report.get("error"):
        print(f"kill: ERROR {report['error']}")
        if report.get("hint"):
            print(f"  hint: {report['hint']}")
        return
    action = report.get("action", "kill")
    ok = report.get("ok")
    state = status.get("state", "?")
    msg = report.get("message", "")
    print(f"{action}: ok={ok} state={state} {msg}".strip())
