"""Experimental live trader CLI for the H-LOWVOL-1W book (owner exception EXPERIMENTAL-LIVE-2026-11-04).

Subcommands (``--env demo`` or ``--env mainnet --confirm-live``):

- ``plan``     compute the rebalance (book targets -> differences) and save it with an expiry;
               places nothing;
- ``approve``  execute a saved, unexpired plan. On mainnet the owner must type the plan id at an
               interactive terminal (an unattended process cannot approve real orders);
- ``status``   own positions, cumulative PnL, scope expiry, stop state; writes ``status.json``;
- ``monitor``  status, and when the cumulative loss reaches the scope's stop: flatten everything
               the trader owns and write ``STOP`` (scheduled);
- ``flatten``  close every position the trader owns and write ``STOP``.

State: ``<data>/experimental_live/<env>/`` (``state.json``, ``plans/``, ``ledger.jsonl``, ``STOP``).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import experimental_live as xl
from sigforge.application.low_vol_book import BookSpec, book_notionals, target_legs


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def state_dir(data: Path, env: str) -> Path:
    return data / "experimental_live" / env


def load_state(sd: Path) -> dict[str, Any]:
    path = sd / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"own_symbols": [], "start_ms": None}


def ledger_ownership(sd: Path) -> tuple[set[str], int | None]:
    """Symbols with acknowledged orders in ``ledger.jsonl`` and the first acknowledgement (ms).

    Derived from the ledger itself, so a plan that stopped half-way is still accounted for.
    """
    path = sd / "ledger.jsonl"
    own: set[str] = set()
    first: int | None = None
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("ack"):
                own.add(row["order"]["symbol"])
                at = int(datetime.fromisoformat(row["at"]).timestamp() * 1000)
                first = at if first is None else min(first, at)
    return own, first


def save_state(sd: Path, state: dict[str, Any]) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def make_client(env: str, *, confirm_live: bool) -> xl.ExperimentalFuturesClient:
    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        BinanceEnvironmentProfile,
        validate_environment_consistency,
    )
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    environment = BinanceEnvironment(env)
    profile = BinanceEnvironmentProfile.for_environment(environment)
    cred = BinanceCredentialProvider().get_credentials(environment)
    validate_environment_consistency(environment, endpoint=profile.endpoint, credential_source=cred.source,
                                     confirm_live=confirm_live)
    return xl.ExperimentalFuturesClient(api_key=cred.api_key, api_secret=cred.api_secret, base_url=profile.endpoint)


def book_targets(data: Path, now: datetime, scope: xl.ExperimentalScope,
                 min_notional: dict[str, float]) -> dict[str, float]:
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view

    contract = load_index_contract(data / CONTRACT_RELPATH)
    members = list(month_view(contract, now).members)
    perp = {s: contract.perp_symbols.get(s, s) for s in members}
    closes: dict[str, dict[str, float]] = {}
    db = data / "research" / "crypto_index" / "daily_bars.db"
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[f"{day}T00:00:00+00:00"] = float(close)
    spec = BookSpec(equity_usdt=scope.equity_usdt, gross_leverage=scope.gross_cap_usdt / scope.equity_usdt,
                    symbol_leverage=scope.symbol_leverage, excluded=tuple(scope.excluded_symbols))
    notionals = book_notionals(target_legs(members, closes, now.date()), spec,
                               min_notional={s: min_notional.get(perp[s], spec.default_min_notional_usdt)
                                             for s in members})
    return {perp.get(s, s): v for s, v in notionals.items()}


def owner_confirms(plan_id: str, *, env: str, stdin=sys.stdin) -> bool:
    """Mainnet: the owner types the plan id at an interactive terminal. Demo: approved by the exception."""
    if env != "mainnet":
        return True
    if not stdin.isatty():
        return False
    typed = input(f"在主网执行计划 {plan_id}？请输入计划编号确认：").strip()
    return typed == plan_id


def cmd_plan(args, data: Path, now: datetime) -> int:
    scope = xl.load_scope(now=now, environment=args.env)
    client = make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    filters = client.filters()
    targets = book_targets(data, now, scope, {s: f.min_notional for s, f in filters.items()})
    plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=ledger_ownership(sd)[0])
    plan_id = now.strftime("%Y%m%d%H%M")
    body = {"plan_id": plan_id, "env": args.env, "created_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=scope.plan_ttl_minutes)).isoformat(),
            "hedge": plan.hedge, "opens": list(plan.opens), "targets_usdt": plan.targets_usdt,
            "orders": [o.__dict__ for o in plan.orders], "notes": list(plan.notes)}
    (sd / "plans").mkdir(parents=True, exist_ok=True)
    (sd / "plans" / f"{plan_id}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
    print(json.dumps(body, indent=2, ensure_ascii=False))
    return 0


def cmd_approve(args, data: Path, now: datetime) -> int:
    scope = xl.load_scope(now=now, environment=args.env)
    sd = state_dir(data, args.env)
    body = json.loads((sd / "plans" / f"{args.plan_id}.json").read_text(encoding="utf-8"))
    if body["env"] != args.env or now >= datetime.fromisoformat(body["expires_at"]):
        print("REFUSED: plan expired or for another environment", file=sys.stderr)
        return 2
    if not owner_confirms(args.plan_id, env=args.env):
        print("REFUSED: mainnet plans need the owner's interactive confirmation", file=sys.stderr)
        return 2
    client = make_client(args.env, confirm_live=args.confirm_live)
    plan = xl.RebalancePlan(orders=tuple(xl.OrderPlan(**o) for o in body["orders"]), notes=tuple(body["notes"]),
                            hedge=body["hedge"], opens=tuple(body["opens"]), targets_usdt=body["targets_usdt"])
    try:
        acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=args.plan_id)
    except xl.ExperimentalLiveError as exc:
        send_alert(data, args.env, "order_failed", "调仓下单失败，计划已停止", str(exc))
        raise
    finally:
        own, start_ms = ledger_ownership(sd)
        save_state(sd, {"own_symbols": sorted(own), "start_ms": start_ms, "last_plan_id": args.plan_id})
    print(json.dumps({"executed": len(acks), "plan_id": args.plan_id}, ensure_ascii=False))
    return 0


def cmd_status(args, data: Path, now: datetime, *, client=None) -> dict[str, Any]:
    scope = xl.load_scope(now=now, environment=args.env)
    client = client or make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    state = load_state(sd)
    own, start_ms = ledger_ownership(sd)
    pnl = xl.experiment_pnl(client, start_ms=start_ms, own_symbols=own) if start_ms else 0.0
    positions = [p.__dict__ for p in client.positions() if p.symbol in own]
    status = {"at": now.isoformat(), "env": args.env, "exception_id": scope.exception_id,
              "scope_expires_at": scope.expires_at.isoformat(), "pnl_usdt": pnl,
              "stop_at_usdt": -scope.cumulative_stop_usdt, "positions": positions,
              "stopped": (sd / "STOP").exists(), "last_plan_id": state.get("last_plan_id")}
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def flatten(client, sd: Path, own: set[str], reason: str) -> int:
    plan = xl.flatten_plan(client, own_symbols=own)
    (sd / "STOP").write_text(reason, encoding="utf-8")
    scope_any = xl.load_scope(now=utcnow(), environment=sd.name)
    acks = xl.execute_plan(client, plan, scope=scope_any, state_dir=sd, plan_id="flatten")
    return len(acks)


def send_alert(data: Path, env: str, state: str, title: str, body: str) -> None:
    """Immediate P0 e-mail (``daily_report.experimental_alert_event``); a send failure is printed, never raised."""
    from sigforge.notifications.adapters.email import EmailChannelAdapter
    from sigforge.notifications.daily_report import experimental_alert_event
    from sigforge.notifications.dispatcher import NotificationDispatcher

    try:
        adapter = EmailChannelAdapter.for_data_dir(data)
        dispatcher = NotificationDispatcher.for_data_dir(data, channels={adapter.name: adapter})
        event = experimental_alert_event(env, state, title=title, body=body,
                                         evidence_ref=f"experimental_live/{env}/ledger.jsonl", observed_at=utcnow())
        print(json.dumps({"alert": state, **dispatcher.dispatch(event, channel=adapter.name).to_dict()},
                         default=str))
    except Exception as exc:  # noqa: BLE001 - an alert failure must not hide the original problem
        print(f"ALERT NOT SENT ({state}): {type(exc).__name__}: {exc}", file=sys.stderr)


def cmd_monitor(args, data: Path, now: datetime) -> int:
    try:
        client = make_client(args.env, confirm_live=args.confirm_live)
        status = cmd_status(args, data, now, client=client)
        scope = xl.load_scope(now=now, environment=args.env)
        if xl.stop_reached(status["pnl_usdt"], scope) and status["positions"]:
            sd = state_dir(data, args.env)
            reason = f"cumulative loss {status['pnl_usdt']:.2f} USDT reached the stop at {now.isoformat()}"
            closed = flatten(client, sd, ledger_ownership(sd)[0], reason)
            send_alert(data, args.env, "stopped", "止损触发，已全部平仓",
                       f"累计盈亏 {status['pnl_usdt']:.2f} USDT，达到止损线 -{scope.cumulative_stop_usdt:g} USDT；"
                       f"已只减仓平掉 {closed} 个仓位，并写入停止标记。恢复需要你确认。")
            print(json.dumps({"stopped": True, "closed": closed, "pnl_usdt": status["pnl_usdt"]}))
            return 3
    except Exception as exc:  # noqa: BLE001 - an unwatched account is itself an alert
        send_alert(data, args.env, "monitor_failed", "监控失败", f"{type(exc).__name__}: {exc}")
        print(f"MONITOR FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({k: status[k] for k in ("pnl_usdt", "stopped")} | {"positions": len(status["positions"])}))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "approve", "status", "monitor", "flatten"])
    parser.add_argument("plan_id", nargs="?")
    parser.add_argument("--env", required=True, choices=["demo", "mainnet"])
    parser.add_argument("--confirm-live", action="store_true")
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data, now = Path(args.data_dir), utcnow()
    if args.command == "plan":
        return cmd_plan(args, data, now)
    if args.command == "approve":
        if not args.plan_id:
            parser.error("approve needs a plan id")
        return cmd_approve(args, data, now)
    if args.command == "status":
        print(json.dumps(cmd_status(args, data, now), indent=2, ensure_ascii=False))
        return 0
    if args.command == "monitor":
        return cmd_monitor(args, data, now)
    client = make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    print(json.dumps({"closed": flatten(client, sd, ledger_ownership(sd)[0], "manual flatten")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
