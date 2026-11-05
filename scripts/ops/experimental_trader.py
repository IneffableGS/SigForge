"""Experimental live trader CLI for the H-LOWVOL-1W book (owner exception EXPERIMENTAL-LIVE-2026-11-04).

Subcommands (``--env demo`` or ``--env mainnet --confirm-live``):

- ``plan``     compute the rebalance (book targets -> differences) and save it with an expiry;
               places nothing. Refused, with nothing saved, under the same checks as unattended runs: a
               silent stop-loss monitor, stale daily bars, too little free margin, the per-run caps, a price
               far from yesterday's close;
- ``approve``  execute a saved, unexpired plan after checking the monitor, the free margin, the caps and
               the prices again. On mainnet the owner must type the plan id at an interactive terminal
               (an unattended process cannot approve real orders);
- ``status``   own positions, cumulative PnL, scope expiry, stop state; writes ``status.json``;
- ``monitor``  status, and when the cumulative loss reaches the scope's stop: flatten everything
               the trader owns and write ``STOP`` (scheduled);
- ``flatten``  close every position the trader owns and write ``STOP``;
- ``unattended-rebalance``  plan and execute in one run without the owner, **demo only**
               (模拟环境无人值守调仓, HG-EXEC-INFRA-1105 decision 4; scheduled weekly). Refuses, with a P0
               alert and no retry, when the scope is expired, the daily bars are stale (newest day before
               yesterday), the book comes out empty (it would otherwise close every position), or an order
               fails; stands still without an alert while ``STOP`` exists. Every run is appended to
               ``unattended_runs.jsonl``.

State: ``<data>/experimental_live/<env>/`` (``state.json``, ``plans/``, ``ledger.jsonl``, ``STOP``,
``unattended_runs.jsonl``).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import event_risk as er
from sigforge.application import experimental_live as xl
from sigforge.application import sleeves as sl
from sigforge.application.low_vol_book import BookSpec, book_notionals, target_legs
from sigforge.application.trend_book import TrendSpec, trend_notionals
from sigforge.layer2_factor.portfolio_risk import vol_target_scale

# HG-EXEC-INFRA-1105 decision 4: demo may always rebalance without the owner; mainnet only when the signed
# scope says ``mainnet_unattended`` (HG-UNATTENDED-1105, CHG-2026-11-022).
UNATTENDED_ENVS = ("demo",)
STOP_UNATTENDED = "STOP_UNATTENDED"  # written by the two-failure circuit breaker; the owner removes it
DAILY_BARS_RELPATH = Path("research") / "crypto_index" / "daily_bars.db"
ANNOUNCEMENTS_RELPATH = Path("announcements") / "binance.db"  # the event-risk guard reads it (CHG-2026-11-031)
SLEEVES_FILE = "sleeves.json"  # virtual attribution of each strategy (CHG-2026-11-032)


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


def _book_inputs(data: Path, now: datetime) -> tuple[list[str], dict[str, str], dict[str, dict[str, float]]]:
    """This month's crypto 20 members, their perpetual codes and the daily closes (keyed like the bars)."""
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view

    contract = load_index_contract(data / CONTRACT_RELPATH)
    members = list(month_view(contract, now).members)
    perp = {s: contract.perp_symbols.get(s, s) for s in members}
    closes: dict[str, dict[str, float]] = {}
    db = data / DAILY_BARS_RELPATH
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[f"{day}T00:00:00+00:00"] = float(close)
    return members, perp, closes


def book_targets(data: Path, now: datetime, scope: xl.ExperimentalScope,
                 min_notional: dict[str, float]) -> dict[str, float]:
    members, perp, closes = _book_inputs(data, now)
    spec = BookSpec(equity_usdt=scope.equity_usdt, gross_leverage=scope.gross_cap_usdt / scope.equity_usdt,
                    symbol_leverage=scope.symbol_leverage, excluded=tuple(scope.excluded_symbols))
    mins = {s: min_notional.get(perp[s], spec.default_min_notional_usdt) for s in members}
    notionals = vol_targeted_notionals(target_legs(members, closes, now.date()), spec, mins, closes, now.date(), scope)
    return {perp.get(s, s): v for s, v in notionals.items()}


def _stamp_key(d: date) -> str:
    return f"{d.isoformat()}T00:00:00+00:00"


