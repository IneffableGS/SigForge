"""Windows service (NSSM) command construction (WP-02).

These helpers build commands only; they never register or start a service.
"""

from __future__ import annotations

from pathlib import Path

SERVICE_NAME = "SigForgeService"


def build_service_command(
    *,
    repo_root: Path,
    venv_python: Path,
    config_dir: str,
    data_dir: str,
    environment: str = "testnet",
) -> dict[str, object]:
    """Build the trading-runtime invocation used by the Windows service.

    WP-08A: the service runs ``serve-trading`` (execution-enabled, trading
    profile required), never the observation ``serve``.
    """
    args = [
        "-m",
        "sigforge.cli.main",
        "serve-trading",
        "--env",
        environment,
        "--config-dir",
        str(config_dir),
        "--data-dir",
        str(data_dir),
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]
    return {
        "python": str(venv_python).replace("\\", "/"),
        "args": args,
        "working_dir": str(repo_root).replace("\\", "/"),
    }


def build_nssm_install_args(
    *,
    service_name: str,
    python_path: str,
    args_list: list[str],
    working_dir: str,
    stdout_log: str = "",
    stderr_log: str = "",
    restart_delay_ms: int = 5000,
    stop_timeout_ms: int = 30000,
) -> list[str]:
    """Build NSSM 'set' command arguments (dry-run friendly, no SCM calls).

    Rejects analysis/observation profiles: a long-running service must never
    silently host a non-trading profile.
    """
    if "--config-dir" in args_list:
        idx = args_list.index("--config-dir") + 1
        if idx < len(args_list):
            cfg = args_list[idx]
            if "config" in cfg and "soak" not in cfg and "small" not in cfg:
                raise ValueError(
                    f"analysis profile {cfg!r} is not allowed as a service profile; "
                    "use config/soak_testnet or config/small_live"
                )
    args = [
        "nssm", "set", service_name,
        "Application", python_path,
        "AppParameters", " ".join(args_list),
        "AppDirectory", working_dir,
        "Start", "SERVICE_AUTO_START",
        "AppExit", "Default", "Restart",
        "AppRestartDelay", str(restart_delay_ms),
    ]
    if stdout_log:
        args += ["AppStdout", stdout_log]
    if stderr_log:
        args += ["AppStderr", stderr_log]
    args += ["AppStopMethodConsole", str(stop_timeout_ms)]
    return args


def build_nssm_control_args(
    service_name: str,
    action: str,
) -> list[str]:
    """Build an ``nssm`` lifecycle command (start/stop/restart/status/remove).

    Production Hardening Phase 2: the service lifecycle is expressible as
    pure command construction so it is testable without an SCM.
    """

    action = action.strip().lower()
    if action == "remove":
        return ["nssm", "remove", service_name, "confirm"]
    if action in {"start", "stop", "restart", "status"}:
        return ["nssm", action, service_name]
    raise ValueError(
        f"unsupported nssm action {action!r}; expected "
        "start|stop|restart|status|remove"
    )


def service_command_preview(
    service_name: str,
    action: str,
) -> str:
    """Human-readable one-line command for dry-run / audit output."""

    return " ".join(build_nssm_control_args(service_name, action))
