"""Short CLI entry ``sf``: ops shortcuts + passthrough to full sf commands."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from sigforge.core.subproc import no_window_creation_flags

_OPS = frozenset(
    {
        "status",
        "serve",
        "start",
        "stop",
        "ingest",
        "daily",
        "cron-on",
        "cron-off",
        "help",
    }
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _print_help() -> None:
    print(
        """sf — SigForge short CLI

Ops (P0 / local stack):
  sf status       Gate checklist + bridge + sample progress
  sf serve        Start Web UI + watch (port 8000)
  sf start        Start serve + Freqtrade testnet (two windows)
  sf stop         Stop serve (8000) + Freqtrade processes
  sf ingest       Run fill-ingest once
  sf daily        Daily alpha-report + JSON + Feishu
  sf cron-on      Register Windows fill-ingest + daily-alpha tasks
  sf cron-off     Disable those scheduled tasks

Everything else passes through to sf, e.g.:
  sf analyze BTC/USDT
  sf admin doctor --secrets
  sf trade BTC/USDT --confirm --testnet
  sf factor scan --profile universe_momentum

Full command list: sf --help  (same as sf --help)
"""
    )


def _run_ps1(script: str, *args: str) -> int:
    root = _repo_root()
    ps1 = root / "scripts" / script
    if not ps1.exists():
        print(f"missing script: {ps1}", file=sys.stderr)
        return 1
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(ps1),
        *args,
    ]
    return subprocess.call(cmd, cwd=root, creationflags=no_window_creation_flags())


def _dispatch_op(op: str, rest: list[str]) -> int:
    if sys.platform == "win32":
        return _run_ps1("sf.ps1", op, *rest)

    if op == "status":
        return _run_ps1("testnet_stack_status.ps1") if (_repo_root() / "scripts/testnet_stack_status.ps1").exists() else _unix_status()
    if op == "serve":
        from sigforge.cli.main import main as cli_main

        return cli_main(["serve", *rest])
    if op == "start":
        print("sf start: use scripts/testnet_stack_start.ps1 on Windows, or run serve + freqtrade manually", file=sys.stderr)
        return 1
    if op == "stop":
        print("sf stop: Windows-only helper; stop serve/FT processes manually on Unix", file=sys.stderr)
        return 1
    if op == "ingest":
        from sigforge.cli.main import main as cli_main

        return cli_main(["admin", "fill-ingest", *rest])
    if op == "daily":
        from sigforge.cli.main import main as cli_main

        return cli_main(["admin", "daily-alpha", *rest])
    if op in ("cron-on", "cron-off"):
        print(f"sf {op}: Windows Task Scheduler only", file=sys.stderr)
        return 1
    return 0


def _unix_status() -> int:
    from sigforge.cli.main import main as cli_main

    print("=== fill-ingest ===")
    cli_main(["admin", "fill-ingest"])
    print("\n=== alpha sample progress ===")
    return cli_main(["admin", "alpha-report"])


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        _print_help()
        return 0
    if args[0] in ("help", "-h", "--help") and len(args) == 1:
        _print_help()
        return 0
    if args[0] in _OPS:
        if args[0] == "help":
            _print_help()
            return 0
        return _dispatch_op(args[0], args[1:])

    from sigforge.cli.main import main as cli_main

    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())