def trend_targets(data: Path, now: datetime, spec: sl.SleeveSpec, min_notional: dict[str, float]) -> dict[str, float]:
    """S2-TSMOM-VT-1W on this month's crypto 20 members (application/trend_book)."""
    members, perp, closes = _book_inputs(data, now)
    tspec = TrendSpec(equity_usdt=spec.equity_usdt, target_annual_vol=spec.target_annual_vol or 0.25,
                      risk_multiplier=spec.risk_multiplier, max_gross_usdt=spec.max_gross_usdt or 2 * spec.equity_usdt,
                      excluded=tuple(spec.excluded_symbols))
    mins = {s: min_notional.get(perp[s], tspec.default_min_notional_usdt) for s in members}
    return {perp.get(s, s): v for s, v in trend_notionals(members, closes, now.date(), tspec, min_notional=mins).items()}


def multi_sleeves(scope: xl.ExperimentalScope, env: str) -> list[sl.SleeveSpec]:
    """The strategies of ``env`` when there are several; empty = the single legacy book."""
    specs = sl.for_environment(scope.sleeves, env)
    return specs if len(specs) > 1 else []


def effective_scope(env: str, now: datetime) -> xl.ExperimentalScope:
    """The signed scope; with several strategies the account limits are their sums (caps, stops, warning line)."""
    scope = xl.load_scope(now=now, environment=env)
    specs = multi_sleeves(scope, env)
    if not specs:
        return scope
    caps = sum(s.gross_cap_usdt or s.max_gross_usdt or 2 * s.equity_usdt for s in specs)
    stops = sum(s.stop_usdt for s in specs)
    warning = (scope.warning_loss_usdt / scope.cumulative_stop_usdt * stops
               if scope.warning_loss_usdt is not None and scope.cumulative_stop_usdt else scope.warning_loss_usdt)
    return replace(scope, equity_usdt=sum(s.equity_usdt for s in specs), gross_cap_usdt=caps,
                   cumulative_stop_usdt=stops, warning_loss_usdt=warning,
                   max_run_notional_usdt=max(scope.max_run_notional_usdt or 0.0, caps)
                   if scope.max_run_notional_usdt is not None else None)


def strategy_books(data: Path, now: datetime, scope: xl.ExperimentalScope, env: str, min_notional: dict[str, float],
                   sd: Path) -> dict[str, dict[str, float]]:
    """Each strategy's book without the contracts the event-risk guard excludes."""
    specs = multi_sleeves(scope, env)
    if not specs:
        return {"S1": without_event_risk(data, sd, now, book_targets(data, now, scope, min_notional))}
    books = {}
    for spec in specs:
        if spec.rule == "H-LOWVOL-1W":
            s1 = replace(scope, equity_usdt=spec.equity_usdt, gross_cap_usdt=spec.gross_cap_usdt or scope.gross_cap_usdt)
            book = book_targets(data, now, s1, min_notional)
        elif spec.rule == "S2-TSMOM-VT-1W":
            book = trend_targets(data, now, spec, min_notional)
        else:
            raise xl.ExperimentalLiveError("SLEEVE_RULE_UNKNOWN", spec.rule)
        books[spec.id] = without_event_risk(data, sd, now, book)
    return books


def load_sleeve_state(sd: Path) -> dict[str, Any]:
    return _read_json(sd / SLEEVES_FILE) or {}


