from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer4_decision.json_agents.loader import load_agent_definition


def cmd_seats(args: argparse.Namespace) -> int:
    config_dir = Path(getattr(args, "config_dir", "config") or "config")
    try:
        settings = load_sigforge_settings(config_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"error: failed to load settings from {config_dir}: {exc}", flush=True)
        return 1

    agents_dir = Path(settings.council.json_agents_dir)
    if not agents_dir.is_absolute():
        agents_dir = config_dir / agents_dir

    seats: list[dict] = []
    warnings: list[str] = []
    for seat_id in settings.council.json_seats:
        try:
            defn = load_agent_definition(seat_id, agents_dir=agents_dir)
        except FileNotFoundError:
            msg = f"warn: seat {seat_id!r} configured but definition missing under {agents_dir}"
            warnings.append(msg)
            print(msg, flush=True)
            continue
        except Exception as exc:  # noqa: BLE001
            msg = f"warn: seat {seat_id!r} failed to load: {exc}"
            warnings.append(msg)
            print(msg, flush=True)
            continue
        seats.append(
            {
                "id": defn.id,
                "enabled": defn.enabled,
                "engine": defn.engine,
                "tools": list(defn.tools),
            }
        )

    if args.json:
        print(
            json.dumps(
                {
                    "agents_dir": str(agents_dir),
                    "configured": list(settings.council.json_seats),
                    "seats": seats,
                    "warnings": warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not settings.council.json_seats:
        print(f"(no json_seats configured; agents_dir={agents_dir})")
        return 0

    for seat in seats:
        tools = ",".join(seat["tools"]) if seat["tools"] else "-"
        print(
            f"{seat['id']}\tenabled={seat['enabled']}\tengine={seat['engine']}\ttools={tools}"
        )
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    agent = sub.add_parser("agent", help="JSON agent seats")
    agent_sub = agent.add_subparsers(dest="agent_command", required=True)
    seats = agent_sub.add_parser("seats", help="List configured JSON council seats")
    seats.add_argument("--json", action="store_true", help="Emit JSON")
    seats.add_argument(
        "--config-dir",
        default="config",
        help="Config directory containing sigforge.yaml (default: config)",
    )


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "agent":
        return None
    if args.agent_command == "seats":
        return cmd_seats(args)
    return 1
