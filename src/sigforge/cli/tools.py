from __future__ import annotations

import argparse
import json

from sigforge.intelligence.tools.builtins import build_builtin_registry


def cmd_list(args: argparse.Namespace) -> int:
    reg = build_builtin_registry()
    tools = reg.list_tools()
    rows = [
        {
            "name": tool.name,
            "auth_level": tool.auth_level.value,
            "description": tool.description,
        }
        for tool in tools
    ]
    if args.json:
        print(json.dumps({"tools": rows, "count": len(rows)}, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("(no tools registered)")
        return 0
    for row in rows:
        print(f"{row['name']}\t{row['auth_level']}\t{row['description']}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    tools = sub.add_parser("tools", help="Internal tool registry")
    tools_sub = tools.add_subparsers(dest="tools_command", required=True)
    lst = tools_sub.add_parser("list", help="List read-only tools")
    lst.add_argument("--json", action="store_true", help="Emit JSON")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "tools":
        return None
    if args.tools_command == "list":
        return cmd_list(args)
    return 1