def _save_sleeve_state(sd: Path, state: dict[str, Any]) -> None:
    tmp = sd / (SLEEVES_FILE + ".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(sd / SLEEVES_FILE)


def apply_sleeve_stops(data: Path, sd: Path, env: str, scope: xl.ExperimentalScope, client,
                       books: dict[str, dict[str, float]]) -> tuple[dict[str, dict[str, float]], set[str]]:
    """Zero the strategies at or beyond their own stop (alerted once) and those stopped before."""
    specs = multi_sleeves(scope, env)
    if not specs:
        return books, set()
    state = load_sleeve_state(sd)
    newly = sl.stopped(state, specs, client.marks())
    for sid, pnl in newly.items():
        spec = next(s for s in specs if s.id == sid)
        send_alert(data, env, "sleeve_stopped", f"策略 {sid} 达到停止线，已归零",
                   f"策略 {sid}（{spec.rule}，第 {spec.tier} 级）虚拟累计盈亏 {pnl:.2f} USDT，达到停止线 -{spec.stop_usdt:g} USDT；"
                   f"它的目标仓位已归零，其他策略照常。恢复需要你确认（{sd.name}/{SLEEVES_FILE}）。")
    return sl.apply_stops(books, set(newly) | sl.already_stopped(state)), set(newly)


def net_targets(books: dict[str, dict[str, float]]) -> dict[str, float]:
    return dict(books["S1"]) if list(books) == ["S1"] else sl.combine(books)


def ladder_report(data: Path, env: str, now: datetime) -> None:
    """Refresh ``ladder_report.json`` after a rebalance (scripts/ops/ladder_report.py); never fails the run."""
    import importlib.util

    try:
        spec = importlib.util.spec_from_file_location("ladder_report", Path(__file__).with_name("ladder_report.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.main(["--env", env, "--data-dir", str(data), "--now", now.isoformat()])
    except Exception as exc:  # noqa: BLE001 - a report must not fail the rebalance
        print(f"LADDER REPORT NOT WRITTEN: {type(exc).__name__}: {exc}", file=sys.stderr)


def record_sleeves(sd: Path, client, books: dict[str, dict[str, float]] | None, now: datetime,
                   halted: set[str]) -> None:
    if not books:
        return
    _save_sleeve_state(sd, sl.record_execution(load_sleeve_state(sd), books, marks=client.marks(),
                                               at=now.isoformat(), stopped=halted))


def vol_targeted_notionals(legs, spec: BookSpec, mins: dict[str, float], closes, day: date,
                           scope: xl.ExperimentalScope) -> dict[str, float]:
    """The book at the gross cap, scaled down so its ex-ante annual volatility is ``scope.target_annual_vol`` x
    equity (owner 2026-11-06); rebuilt at the scaled gross, so the exchange minimums apply to the scaled sizes."""
    notionals = book_notionals(legs, spec, min_notional=mins)
    if scope.target_annual_vol is None or not notionals:
        return notionals
    k = vol_target_scale(notionals, closes, day, equity=spec.equity_usdt, target_annual_vol=scope.target_annual_vol,
                         risk_multiplier=scope.risk_multiplier, key=_stamp_key)
    if k is None:
        raise xl.ExperimentalLiveError("BOOK_VOL_UNKNOWN", "a book symbol lacks the 28-day history its volatility "
                                                           "target needs; nothing is guessed")
    if k >= 1.0:
        return notionals
    return book_notionals(legs, replace(spec, gross_leverage=spec.gross_leverage * k), min_notional=mins)


def owner_confirms(plan_id: str, *, env: str, stdin=sys.stdin) -> bool:
    """Mainnet: the owner types the plan id at an interactive terminal. Demo: approved by the exception."""
    if env != "mainnet":
        return True
    if not stdin.isatty():
        return False
    typed = input(f"在主网执行计划 {plan_id}？请输入计划编号确认：").strip()
    return typed == plan_id


def save_plan(sd: Path, plan: xl.RebalancePlan, *, env: str, now: datetime, scope: xl.ExperimentalScope,
              unattended: bool = False, sleeve_targets: dict[str, dict[str, float]] | None = None,
              halted: set[str] = frozenset()) -> dict[str, Any]:
    plan_id = now.strftime("%Y%m%d%H%M")
    body = {"plan_id": plan_id, "env": env, "created_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=scope.plan_ttl_minutes)).isoformat(),
            "hedge": plan.hedge, "opens": list(plan.opens), "targets_usdt": plan.targets_usdt,
            "orders": [o.__dict__ for o in plan.orders], "notes": list(plan.notes)}
    if unattended:
        body["unattended"] = True
    if sleeve_targets is not None:
        body["sleeve_targets"], body["sleeves_halted"] = sleeve_targets, sorted(halted)
    (sd / "plans").mkdir(parents=True, exist_ok=True)
    (sd / "plans" / f"{plan_id}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
    return body


def _new_risk_blockers(data: Path, sd: Path, now: datetime, scope: xl.ExperimentalScope) -> list[str]:
    """The preconditions unattended-rebalance checks before new risk, for the attended path: a live stop-loss
    monitor and fresh book data (HG-UNATTENDED-1105 section 4; owner 2026-11-05 "需要补上")."""
    out = []
    silence = _monitor_silence(sd, now, scope)
    if silence:
        out.append(f"MONITOR_NOT_RUNNING: {silence}")
    newest, needed = newest_book_day(data), now.date() - timedelta(days=1)
    if newest is None or newest < needed:
        out.append(f"BOOK_DATA_STALE: newest daily bar {newest}, needed {needed}")
    return out


def cmd_plan(args, data: Path, now: datetime) -> int:
    scope = effective_scope(args.env, now)
    sd = state_dir(data, args.env)
    blockers = _new_risk_blockers(data, sd, now, scope)
    if blockers:
        print(f"REFUSED: {'; '.join(blockers)}; no plan saved", file=sys.stderr)
        return 2
    client = make_client(args.env, confirm_live=args.confirm_live)
    filters = client.filters()
    books = strategy_books(data, now, scope, args.env, {s: f.min_notional for s, f in filters.items()}, sd)
    books, halted = apply_sleeve_stops(data, sd, args.env, scope, client, books)
    targets = net_targets(books)
    if not targets:  # same guard as unattended-rebalance: an empty book would close every own position
        print("REFUSED: BOOK_EMPTY - no book targets (stale or missing daily bars?); no plan saved", file=sys.stderr)
        return 2
    plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=ledger_ownership(sd)[0])
    violations = _envelope_violations(client, plan, scope)  # free margin, per-run caps, prices
    if violations:
        print(f"REFUSED: {'; '.join(violations)}; no plan saved", file=sys.stderr)
        return 2
    body = save_plan(sd, plan, env=args.env, now=now, scope=scope,
                     sleeve_targets=books if multi_sleeves(scope, args.env) else None, halted=halted)
    print(json.dumps(body, indent=2, ensure_ascii=False))
    return 0


def cmd_approve(args, data: Path, now: datetime) -> int:
    scope = effective_scope(args.env, now)
    sd = state_dir(data, args.env)
    body = json.loads((sd / "plans" / f"{args.plan_id}.json").read_text(encoding="utf-8"))
    if body["env"] != args.env or now >= datetime.fromisoformat(body["expires_at"]):
        print("REFUSED: plan expired or for another environment", file=sys.stderr)
        return 2
    client = make_client(args.env, confirm_live=args.confirm_live)
    plan = xl.RebalancePlan(orders=tuple(xl.OrderPlan(**o) for o in body["orders"]), notes=tuple(body["notes"]),
                            hedge=body["hedge"], opens=tuple(body["opens"]), targets_usdt=body["targets_usdt"])
    # prices and free margin move between the plan and the approval: checked again before any order
    silence = _monitor_silence(sd, now, scope)
    violations = ([f"MONITOR_NOT_RUNNING: {silence}"] if silence else []) + _envelope_violations(client, plan, scope)
    if client.hedge_mode() != bool(plan.hedge):  # orders carry the plan's position sides
        violations.append(f"POSITION_MODE_CHANGED: planned in {'hedge' if plan.hedge else 'one-way'} mode; "
                          "plan again")
    if violations:
        print(f"REFUSED: {'; '.join(violations)}; nothing executed", file=sys.stderr)
        return 2
    if not owner_confirms(args.plan_id, env=args.env):
        print("REFUSED: mainnet plans need the owner's interactive confirmation", file=sys.stderr)
        return 2
    try:
        acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=args.plan_id)
        record_sleeves(sd, client, body.get("sleeve_targets") or {"S1": body.get("targets_usdt") or {}}, now,
                       set(body.get("sleeves_halted") or ()))
    except xl.ExperimentalLiveError as exc:
        send_alert(data, args.env, "order_failed", "调仓下单失败，计划已停止", str(exc))
        raise
    finally:
        own, start_ms = ledger_ownership(sd)
        save_state(sd, {"own_symbols": sorted(own), "start_ms": start_ms, "last_plan_id": args.plan_id})
    print(json.dumps({"executed": len(acks), "plan_id": args.plan_id}, ensure_ascii=False))
    return 0


def cmd_status(args, data: Path, now: datetime, *, client=None) -> dict[str, Any]:
    scope = effective_scope(args.env, now)
    client = client or make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    state = load_state(sd)
    own, start_ms = ledger_ownership(sd)
    pnl = xl.experiment_pnl(client, start_ms=start_ms, own_symbols=own) if start_ms else 0.0
    positions = [p.__dict__ for p in client.positions() if p.symbol in own]
    status = {"at": now.isoformat(), "env": args.env, "exception_id": scope.exception_id,
              "scope_expires_at": scope.expires_at.isoformat(), "pnl_usdt": pnl,
              "stop_at_usdt": -scope.cumulative_stop_usdt, "positions": positions,
              "stopped": (sd / "STOP").exists(), "last_plan_id": state.get("last_plan_id"),
              "last_unattended_run": last_unattended_run(sd)}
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


def send_summary(data: Path, env: str, title: str, body: str) -> None:
    """Immediate P2 e-mail after an unattended rebalance (HG-UNATTENDED-1105 decision 4); never raises."""
    from sigforge.notifications.adapters.email import EmailChannelAdapter
    from sigforge.notifications.daily_report import experimental_summary_event
    from sigforge.notifications.dispatcher import NotificationDispatcher

    try:
        adapter = EmailChannelAdapter.for_data_dir(data)
        dispatcher = NotificationDispatcher.for_data_dir(data, channels={adapter.name: adapter})
        event = experimental_summary_event(env, title=title, body=body,
                                           evidence_ref=f"experimental_live/{env}/ledger.jsonl", observed_at=utcnow())
        print(json.dumps({"summary": title, **dispatcher.dispatch(event, channel=adapter.name).to_dict()},
                         default=str))
    except Exception as exc:  # noqa: BLE001 - a notice failure must not fail the run
        print(f"SUMMARY NOT SENT: {type(exc).__name__}: {exc}", file=sys.stderr)


def cmd_monitor(args, data: Path, now: datetime) -> int:
    from sigforge.runtime.single_instance import SingleInstanceLock

    sd = state_dir(data, args.env)
    sd.mkdir(parents=True, exist_ok=True)
    lock = SingleInstanceLock(sd, runtime="experimental_monitor")  # the 5- and 15-minute tasks may overlap
    if not lock.acquire():
        print(f"monitor ({args.env}) already running; this run does nothing")
        return 0
    try:
        return _monitor(args, data, now)
    finally:
        lock.release()


def without_event_risk(data: Path, sd: Path, now: datetime, targets: dict[str, float]) -> dict[str, float]:
    """The book without the contracts an exit event names (new hits are recorded) or already excluded."""
    hits = er.guard(data / ANNOUNCEMENTS_RELPATH, targets, now=now)
    if hits:
        er.record_exclusions(sd, hits, now=now)
    blocked = set(er.load_exclusions(sd))
    return {s: v for s, v in targets.items() if s not in blocked}


def event_guard(data: Path, sd: Path, env: str, now: datetime, client, held: list[str]) -> list[str]:
    """Close, reduce only, the held contracts an exit event names or the exclusion list holds; record every hit;
    alert once per close (CHG-2026-11-031). Other positions are not touched and no STOP is written."""
    hits = er.guard(data / ANNOUNCEMENTS_RELPATH, held, now=now)
    if hits:
        er.record_exclusions(sd, hits, now=now)
    excluded = er.load_exclusions(sd)
    to_close = sorted(set(held) & set(excluded))
    if not to_close:
        return []
    scope = xl.load_scope(now=now, environment=env)
    plan = xl.flatten_plan(client, own_symbols=to_close)
    acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=f"event-{now:%Y%m%d%H%M}")
    lines = "\n".join(f"· {s}（{excluded[s].get('kind')}）：{excluded[s].get('title')}" for s in to_close)
    send_alert(data, env, "event_exit", "事件风险：已平仓 " + "、".join(to_close),
               f"币安公告涉及以下持仓：\n{lines}\n已只减仓平掉 {len(acks)} 笔；这些合约已列入排除名单"
               f"（{sd.name}/{er.EXCLUSIONS_FILE}），交易簿不会再开。其他仓位未动。")
    return to_close


def _monitor(args, data: Path, now: datetime) -> int:
    try:
        client = make_client(args.env, confirm_live=args.confirm_live)
        status = cmd_status(args, data, now, client=client)
        held = [p["symbol"] for p in status["positions"] if p.get("amount")]
        if event_guard(data, state_dir(data, args.env), args.env, now, client, held):
            status = cmd_status(args, data, now, client=client)
        scope = effective_scope(args.env, now)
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


def newest_book_day(data: Path) -> date | None:
    """Newest day in the crypto index daily bars (``None`` when the store is missing or empty)."""
    db = data / DAILY_BARS_RELPATH
    if not db.exists():
        return None
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        newest = conn.execute("SELECT MAX(day) FROM daily_bars").fetchone()[0]
    return date.fromisoformat(newest) if newest else None


def _acked_orders(sd: Path, plan_id: str, scope: xl.ExperimentalScope) -> int:
    """Acknowledged orders of one plan in ``ledger.jsonl`` (client order ids ``<prefix>-<plan id>-<i>``)."""
    path = sd / "ledger.jsonl"
    if not path.exists():
        return 0
    prefix = f"{scope.client_order_prefix}-{plan_id[:16]}-"
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return sum(1 for r in rows if r.get("ack") and str(r.get("client_order_id", "")).startswith(prefix))


def record_unattended_run(sd: Path, run: dict[str, Any]) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    with (sd / "unattended_runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(run, ensure_ascii=False) + "\n")


def last_unattended_run(sd: Path) -> dict[str, Any] | None:
    path = sd / "unattended_runs.jsonl"
    if not path.exists():
        return None
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else None


def _failures_in_a_row(sd: Path) -> int:
    path = sd / "unattended_runs.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []
    count = 0
    for row in reversed(rows):
        if row.get("result") != "FAILED":
            break
        count += 1
    return count


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _monitor_silence(sd: Path, now: datetime, scope: xl.ExperimentalScope) -> str | None:
    """Why the stop-loss monitor does not look alive (``None`` when it does or the scope sets no limit)."""
    if scope.monitor_max_age_minutes is None:
        return None
    status = _read_json(sd / "status.json") or {}
    try:
        age = now - datetime.fromisoformat(str(status.get("at")))
    except ValueError:
        return "no monitor status"
    limit = timedelta(minutes=scope.monitor_max_age_minutes)
    return None if age <= limit else f"last monitor status {age} ago (limit {limit})"


def _envelope_violations(client, plan: xl.RebalancePlan, scope: xl.ExperimentalScope) -> list[str]:
    """Per-run caps, free margin and price sanity (HG-UNATTENDED-1105 section 4)."""
    out = xl.run_limit_violations(plan, scope)
    need = xl.required_margin_usdt(plan, scope) * scope.margin_buffer
    if need > 0:
        free = client.available_balance_usdt()
        if free < need:
            out.append(f"BALANCE_INSUFFICIENT: {free:.2f} USDT free < {need:.2f} USDT needed")
    if scope.max_price_deviation is not None and plan.orders:
        marks = client.marks()
        closes = {s: client.prev_daily_close(s) for s in sorted({o.symbol for o in plan.orders})}
        out += xl.price_deviations(marks, closes, scope.max_price_deviation)
    return out


def cmd_unattended_rebalance(args, data: Path, now: datetime) -> int:
    """Plan and execute without the owner (HG-EXEC-INFRA-1105 decision 4; mainnet: HG-UNATTENDED-1105)."""
    sd = state_dir(data, args.env)
    run: dict[str, Any] = {"at": now.isoformat(), "env": args.env, "plan_id": None, "executed": 0}
    scope = None
    try:
        scope = effective_scope(args.env, now)
        if args.env not in UNATTENDED_ENVS and not (args.env == "mainnet" and scope.mainnet_unattended):
            print(f"REFUSED: the scope does not allow unattended rebalancing on {args.env}", file=sys.stderr)
            return 2
        if (sd / "STOP").exists():
            record_unattended_run(sd, {**run, "result": "STOPPED"})
            print(json.dumps({"stopped": True, "executed": 0}))
            return 3
        if (sd / STOP_UNATTENDED).exists():
            record_unattended_run(sd, {**run, "result": "DISABLED"})
            print(json.dumps({"disabled": True, "executed": 0}))
            return 3
        own, start_ms = ledger_ownership(sd)
        if args.env == "mainnet" and scope.unattended_requires_prior_attended_rebalance and start_ms is None:
            raise xl.ExperimentalLiveError("FIRST_MAINNET_REBALANCE_NEEDS_OWNER",
                                           "the first mainnet plan is approved by the owner at a terminal")
        silence = _monitor_silence(sd, now, scope)
        if silence:
            raise xl.ExperimentalLiveError("MONITOR_NOT_RUNNING", silence)
        newest, needed = newest_book_day(data), now.date() - timedelta(days=1)
        if newest is None or newest < needed:
            raise xl.ExperimentalLiveError("BOOK_DATA_STALE", f"newest daily bar {newest}, needed {needed}")
        client = make_client(args.env, confirm_live=args.confirm_live)
        filters = client.filters()
        books = strategy_books(data, now, scope, args.env, {s: f.min_notional for s, f in filters.items()}, sd)
        books, halted = apply_sleeve_stops(data, sd, args.env, scope, client, books)
        targets = net_targets(books)
        if not targets:
            raise xl.ExperimentalLiveError("BOOK_EMPTY", "no book targets; an empty book would close every position")
        plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=own)
        if scope.warning_loss_usdt is not None and start_ms is not None:
            pnl = xl.experiment_pnl(client, start_ms=start_ms, own_symbols=own)
            if pnl <= -scope.warning_loss_usdt and any(o.purpose == "increase" for o in plan.orders):
                plan = xl.reductions_only(plan)
                send_alert(data, args.env, "warning_line", "亏损预警线：本次只减仓",
                           f"累计盈亏 {pnl:.2f} USDT，达到预警线 -{scope.warning_loss_usdt:g} USDT，本次调仓只执行减仓。"
                           f"累计亏损 {scope.cumulative_stop_usdt:g} USDT 时会全部平仓。")
        violations = _envelope_violations(client, plan, scope)
        if violations:
            raise xl.ExperimentalLiveError(violations[0].split(":")[0], "; ".join(violations))
        multi = bool(multi_sleeves(scope, args.env))
        run["plan_id"] = save_plan(sd, plan, env=args.env, now=now, scope=scope, unattended=True,
                                   sleeve_targets=books if multi else None, halted=halted)["plan_id"]
        try:
            acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=run["plan_id"])
            record_sleeves(sd, client, books, now, halted)  # the single book is attributed as S1 too
        finally:
            own_after, start_after = ledger_ownership(sd)
            save_state(sd, {"own_symbols": sorted(own_after), "start_ms": start_after, "last_plan_id": run["plan_id"]})
    except Exception as exc:  # noqa: BLE001 - every unattended failure is alerted, never retried
        error = f"{type(exc).__name__}: {exc}"
        executed = _acked_orders(sd, run["plan_id"], scope) if run["plan_id"] and scope else 0
        record_unattended_run(sd, {**run, "executed": executed, "result": "FAILED", "error": error})
        send_alert(data, args.env, "rebalance_failed", "无人值守调仓失败或被阻断，未重试",
                   f"{error}；本次已成交 {executed} 笔。下次运行在下周，或由你手动 plan / approve。")
        limit = scope.consecutive_failure_limit if scope else None
        if limit and _failures_in_a_row(sd) >= limit:
            (sd / STOP_UNATTENDED).write_text(f"{limit} unattended failures in a row, last at {now.isoformat()}",
                                              encoding="utf-8")
            send_alert(data, args.env, "unattended_disabled", "无人值守调仓已熔断",
                       f"连续 {limit} 次失败或被阻断，已写入 {STOP_UNATTENDED}，停用无人值守调仓；"
                       "终端手动调仓仍可用。查明原因后删除该文件即可恢复。")
        print(f"UNATTENDED REBALANCE FAILED: {error}", file=sys.stderr)
        return 2
    notional = sum(abs(o.notional_usdt) for o in plan.orders)
    ladder_report(data, args.env, now)
    record_unattended_run(sd, {**run, "executed": len(acks), "result": "OK", "orders": len(plan.orders),
                               "notional_usdt": notional, "notes": list(plan.notes)})
    if args.env == "mainnet":
        notes = "".join(f"\n· {n}" for n in plan.notes)
        send_summary(data, args.env, f"调仓完成：成交 {len(acks)} 笔",
                     f"计划 {run['plan_id']}：{len(plan.orders)} 笔订单，成交 {len(acks)} 笔，"
                     f"单边名义约 {notional:.2f} USDT。{notes}")
    print(json.dumps({"plan_id": run["plan_id"], "executed": len(acks)}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "approve", "status", "monitor", "flatten",
                                            "unattended-rebalance"])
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
    if args.command == "unattended-rebalance":
        return cmd_unattended_rebalance(args, data, now)
    client = make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    print(json.dumps({"closed": flatten(client, sd, ledger_ownership(sd)[0], "manual flatten")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
