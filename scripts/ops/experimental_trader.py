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
               the trader owns and write ``STOP`` (scheduled). After the signed scope expires it closes every
               position the trader owns (reduce only), writes ``STOP`` and alerts once; 14, 7 and 1 days before
               the expiry it reminds the owner once each (CHG-2026-11-040);
- ``flatten``  close every position the trader owns and write ``STOP`` (``--operator`` / ``--reason`` go into it);
- ``close``    one contract the trader owns, from the OMS page (CHG-2026-11-062): ``--symbol`` joins the exclusion list
               (``event_exclusions.json``, kind ``MANUAL_CLOSE``, so no later rebalance reopens it until the owner
               removes the entry), then, under the trade lock, its whole position is closed reduce only at market and
               its exchange-side exits are cancelled. A contract the trader never opened is refused; mainnet needs
               ``--confirm-live``. With the lock busy the contract stays excluded and the next monitor run closes it;
- ``event-sleeve``  the daily run of the event strategy S4 (事件型策略, CHG-2026-11-038): new-perpetual events from
               the announcements, entries after the entry-day close, exits after day 21, the market-index hedge;
               only S4's own contracts, each at its own isolated leverage; ``--dry-run`` prints the plan and changes
               nothing. New entries need the owner's funding confirmation in the scope, a wallet at the funded level,
               a live monitor, fresh announcements and no stop; exits never need new risk;
- exits inside the week (CHG-2026-11-042): where the scope gives S1 ``exits`` for the environment (the demo
               forward test of the short-leg stop and take-profit at 2 weekly sigma), each rebalance sets the levels
               (``s1_exits.json``) and the monitor closes S1's share of a position whose mark goes through one;
- exchange-side exits (CHG-2026-11-045): where the scope lists the environment in S1's
               ``exits.exchange_environments`` (mainnet), the levels are conditional orders on the venue
               (``create_exit_order``, closePosition at the mark): cancelled before every rebalance and placed again
               after it; the monitor cancels the sibling when one fired and books it; a symbol whose orders could
               not be placed falls back to the monitor closing it at the mark; every flatten cancels them;
- ``set-exits``  place the exchange-side exits now for S1's current positions of the leg (they are replaced at the
               next rebalance);
- ``unattended-rebalance``  plan and execute in one run without the owner, **demo only**
               (模拟环境无人值守调仓, HG-EXEC-INFRA-1105 decision 4; scheduled weekly). Refuses, with a P0
               alert and no retry, when the scope is expired, the daily bars are stale (a member of the month
               without yesterday's bar; ``--wait-for-data-minutes`` first waits for them, placing nothing, since a
               machine waking from sleep starts the rebalance together with the index refresh that writes them
               one symbol at a time), the book comes out empty (it would otherwise close every position), or an order
               fails; stands still without an alert while ``STOP`` exists. Every run is appended to
               ``unattended_runs.jsonl``.

State: ``<data>/experimental_live/<env>/`` (``state.json``, ``plans/``, ``ledger.jsonl``, ``STOP``,
``unattended_runs.jsonl``; S4: ``s4_events.json``, ``s4_runs.jsonl``, ``STOP_S4``).
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application import event_risk as er
from sigforge.application import event_sleeve as es
from sigforge.application import experimental_live as xl
from sigforge.application import ladder as ld
from sigforge.application import leg_exits as lx
from sigforge.application import sleeves as sl
from sigforge.application.low_vol_book import BookSpec, book_notionals, target_legs, vol_28d_at
from sigforge.application.trend_book import TrendSpec, trend_notionals
from sigforge.application.universe_quality import apply_intraday_leverage_cap, eligible, intraday_ranges
from sigforge.layer2_factor.portfolio_risk import vol_target_scale

# HG-EXEC-INFRA-1105 decision 4: demo may always rebalance without the owner; mainnet only when the signed
# scope says ``mainnet_unattended`` (HG-UNATTENDED-1105, CHG-2026-11-022).
UNATTENDED_ENVS = ("demo",)
STOP_UNATTENDED = "STOP_UNATTENDED"  # written by the two-failure circuit breaker; the owner removes it
EXPIRY_REMINDER_DAYS = (14, 7, 1)  # the monitor reminds the owner before the signed scope expires
EXPIRY_REMINDERS_FILE = "scope_reminders.json"
DAILY_BARS_RELPATH = Path("research") / "crypto_index" / "daily_bars.db"
ANNOUNCEMENTS_RELPATH = Path("announcements") / "binance.db"  # the event-risk guard reads it (CHG-2026-11-031)
SLEEVES_FILE = "sleeves.json"  # virtual attribution of each strategy (CHG-2026-11-032)
LISTING_CATALOG = 48  # New Cryptocurrency Listing: the S4 events (CHG-2026-11-038)
ANNOUNCEMENTS_MAX_AGE = timedelta(hours=2)  # the source-health limit of the 30-minute announcement sync
S4_RUNS_FILE = "s4_runs.jsonl"
MONITOR_HEALTH_FILE = "monitor_health.json"  # consecutive failed monitor runs (CHG-2026-11-055)
MONITOR_ALERT_AFTER = 3  # failed runs in a row before an outage is alerted (5-minute task: ~15 minutes)
DATA_WAIT_POLL_SECONDS = 30  # unattended-rebalance --wait-for-data-minutes: how often the daily bars are checked
MONITOR_REALERT_EVERY = 72  # further failures between reminders while the outage lasts (~6 hours)
MONITOR_FAILED_STATE = "monitor_failed"
MONITOR_RECOVERED_STATE = "monitor_recovered"
TRADE_LOCK_WAIT_SECONDS = 600  # the weekly rebalance and the daily event run never trade at the same time
KILL_SWITCH_FILE = "kill_switch.json"  # the last backend Kill Switch reading acted on (alerts on a change only)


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


def _acked_rows(sd: Path) -> list[dict[str, Any]]:
    path = sd / "ledger.jsonl"
    if not path.exists():
        return []
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return [r for r in rows if r.get("ack")]


def strategy_ownership(sd: Path, scope: xl.ExperimentalScope) -> dict[str, tuple[set[str], int | None]]:
    """``{"S1": (symbols, first ack ms), "S4": (...)}``. A symbol any event-strategy order touched (client order
    ids ``<prefix>-s4...``) is S4's; every other acknowledged symbol is the weekly book's. Without S4 orders this
    is exactly ``ledger_ownership``."""
    s4_prefix = f"{scope.client_order_prefix}-{es.PLAN_PREFIX}"
    rows = _acked_rows(sd)
    s4 = {r["order"]["symbol"] for r in rows if str(r.get("client_order_id", "")).startswith(s4_prefix)}
    out: dict[str, tuple[set[str], int | None]] = {}
    for sid, mine in (("S1", [r for r in rows if r["order"]["symbol"] not in s4]),
                      ("S4", [r for r in rows if r["order"]["symbol"] in s4])):
        times = [int(datetime.fromisoformat(r["at"]).timestamp() * 1000) for r in mine]
        out[sid] = ({r["order"]["symbol"] for r in mine}, min(times) if times else None)
    return out


def event_strategy(scope: xl.ExperimentalScope, env: str) -> tuple[sl.SleeveSpec, es.EventSpec] | None:
    """The event strategy of ``env`` (S4) with its parameters, or ``None``."""
    for spec in sl.for_environment(scope.sleeves, env):
        if spec.rule == es.RULE and spec.event:
            return spec, es.parse_event_spec(spec.event)
    return None


def load_event_state(sd: Path) -> dict[str, Any]:
    return _read_json(sd / es.STATE_FILE) or {}


def save_event_state(sd: Path, state: dict[str, Any]) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    tmp = sd / (es.STATE_FILE + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(sd / es.STATE_FILE)


def trade_lock(sd: Path, *, wait_seconds: float = TRADE_LOCK_WAIT_SECONDS):
    """The trading lock of ``sd`` (separate from the monitor's), waited for; ``None`` when it stays busy."""
    from sigforge.runtime.single_instance import SingleInstanceLock

    lock = SingleInstanceLock(sd / "locks" / "trade", runtime="experimental_trade")
    deadline = time.monotonic() + wait_seconds
    while not lock.acquire():
        if time.monotonic() >= deadline:
            return None
        time.sleep(5)
    return lock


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
    return xl.ExperimentalFuturesClient(api_key=cred.api_key, api_secret=cred.api_secret, base_url=profile.endpoint,
                                        fallback_request=_second_route())


def _second_route():
    """The configured local proxy (``data_proxy``) as the route a failed direct connection retries on."""
    try:
        from sigforge.core.config.settings import load_sigforge_settings

        proxy = load_sigforge_settings("config").data_proxy
        url = proxy.https_proxy or proxy.http_proxy
    except Exception:  # noqa: BLE001 - no second route rather than no trader
        return None
    return xl.proxy_request(url) if url else None


def _load_daily_bars_db(data: Path) -> dict[str, dict[str, float]]:
    closes: dict[str, dict[str, float]] = {}
    db = data / DAILY_BARS_RELPATH
    if not db.exists():
        return closes
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[f"{day}T00:00:00+00:00"] = float(close)
    return closes


def target_council_symbols(data: Path) -> tuple[list[str], str | None]:
    """The 30 scanned contracts from the latest Research Target Council run (finalists + rejected, deduplicated)."""
    from sigforge.application.target_discovery import store as td_store

    runs = td_store.list_runs(data, limit=1)
    if not runs:
        return [], None
    latest = runs[0]
    limit = int((latest.get("parameters") or {}).get("scan_limit") or 30)
    seen: set[str] = set()
    out: list[str] = []
    for bucket in ("finalists", "rejected"):
        for row in latest.get(bucket) or []:
            raw = str((row or {}).get("symbol") or "").replace("/", "").split(":")[0].strip().upper()
            if raw and raw not in seen:
                seen.add(raw)
                out.append(raw)
                if len(out) >= limit:
                    return out, str(latest.get("selection_id") or "") or None
    return out, str(latest.get("selection_id") or "") or None


def _book_inputs(data: Path, now: datetime, *, scope: xl.ExperimentalScope | None = None,
                 client=None, quality_notes: list[str] | None = None
                 ) -> tuple[list[str], dict[str, str], dict[str, dict[str, float]]]:
    """Universe members, their perpetual codes, and daily closes (Crypto 20 or Target Council 30)."""
    if scope is not None and scope.universe_source == "target_council_30":
        members, _ = target_council_symbols(data)
        closes = _load_daily_bars_db(data)
        quality = scope.universe_quality
        if quality is not None:
            members = _apply_universe_quality(members, closes, quality, client, quality_notes)
        else:
            needed_key = _stamp_key(now.date() - timedelta(days=1))
            if client is not None and hasattr(client, "daily_closes"):
                for sym in members:
                    existing = closes.get(sym) or {}
                    if needed_key not in existing or len(existing) < 90:
                        try:
                            fetched = client.daily_closes(sym, limit=100)
                            if fetched:
                                closes.setdefault(sym, {}).update(fetched)
                        except Exception:  # noqa: BLE001 - one bad/new contract must not break the other 29
                            continue
        return members, {s: s for s in members}, closes

    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view

    contract = load_index_contract(data / CONTRACT_RELPATH)
    members = list(month_view(contract, now).members)
    perp = {s: contract.perp_symbols.get(s, s) for s in members}
    closes = _load_daily_bars_db(data)
    return members, perp, closes


def _apply_universe_quality(members: list[str], closes: dict[str, dict[str, float]], quality, client,
                            notes: list[str] | None) -> list[str]:
    """Drop council names that fail the liquidity / range / wick gate. Missing bars fail closed."""
    kept: list[str] = []
    limit = max(120, int(quality.min_history_days) + 5)
    for sym in members:
        if client is None or not hasattr(client, "daily_ohlc"):
            if notes is not None:
                notes.append(f"{sym}: quality gate, daily bars unavailable")
            continue
        try:
            bars = client.daily_ohlc(sym, limit=limit)
        except Exception:  # noqa: BLE001 - one unreadable contract stays out; the rest of the pool continues
            if notes is not None:
                notes.append(f"{sym}: quality gate, klines failed")
            continue
        for bar in bars:
            if bar.complete and bar.close > 0:
                closes.setdefault(sym, {})[f"{bar.day}T00:00:00+00:00"] = bar.close
        ok, why = eligible(bars, quality)
        if ok:
            kept.append(sym)
        elif notes is not None:
            notes.append(f"{sym}: {why}")
    return kept


def book_targets(data: Path, now: datetime, scope: xl.ExperimentalScope,
                 min_notional: dict[str, float], *,
                 inputs: tuple[list[str], dict[str, str], dict[str, dict[str, float]]] | None = None,
                 client=None) -> dict[str, float]:
    members, perp, closes = inputs or _book_inputs(data, now, scope=scope, client=client)
    spec = BookSpec(equity_usdt=scope.equity_usdt, gross_leverage=scope.gross_cap_usdt / scope.equity_usdt,
                    symbol_leverage=scope.symbol_leverage, excluded=tuple(scope.excluded_symbols))
    mins = {s: min_notional.get(perp[s], spec.default_min_notional_usdt) for s in members}
    notionals = vol_targeted_notionals(target_legs(members, closes, now.date()), spec, mins, closes, now.date(), scope)
    return {perp.get(s, s): v for s, v in notionals.items()}


def _stamp_key(d: date) -> str:
    return f"{d.isoformat()}T00:00:00+00:00"


def trend_targets(data: Path, now: datetime, spec: sl.SleeveSpec, min_notional: dict[str, float], *,
                  scope: xl.ExperimentalScope | None = None,
                  inputs: tuple[list[str], dict[str, str], dict[str, dict[str, float]]] | None = None,
                  client=None) -> dict[str, float]:
    """S2-TSMOM-VT-1W on the active universe (application/trend_book)."""
    members, perp, closes = inputs or _book_inputs(data, now, scope=scope, client=client)
    tspec = TrendSpec(equity_usdt=spec.equity_usdt, target_annual_vol=spec.target_annual_vol or 0.25,
                      risk_multiplier=spec.risk_multiplier, max_gross_usdt=spec.max_gross_usdt or 2 * spec.equity_usdt,
                      excluded=tuple(spec.excluded_symbols))
    mins = {s: min_notional.get(perp[s], tspec.default_min_notional_usdt) for s in members}
    return {perp.get(s, s): v for s, v in trend_notionals(members, closes, now.date(), tspec, min_notional=mins).items()}


def multi_sleeves(scope: xl.ExperimentalScope, env: str) -> list[sl.SleeveSpec]:
    """The weekly-book strategies of ``env`` when there are several; empty = the single legacy book. The event
    strategy (S4) trades its own contracts daily and is never part of the weekly net target."""
    specs = [s for s in sl.for_environment(scope.sleeves, env) if s.rule != es.RULE]
    return specs if len(specs) > 1 else []


def effective_scope(env: str, now: datetime, *, allow_expired: bool = False) -> xl.ExperimentalScope:
    """The signed scope; with several strategies the account limits are their sums (caps, stops, warning line).
    ``allow_expired``: the reduce-only paths (status, monitor) read it after it expired."""
    scope = xl.load_scope(now=now, environment=env, allow_expired=allow_expired)
    scope = replace(scope, sleeves=tuple(sl.active(scope.sleeves, env, now)))  # the day's strategies at their tiers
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
                   sd: Path, *, client=None,
                   inputs: tuple[list[str], dict[str, str], dict[str, dict[str, float]]] | None = None
                   ) -> dict[str, dict[str, float]]:
    """Each strategy's book without the contracts the event-risk guard excludes."""
    use_inputs = scope.universe_source == "target_council_30"
    shared_inputs = inputs if inputs is not None else (_book_inputs(data, now, scope=scope, client=client) if use_inputs else None)
    specs = multi_sleeves(scope, env)
    if not specs:
        target_map = (book_targets(data, now, scope, min_notional, inputs=shared_inputs)
                      if use_inputs else book_targets(data, now, scope, min_notional))
        return {"S1": without_event_risk(data, sd, now, target_map)}
    books = {}
    for spec in specs:
        if spec.needs_demo_promotion(env):
            passed, why = demo_promoted(data, spec.id)
            if not passed:  # held back this run; the others trade
                books[spec.id] = {}
                send_alert(data, env, "sleeve_gated", f"策略 {spec.id} 本次不上{env}",
                           f"策略 {spec.id}（{spec.rule}）在模拟盘第 0 级的条件尚未满足：{why}。本次它的目标为空，其他策略照常。")
                continue
        if spec.rule in {"H-LOWVOL-1W", "S1-COUNCIL-LOWVOL-1W"}:
            s1 = replace(scope, equity_usdt=spec.equity_usdt, gross_cap_usdt=spec.gross_cap_usdt or scope.gross_cap_usdt)
            book = (book_targets(data, now, s1, min_notional, inputs=shared_inputs)
                    if use_inputs else book_targets(data, now, s1, min_notional))
        elif spec.rule == "S2-TSMOM-VT-1W":
            book = (trend_targets(data, now, spec, min_notional, scope=scope, inputs=shared_inputs)
                    if use_inputs else trend_targets(data, now, spec, min_notional))
        else:
            raise xl.ExperimentalLiveError("SLEEVE_RULE_UNKNOWN", spec.rule)
        books[spec.id] = without_event_risk(data, sd, now, book)
    return books


def compute_dynamic_leverages(
    client,
    plan: xl.RebalancePlan,
    *,
    scope: xl.ExperimentalScope,
    closes: dict[str, dict[str, float]],
    now: datetime,
) -> tuple[dict[str, int], dict[str, dict[str, Any]]]:
    """Per-symbol maximum safe isolated leverage (1x..37x) via Frozen Zone ``optimize_symbol_leverage``."""
    if not scope.dynamic_leverage:
        return {}, {}
    from sigforge.layer5_execution.risk.leverage_engine import (
        ABSOLUTE_MAX_LEVERAGE,
        DynamicLeverageInputs,
        optimize_symbol_leverage,
        resolve_binance_bracket,
    )

    system_cap = min(ABSOLUTE_MAX_LEVERAGE, scope.max_symbol_leverage or ABSOLUTE_MAX_LEVERAGE)
    try:
        brackets = client.leverage_brackets() if hasattr(client, "leverage_brackets") else {}
    except Exception:  # noqa: BLE001 - degrade safely to scope default if bracket query fails
        brackets = {}
    marks = client.marks()
    try:
        free_margin = float(client.available_balance_usdt())
    except Exception:  # noqa: BLE001
        free_margin = float(scope.equity_usdt)

    symbols = sorted(set(plan.opens) | {o.symbol for o in plan.orders if o.purpose == "increase"} | set(plan.targets_usdt))
    leverages: dict[str, int] = {}
    details: dict[str, dict[str, Any]] = {}
    for sym in symbols:
        target_val = float(plan.targets_usdt.get(sym, 0.0))
        notional = abs(target_val)
        if notional <= 0:
            order_match = next((o for o in plan.orders if o.symbol == sym and o.purpose == "increase"), None)
            if order_match is None:
                continue
            notional = abs(float(order_match.notional_usdt))
            side = "LONG" if order_match.side == "BUY" else "SHORT"
        else:
            side = "LONG" if target_val >= 0 else "SHORT"
        mark = float(marks.get(sym) or 0.0)
        if mark <= 0:
            leverages[sym] = scope.symbol_leverage
            details[sym] = {"leverage": scope.symbol_leverage, "binding": "NO_MARK_FALLBACK"}
            continue
        vol_w = lx.weekly_sigma(closes.get(sym, {}), now.date()) or 0.15
        stop_dist = max(0.015, min(0.08, vol_w * 0.32))
        stop_px = mark * (1.0 - stop_dist) if side == "LONG" else mark * (1.0 + stop_dist)
        sym_brackets = brackets.get(sym, ())
        if not brackets and hasattr(client, "leverage_brackets"):
            # Venue bracket call failed or returned empty: stay at safe default leverage
            leverages[sym] = scope.symbol_leverage
            details[sym] = {"leverage": scope.symbol_leverage, "binding": "BRACKETS_UNAVAILABLE_FALLBACK"}
            continue
        dec = optimize_symbol_leverage(
            DynamicLeverageInputs(
                symbol=sym,
                side=side,  # type: ignore[arg-type]
                equity_usdt=Decimal(str(max(scope.equity_usdt, 1.0))),
                free_margin_usdt=Decimal(str(max(free_margin, notional))),
                position_notional_usdt=Decimal(str(notional)),
                entry_price=Decimal(str(mark)),
                stop_price=Decimal(str(stop_px)),
                max_loss_usdt=Decimal(str(max(scope.cumulative_stop_usdt, notional * stop_dist * 1.1))),
                volatility_weekly_pct=Decimal(str(vol_w)),
                liquidity_score=Decimal("0.90"),
                venue_brackets=sym_brackets,
                system_max_leverage=system_cap,
                liquidation_buffer_pct=Decimal("0.15"),
            )
        )
        if dec.feasible and dec.leverage >= 1:
            chosen = int(dec.leverage)
            binding = dec.binding_constraint
            bracket_max = dec.matched_bracket.max_leverage
        else:
            bracket = resolve_binance_bracket(
                Decimal(str(notional)),
                sym_brackets,
                default_max_leverage=scope.symbol_leverage,
            )
            vol_cap = max(1, int(1.60 / max(vol_w, 0.01)))
            chosen = max(1, min(bracket.max_leverage, system_cap, vol_cap))
            binding = f"FALLBACK:{dec.binding_constraint}"
            bracket_max = bracket.max_leverage
        if scope.intraday_range_trigger is not None and scope.intraday_range_max_leverage is not None:
            try:
                bars = client.daily_ohlc(sym, limit=3) if hasattr(client, "daily_ohlc") else []
            except Exception:  # noqa: BLE001 - an unreadable range is not a calm day
                bars = []
            chosen, cap_binding = apply_intraday_leverage_cap(
                chosen, intraday_ranges(bars),
                trigger=scope.intraday_range_trigger, cap=scope.intraday_range_max_leverage)
            if cap_binding:
                binding = cap_binding
        leverages[sym] = chosen
        details[sym] = {
            "leverage": chosen,
            "bracket_max": bracket_max,
            "binding": binding,
            "weekly_vol": round(vol_w, 4),
        }
    return leverages, details


def exit_spec_for(scope: xl.ExperimentalScope, env: str) -> lx.LegExitSpec | None:
    """S1's exits inside the week for ``env`` (``None``: none there)."""
    for spec in sl.for_environment(scope.sleeves, env):
        if spec.id == "S1" and spec.exits:
            ex = lx.parse_exit_spec(spec.exits)
            return ex if ex.applies(env) else None
    return None


def leg_sigmas(data: Path, now: datetime, symbols, *,
               scope: xl.ExperimentalScope | None = None,
               inputs: tuple[list[str], dict[str, str], dict[str, dict[str, float]]] | None = None,
               client=None) -> dict[str, float]:
    """Weekly volatility (28-day daily volatility x sqrt 7) of the given perpetuals."""
    members, perp, closes = inputs or _book_inputs(data, now, scope=scope, client=client)
    member_of = {perp.get(m, m): m for m in members}
    out = {}
    for sym in symbols:
        sig = lx.weekly_sigma(closes.get(member_of.get(sym, sym), {}), now.date())  # the bars may lag a day or two
        if sig:
            out[sym] = sig
    return out


def set_leg_exits(data: Path, sd: Path, env: str, scope: xl.ExperimentalScope, client, books, now: datetime,
                  plan_id: str, *,
                  inputs: tuple[list[str], dict[str, str], dict[str, dict[str, float]]] | None = None) -> None:
    """After a rebalance: the week's levels for S1's positions of the leg (replacing last week's); placed on the
    venue where the exits are exchange-side."""
    spec = exit_spec_for(scope, env)
    if spec is None or not books:
        return
    s1 = dict(books.get("S1") or {})
    syms = [s for s, n in s1.items() if spec.holds(float(n))]
    sigmas = (leg_sigmas(data, now, syms, scope=scope, inputs=inputs, client=client)
              if scope.universe_source == "target_council_30" else leg_sigmas(data, now, syms))
    state = lx.set_levels(s1, client.marks(), sigmas, spec, at=now, plan_id=plan_id)
    if spec.exchange_side(env):
        state = place_exchange_exits(data, sd, env, scope, client, state, tag=f"x{plan_id[2:]}", now=now,
                                     skip=_shared_with_others(state, books))
    sd.mkdir(parents=True, exist_ok=True)
    (sd / lx.STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")


def exchange_exits_active(scope: xl.ExperimentalScope, env: str) -> bool:
    spec = exit_spec_for(scope, env)
    return bool(spec and spec.exchange_side(env))


def cancel_exchange_exits(client, symbols) -> None:
    """Cancel the conditional orders of ``symbols`` (before a rebalance: a closePosition order left on a symbol
    would close next week's position at last week's level)."""
    for sym in sorted(set(symbols)):
        client.cancel_exit_orders(sym)


def _audit_exit_order(sd: Path, row: dict[str, Any]) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    with (sd / "exit_orders.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _shared_with_others(state: dict[str, Any], books: dict[str, dict[str, float]]) -> set[str]:
    """S1's levels on a contract another strategy also holds: a closePosition order would close its share too."""
    return {s for s in (state.get("levels") or {})
            if any(abs(float(b.get(s, 0.0))) > 1e-12 for sid, b in books.items() if sid != "S1")}


def place_exchange_exits(data: Path, sd: Path, env: str, scope: xl.ExperimentalScope, client,
                         state: dict[str, Any], *, tag: str, now: datetime, skip=()) -> dict[str, Any]:
    """Place both orders of every open level; a symbol where one fails is cancelled whole and left to the
    monitor (closing at the mark), with one alert. ``skip``: contracts another strategy also holds, left to the
    monitor (it closes S1's share only)."""
    filters = client.filters()
    orders = [o for o in lx.exit_orders(state, {s: f.tick for s, f in filters.items()}, prefix=scope.client_order_prefix,
                                        tag=tag) if o["symbol"] not in set(skip)]
    placed: dict[str, dict[str, Any]] = {}
    failed: dict[str, str] = {}
    for o in orders:
        if o["symbol"] in failed:
            continue
        try:
            ack = client.create_exit_order(symbol=o["symbol"], kind=o["kind"], side=o["side"],
                                           trigger_price=o["trigger_price"], client_algo_id=o["client_algo_id"])
            placed.setdefault(o["symbol"], {})[o["kind"]] = {"client_algo_id": o["client_algo_id"],
                                                             "trigger_price": o["trigger_price"],
                                                             "algo_id": ack.get("algoId")}
            _audit_exit_order(sd, {"at": now.isoformat(), **o, "ack": ack})
        except Exception as exc:  # noqa: BLE001 - one symbol failing must not leave the others unprotected
            failed[o["symbol"]] = f"{type(exc).__name__}: {exc}"
            placed.pop(o["symbol"], None)
            _audit_exit_order(sd, {"at": now.isoformat(), **o, "error": failed[o["symbol"]]})
            try:
                client.cancel_exit_orders(o["symbol"])
            except Exception as cancel_exc:  # noqa: BLE001
                failed[o["symbol"]] += f"; cancel: {cancel_exc}"
    out = {**state, "orders": placed, "orders_failed": failed, "monitor_only": sorted(set(skip))}
    if failed:
        send_alert(data, env, "exit_orders_failed", "交易所止损止盈单下单失败，改由监控执行",
                   "以下 S1 空头的交易所条件单没有挂上，改由 5 分钟监控在标记价穿过触发价时平仓：\n"
                   + "\n".join(f"· {s}：{e}" for s, e in sorted(failed.items())))
    return out


def restore_exits(data: Path, sd: Path, env: str, scope: xl.ExperimentalScope, client, old: dict[str, Any],
                  now: datetime) -> None:
    """A rebalance cancelled the week's exchange-side exits and then failed (proposal section 4.2 (2)): place them
    again for S1's shorts still open on the same side; a level whose position is gone or turned is dropped. A symbol
    whose orders fail is left to the monitor, alerted (``place_exchange_exits``). Never raises: the rebalance's own
    failure is what the caller reports."""
    try:
        done = old.get("done") or {}
        held = _net_held(client)
        keep = {s: lv for s, lv in (old.get("levels") or {}).items()
                if s not in done and held.get(s) and (float(held[s]) > 0) == (lv["side"] > 0)}
        if not keep:
            return
        cancel_exchange_exits(client, set(keep))  # none of the old orders may stay doubled
        state = place_exchange_exits(data, sd, env, scope, client, {**old, "levels": keep}, tag=f"r{now:%y%m%d%H%M}",
                                     now=now, skip=set(old.get("monitor_only") or ()))
        (sd / lx.STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - the monitor still closes at the mark; the owner hears of it
        print(f"EXITS NOT RESTORED: {type(exc).__name__}: {exc}", file=sys.stderr)
        send_alert(data, env, "exit_orders_failed", "调仓失败后未能恢复交易所止损止盈单",
                   f"调仓在撤掉 S1 空头的交易所条件单之后失败，重新挂单也失败：{type(exc).__name__}: {exc}。"
                   "请运行 set-exits，或等下一次调仓。")


def cmd_set_exits(args, data: Path, now: datetime) -> int:
    """Place the exchange-side exits now for S1's current positions of the leg (levels from the current marks)."""
    scope = effective_scope(args.env, now)
    spec = exit_spec_for(scope, args.env)
    if not spec or not spec.exchange_side(args.env):
        print(f"REFUSED: the scope gives S1 no exchange-side exits on {args.env}", file=sys.stderr)
        return 2
    sd = state_dir(data, args.env)
    client = make_client(args.env, confirm_live=args.confirm_live)
    s1_own = strategy_ownership(sd, scope)["S1"][0]
    marks = client.marks()
    book = {s: q * marks[s] for s, q in _net_held(client).items() if s in s1_own and q and s in marks}
    old = _read_json(sd / lx.STATE_FILE) or {}
    syms = [s for s, n in book.items() if spec.holds(n)]
    sigmas = (leg_sigmas(data, now, syms, scope=scope, client=client)
              if scope.universe_source == "target_council_30" else leg_sigmas(data, now, syms))
    plan_id = now.strftime("%Y%m%d%H%M")
    state = lx.set_levels(book, marks, sigmas, spec, at=now, plan_id=plan_id)
    if args.dry_run:  # what would be placed; nothing cancelled or sent
        filters = client.filters()
        orders = lx.exit_orders(state, {s: f.tick for s, f in filters.items()}, prefix=scope.client_order_prefix,
                                tag=f"x{plan_id[2:]}")
        print(json.dumps({"dry_run": True, "levels": state["levels"], "orders": orders, "skipped": state["skipped"]},
                         indent=2, ensure_ascii=False))
        return 0
    cancel_exchange_exits(client, set(book) | set(old.get("levels") or {}))
    others = {sid: dict(e.get("targets") or {}) for sid, e in load_sleeve_state(sd).items() if sid != "S1"}
    state = place_exchange_exits(data, sd, args.env, scope, client, state, tag=f"x{plan_id[2:]}", now=now,
                                 skip=_shared_with_others(state, others))
    (sd / lx.STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps({"levels": state["levels"], "orders": state["orders"], "orders_failed": state["orders_failed"],
                      "skipped": state["skipped"]}, indent=2, ensure_ascii=False))
    return 0 if not state["orders_failed"] else 2


def run_leg_exits(data: Path, sd: Path, env: str, now: datetime, client, scope: xl.ExperimentalScope) -> list[str]:
    """Close S1's share of each position through a level: the net target becomes the other strategies' share
    at today's mark (no other share: the position closes, reduce only); S1 stays out of it until Monday."""
    spec = exit_spec_for(scope, env)
    state = _read_json(sd / lx.STATE_FILE)
    if spec is None or not state:
        return []
    marks = client.marks()
    hits = lx.due(state, marks)
    fired: dict[str, str] = {}
    if spec.exchange_side(env):
        placed = state.get("orders") or {}
        hits = {s: k for s, k in hits.items() if s not in placed}  # the venue holds the others' orders
        held = _net_held(client)
        for sym, lv in (state.get("levels") or {}).items():
            if sym in (state.get("done") or {}) or sym not in placed:
                continue
            q = float(held.get(sym, 0.0))
            if q == 0 or (q > 0) != (lv["side"] > 0):  # an exit order fired (or the position was closed)
                client.cancel_exit_orders(sym)  # its sibling
                mark = marks.get(sym, 0.0)
                beyond_stop = lv.get("stop") is not None and (mark >= lv["stop"] if lv["side"] < 0 else mark <= lv["stop"])
                beyond_take = lv.get("take") is not None and (mark <= lv["take"] if lv["side"] < 0 else mark >= lv["take"])
                fired[sym] = "stop" if beyond_stop else "take" if beyond_take else "closed"
    if not hits and not fired:
        return []
    sleeves_state = load_sleeve_state(sd)
    stopped = new_risk_stopped(sd, now, scope)  # then only the reduction of a re-netted exit is sent
    closed = []
    for sym, kind in sorted(fired.items()):
        state = lx.mark_done(state, sym, kind, marks.get(sym, 0.0), at=now)
        closed.append(f"{sym}（交易所{'止损' if kind == 'stop' else '止盈' if kind == 'take' else '平仓'}，"
                      f"标记价 {marks.get(sym, 0.0):g}）")
    for sym, kind in sorted(hits.items()):
        rest = 0.0
        for sid, entry in sleeves_state.items():
            n, m0 = (entry.get("targets") or {}).get(sym), (entry.get("marks") or {}).get(sym)
            if sid != "S1" and n and m0:
                rest += float(n) * marks[sym] / float(m0)
        plan = xl.plan_rebalance(client, {sym: rest}, scope=scope, own_symbols={sym})
        if stopped and plan.orders:
            plan = xl.reductions_only(plan, why="NO_NEW_RISK")
        if plan.orders:
            xl.execute_plan(client, plan, scope=xl.load_scope(now=now, environment=env, allow_expired=True),
                            state_dir=sd, plan_id=f"x{now:%Y%m%d%H%M}{len(closed)}")
        state = lx.mark_done(state, sym, kind, marks[sym], at=now)
        closed.append(f"{sym}（{'止损' if kind == 'stop' else '止盈'}，标记价 {marks[sym]:g}）")
    (sd / lx.STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")
    gone = set(hits) | set(fired)
    if "S1" in sleeves_state:
        s1 = {s: n for s, n in (sleeves_state["S1"].get("targets") or {}).items() if s not in gone}
        _save_sleeve_state(sd, sl.record_execution(sleeves_state, {"S1": s1}, marks=marks, at=now.isoformat()))
    send_summary(data, env, f"S1 周内退出：{'、'.join(sorted(gone))}",
                 "按空头止损 / 止盈规则（2 倍周波动）平掉 S1 的那一份：" + "；".join(closed)
                 + "。到下周一调仓前 S1 不再持有它们，其他策略的仓位不变。")
    return sorted(gone)


def run_sleeve_stops(data: Path, sd: Path, env: str, now: datetime, client,
                     scope: xl.ExperimentalScope) -> list[str]:
    """Several strategies: a strategy whose provisional virtual loss reaches its own stop is zeroed at once
    (CHG-2026-11-047): each of its contracts goes to the other strategies' share at today's mark (none: closed,
    reduce only), it is booked and marked stopped, alerted once. The weekly rebalance keeps it zeroed."""
    specs = multi_sleeves(scope, env)
    if not specs:
        return []
    state = load_sleeve_state(sd)
    marks = client.marks()
    newly = sl.stopped(state, specs, marks)
    if not newly:
        return []
    halted = set(newly) | sl.already_stopped(state)
    symbols = sorted({s for sid in newly for s in ((state.get(sid) or {}).get("targets") or {}) if s in marks})
    targets = {sym: sum(float(e["targets"][sym]) * marks[sym] / float(e["marks"][sym])
                        for sid, e in state.items()
                        if sid not in halted and sym in (e.get("targets") or {}) and (e.get("marks") or {}).get(sym))
               for sym in symbols}
    plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=set(targets))
    if plan.orders and new_risk_stopped(sd, now, scope):  # the other strategies' new share waits; the cut does not
        plan = xl.reductions_only(plan, why="NO_NEW_RISK")
    if plan.orders:
        xl.execute_plan(client, plan, scope=xl.load_scope(now=now, environment=env, allow_expired=True),
                        state_dir=sd, plan_id=f"k{now:%Y%m%d%H%M}")
    _save_sleeve_state(sd, sl.record_execution(state, {sid: {} for sid in newly}, marks=marks, at=now.isoformat(),
                                               stopped=newly))
    if "S1" in newly:
        _cancel_after_close(client, scope, env, set((state.get("S1") or {}).get("targets") or {}))
    for sid, pnl in newly.items():
        spec = next(s for s in specs if s.id == sid)
        send_alert(data, env, "sleeve_stopped", f"策略 {sid} 达到停止线，已平掉它的份额",
                   f"策略 {sid}（{spec.rule}，第 {spec.tier} 级）虚拟累计盈亏 {pnl:.2f} USDT，达到停止线 -{spec.stop_usdt:g} USDT；"
                   f"监控已把它在 {'、'.join(symbols)} 上的份额平掉，其他策略照常。恢复需要你确认（{sd.name}/{SLEEVES_FILE}）。")
    return sorted(newly)


def demo_promoted(data: Path, sid: str) -> tuple[bool, str]:
    """Whether ``sid`` passed its demo tier 0: at least two rebalances executed and no failed demo run since its
    first (the ladder report's tier-0 rule, read from the demo state)."""
    sd = state_dir(data, "demo")
    entry = load_sleeve_state(sd).get(sid) or {}
    history = entry.get("history") or []
    executions = len(history) + (1 if entry.get("last_at") else 0)
    start = history[0]["at"] if history else entry.get("last_at")
    failed = sum(1 for r in _jsonl(sd / "unattended_runs.jsonl")
                 if r.get("result") == "FAILED" and start and str(r.get("at")) >= str(start))
    if executions < ld.TIER0_REBALANCES:
        return False, f"模拟盘只执行了 {executions} 次调仓（需要 {ld.TIER0_REBALANCES} 次）"
    if failed:
        return False, f"模拟盘自 {start} 起有 {failed} 次运行失败"
    return True, f"模拟盘执行 {executions} 次、无失败"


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
              halted: set[str] = frozenset(),
              symbol_leverages: dict[str, int] | None = None,
              leverage_details: dict[str, dict[str, Any]] | None = None,
              council_selection_id: str | None = None) -> dict[str, Any]:
    plan_id = now.strftime("%Y%m%d%H%M")
    body = {"plan_id": plan_id, "env": env, "created_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=scope.plan_ttl_minutes)).isoformat(),
            "hedge": plan.hedge, "opens": list(plan.opens), "targets_usdt": plan.targets_usdt,
            "orders": [o.__dict__ for o in plan.orders], "notes": list(plan.notes)}
    if unattended:
        body["unattended"] = True
    if sleeve_targets is not None:
        body["sleeve_targets"], body["sleeves_halted"] = sleeve_targets, sorted(halted)
    if scope.universe_source != "crypto_index_20":
        body["universe_source"] = scope.universe_source
    if council_selection_id:
        body["council_selection_id"] = council_selection_id
    if symbol_leverages:
        body["symbol_leverages"] = dict(symbol_leverages)
    if leverage_details:
        body["leverage_details"] = dict(leverage_details)
    (sd / "plans").mkdir(parents=True, exist_ok=True)
    (sd / "plans" / f"{plan_id}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
    return body


def observe_kill_switch(data: Path, sd: Path, env: str, now: datetime, scope: xl.ExperimentalScope, *,
                        record: bool = True) -> xl.KillSwitchReading | None:
    """The backend Kill Switch the scope names, read only (``None``: it names none; HG-EXP-KILL-1110). ``record``:
    remember the reading (``kill_switch.json``) and alert when it changes: a stop or an unreadable store once (P0),
    the return to normal once (P2), never every run. A dry run records and alerts nothing."""
    if scope.kill_switch is None:
        return None
    reading = xl.read_kill_switch(scope.kill_switch, now=now)
    if not record:
        return reading
    path = sd / KILL_SWITCH_FILE
    last = (_read_json(path) or {}).get("state")
    if reading.state == last:
        return reading
    occurrence = f"kill_switch-{reading.state}-{now.isoformat()}"
    if reading.state == xl.KILL_SWITCH_STOPPED:
        send_alert(data, env, "kill_switch_blocked", "后端 Kill Switch 已停止，实验交易器不再开新仓",
                   f"读到的状态：{reading.detail}（{reading.store}）。从现在起调仓整次不动，事件策略不入场，任何加仓都被拒绝；"
                   "累计止损、到期平仓、事件风险平仓、交易所条件单和 flatten 照常。恢复只经 Kill Switch 本身"
                   "（:3000 页头的恢复交易）。", occurrence=occurrence)
    elif reading.state == xl.KILL_SWITCH_UNREADABLE:
        send_alert(data, env, "kill_switch_unknown", "读不到后端 Kill Switch，实验交易器停开新仓",
                   f"{reading.detail}（{reading.store}）。按批准的规则，读不到就当作停止：不开新仓，平仓照常。"
                   "存储恢复可读、状态正常后自动恢复。", occurrence=occurrence)
    elif last is not None:  # normal again after a stop or an unreadable store
        before = "停止" if last == xl.KILL_SWITCH_STOPPED else "读不到"
        send_alert(data, env, "kill_switch_cleared", "后端 Kill Switch 恢复正常，实验交易器恢复开新仓",
                   f"{reading.store} 已恢复正常（此前：{before}）。之后的调仓和事件策略运行照常开新仓。",
                   occurrence=occurrence)
    sd.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reading.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return reading


def kill_switch_blockers(data: Path, sd: Path, env: str, now: datetime, scope: xl.ExperimentalScope, *,
                         record: bool = True) -> list[str]:
    """``["KILL_SWITCH: ..."]`` when the backend Kill Switch stops new risk (or cannot be read), else ``[]``."""
    reading = observe_kill_switch(data, sd, env, now, scope, record=record)
    if reading is None or not reading.blocks_new_risk:
        return []
    return [f"KILL_SWITCH: backend Kill Switch {reading.state} - {reading.detail}"]


def new_risk_stopped(sd: Path, now: datetime, scope: xl.ExperimentalScope) -> bool:
    """``STOP`` or a Kill Switch that stops new risk: the monitor's exits then execute their reductions only
    (proposal section 4.2 (1)). Read without recording: the run's status already recorded it."""
    if (sd / "STOP").exists():
        return True
    return bool(scope.kill_switch and xl.read_kill_switch(scope.kill_switch, now=now).blocks_new_risk)


def _new_risk_blockers(data: Path, sd: Path, now: datetime, scope: xl.ExperimentalScope) -> list[str]:
    """The preconditions unattended-rebalance checks before new risk, for the attended path: a live stop-loss
    monitor, fresh book data (HG-UNATTENDED-1105 section 4; owner 2026-11-05 "需要补上") and the backend Kill
    Switch (CHG-2026-11-064)."""
    out = []
    silence = _monitor_silence(sd, now, scope)
    if silence:
        out.append(f"MONITOR_NOT_RUNNING: {silence}")
    stale = stale_book_data(data, now, scope=scope)
    if stale:
        out.append(f"BOOK_DATA_STALE: {stale}")
    return out + kill_switch_blockers(data, sd, sd.name, now, scope)


def cmd_plan(args, data: Path, now: datetime) -> int:
    scope = effective_scope(args.env, now)
    sd = state_dir(data, args.env)
    blockers = _new_risk_blockers(data, sd, now, scope)
    if blockers:
        print(f"REFUSED: {'; '.join(blockers)}; no plan saved", file=sys.stderr)
        return 2
    client = make_client(args.env, confirm_live=args.confirm_live)
    filters = client.filters()
    quality_notes: list[str] = []
    shared_inputs = _book_inputs(data, now, scope=scope, client=client, quality_notes=quality_notes) if (
        scope.universe_source == "target_council_30" or scope.dynamic_leverage
    ) else None
    books = strategy_books(data, now, scope, args.env, {s: f.min_notional for s, f in filters.items()}, sd,
                           client=client, inputs=shared_inputs)
    books, halted = apply_sleeve_stops(data, sd, args.env, scope, client, books)
    targets = net_targets(books)
    if not targets:
        stale = stale_book_data(data, now, scope=scope)
        if stale:
            print(f"REFUSED: DATA_UNAVAILABLE - {stale}; no plan saved", file=sys.stderr)
            return 2
        if not getattr(args, "allow_empty_book", False):  # legacy S1/S2 guard: explicit opt-in needed to flatten all
            print("REFUSED: BOOK_EMPTY - no book targets (pass --allow-empty-book if no qualified opportunities); no plan saved", file=sys.stderr)
            return 2
    plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=strategy_ownership(sd, scope)["S1"][0])
    if quality_notes:
        plan = replace(plan, notes=tuple(quality_notes) + tuple(plan.notes))
    symbol_leverages, leverage_details = compute_dynamic_leverages(
        client, plan, scope=scope, closes=shared_inputs[2] if shared_inputs else {}, now=now)
    violations = _envelope_violations(client, plan, scope, leverage=symbol_leverages or None)  # free margin, per-run caps, prices
    if violations:
        print(f"REFUSED: {'; '.join(violations)}; no plan saved", file=sys.stderr)
        return 2
    sel_id = target_council_symbols(data)[1] if scope.universe_source == "target_council_30" else None
    body = save_plan(sd, plan, env=args.env, now=now, scope=scope,
                     sleeve_targets=books if multi_sleeves(scope, args.env) else None, halted=halted,
                     symbol_leverages=symbol_leverages or None, leverage_details=leverage_details or None,
                     council_selection_id=sel_id)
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
    plan_leverages = {str(k): int(v) for k, v in (body.get("symbol_leverages") or {}).items()} or None
    # prices and free margin move between the plan and the approval: checked again before any order
    silence = _monitor_silence(sd, now, scope)
    violations = ([f"MONITOR_NOT_RUNNING: {silence}"] if silence else []) + _envelope_violations(
        client, plan, scope, leverage=plan_leverages)
    if client.hedge_mode() != bool(plan.hedge):  # orders carry the plan's position sides
        violations.append(f"POSITION_MODE_CHANGED: planned in {'hedge' if plan.hedge else 'one-way'} mode; "
                          "plan again")
    if any(o.purpose == "increase" for o in plan.orders):  # refused here, before any exit order is cancelled
        if (sd / "STOP").exists():
            violations.append(f"STOP: {(sd / 'STOP').read_text(encoding='utf-8')[:160]}")
        violations += kill_switch_blockers(data, sd, args.env, now, scope)
    if violations:
        print(f"REFUSED: {'; '.join(violations)}; nothing executed", file=sys.stderr)
        return 2
    if not owner_confirms(args.plan_id, env=args.env):
        print("REFUSED: mainnet plans need the owner's interactive confirmation", file=sys.stderr)
        return 2
    try:
        old = None
        if exchange_exits_active(scope, args.env):  # no closePosition order may survive into the new book
            old = _read_json(sd / lx.STATE_FILE) or {}
            cancel_exchange_exits(client, set(strategy_ownership(sd, scope)["S1"][0])
                                  | {o.symbol for o in plan.orders} | set(old.get("levels") or {}))
        try:
            twap_slices = max(1, int(getattr(args, "twap_slices", 1) or 1))
            twap_interval = max(0.0, float(getattr(args, "twap_interval", 0.0) or 0.0))
            step_sizes = {sym: f.step for sym, f in client.filters().items()} if twap_slices > 1 else None
            acks = xl.execute_plan(
                client,
                plan,
                scope=scope,
                state_dir=sd,
                plan_id=args.plan_id,
                leverage=plan_leverages,
                max_leverage=scope.max_symbol_leverage if plan_leverages else None,
                twap_slices=twap_slices,
                twap_interval_sec=twap_interval,
                step_sizes=step_sizes,
            )
        except Exception:
            if old is not None:
                restore_exits(data, sd, args.env, scope, client, old, now)
            raise
        books = body.get("sleeve_targets") or {"S1": body.get("targets_usdt") or {}}
        record_sleeves(sd, client, books, now, set(body.get("sleeves_halted") or ()))
        set_leg_exits(data, sd, args.env, scope, client, books, now, args.plan_id)
    except xl.ExperimentalLiveError as exc:
        send_alert(data, args.env, "order_failed", "调仓下单失败，计划已停止", str(exc))
        raise
    finally:
        own, start_ms = ledger_ownership(sd)
        save_state(sd, {"own_symbols": sorted(own), "start_ms": start_ms, "last_plan_id": args.plan_id})
    print(json.dumps({"executed": len(acks), "plan_id": args.plan_id}, ensure_ascii=False))
    return 0


def cmd_status(args, data: Path, now: datetime, *, client=None) -> dict[str, Any]:
    scope = effective_scope(args.env, now, allow_expired=True)
    client = client or make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    state = load_state(sd)
    own, _ = ledger_ownership(sd)
    owners = strategy_ownership(sd, scope)
    s1_own, s1_start = owners["S1"]  # the weekly book's PnL against its stop; S4 is accounted on its own
    pnl = xl.experiment_pnl(client, start_ms=s1_start, own_symbols=s1_own) if s1_start else 0.0
    positions = [p.__dict__ for p in client.positions() if p.symbol in own]
    status = {"at": now.isoformat(), "env": args.env, "exception_id": scope.exception_id,
              "scope_expires_at": scope.expires_at.isoformat(), "pnl_usdt": pnl,
              "stop_at_usdt": -scope.cumulative_stop_usdt, "positions": positions, "scope_expired": scope.is_expired(now),
              "routes": dict(getattr(client, "route_stats", {}) or {}),
              "stopped": (sd / "STOP").exists(), "last_plan_id": state.get("last_plan_id"),
              "last_unattended_run": last_unattended_run(sd)}
    reading = observe_kill_switch(data, sd, args.env, now, scope)  # CHG-2026-11-064; alerts when it changed
    status["kill_switch"] = reading.to_dict() if reading else None
    found = event_strategy(scope, args.env)
    if found:
        sleeve, _spec = found
        s4_own, s4_start = owners["S4"]
        events = load_event_state(sd).get("events") or {}
        status["strategies"] = {sleeve.id: {
            "pnl_usdt": xl.experiment_pnl(client, start_ms=s4_start, own_symbols=s4_own) if s4_start else 0.0,
            "stop_at_usdt": -sleeve.stop_usdt, "stopped": (sd / es.STOP_FILE).exists(), "symbols": sorted(s4_own),
            "open_events": sorted(s for s, e in events.items() if e.get("status") == es.OPEN)}}
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def flatten(client, sd: Path, own: set[str], reason: str) -> int:
    plan = xl.flatten_plan(client, own_symbols=own)
    (sd / "STOP").write_text(reason, encoding="utf-8")
    scope_any = xl.load_scope(now=utcnow(), environment=sd.name, allow_expired=True)  # closing never waits
    acks = xl.execute_plan(client, plan, scope=scope_any, state_dir=sd, plan_id="flatten")
    _cancel_after_close(client, scope_any, sd.name, {o.symbol for o in plan.orders})
    return len(acks)


CLOSE_LOCK_WAIT_SECONDS = 60.0  # an owner close waits this long for a running rebalance or event run


def _refresh_status(args, data: Path, now: datetime, client) -> None:
    """Rewrite ``status.json`` after an owner close (the OMS page reads the demo positions from it); signed reads
    only. A failure leaves it to the next monitor run."""
    try:
        cmd_status(args, data, now, client=client)
    except Exception:  # noqa: BLE001
        pass


def _close_result(symbol: str, *, excluded: bool, orders: int = 0, acknowledged: int = 0,
                  error: str | None = None, plan_id: str | None = None) -> dict[str, Any]:
    return {"symbol": symbol, "excluded": excluded, "orders": orders, "acknowledged": acknowledged,
            "plan_id": plan_id, "error": error}


def cmd_close(args, data: Path, now: datetime) -> int:
    """One contract the trader owns, closed reduce only and kept out of later rebalances (CHG-2026-11-062).

    Exit codes: 0 closed (or nothing left to close), 2 refused before anything was written, 3 an order failed
    (the contract stays excluded: the monitor retries), 4 the trade lock stayed busy (excluded; the monitor closes)."""
    symbol = str(args.symbol or "").strip().upper()
    operator = str(args.operator or "").strip()

    def out(code: int, **result: Any) -> int:
        print(json.dumps(_close_result(symbol, **result), ensure_ascii=False))
        return code

    if not symbol or not symbol.endswith("USDT"):
        return out(2, excluded=False, error="SYMBOL_REQUIRED: --symbol <CONTRACT>USDT")
    if not operator:
        return out(2, excluded=False, error="OPERATOR_REQUIRED: --operator <name>")
    if args.env == "mainnet" and not args.confirm_live:
        return out(2, excluded=False, error="CONFIRM_LIVE_REQUIRED: mainnet needs --confirm-live")
    sd = state_dir(data, args.env)
    if symbol not in ledger_ownership(sd)[0]:
        return out(2, excluded=False, error=f"NOT_OWNED: the trader never opened {symbol} in {args.env}")
    reason = str(args.reason or "").strip() or "OMS 手动平仓"
    er.record_exclusions(sd, {symbol: {"kind": "MANUAL_CLOSE", "title": f"{reason}（{operator}）",
                                       "operator": operator, "reason": reason}}, now=now)
    lock = trade_lock(sd, wait_seconds=args.lock_wait_seconds)
    if lock is None:
        return out(4, excluded=True, error="TRADE_LOCK_BUSY: another trading run holds the lock; "
                                           "the contract is excluded and the next monitor run closes it")
    plan_id = f"close-{now:%Y%m%d%H%M%S}"
    try:
        client = make_client(args.env, confirm_live=args.confirm_live)
        scope = xl.load_scope(now=now, environment=args.env, allow_expired=True)  # closing never waits
        plan = xl.flatten_plan(client, own_symbols={symbol})
        acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=plan_id)
        _cancel_after_close(client, scope, args.env, {symbol})
        _refresh_status(args, data, now, client)
    except Exception as exc:  # noqa: BLE001 - reported to the caller; the exclusion stays, the monitor retries
        return out(3, excluded=True, plan_id=plan_id, error=f"{type(exc).__name__}: {exc}")
    finally:
        lock.release()
    return out(0, excluded=True, orders=len(plan.orders), acknowledged=len(acks), plan_id=plan_id)


def _cancel_after_close(client, scope: xl.ExperimentalScope, env: str, symbols) -> None:
    """Closed positions keep no exchange-side exit orders (a failure is printed: the next rebalance clears them)."""
    if not symbols or not exchange_exits_active(scope, env):
        return
    try:
        cancel_exchange_exits(client, symbols)
    except Exception as exc:  # noqa: BLE001 - the positions are closed already
        print(f"EXIT ORDERS NOT CANCELLED ({sorted(symbols)}): {type(exc).__name__}: {exc}", file=sys.stderr)


def send_alert(data: Path, env: str, state: str, title: str, body: str, occurrence: str | None = None) -> None:
    """Immediate e-mail (``daily_report.experimental_alert_event``); a send failure is printed, never raised.

    ``occurrence`` names the incident for the dedup (default: the UTC hour and the title).
    """
    from sigforge.notifications.adapters.email import EmailChannelAdapter
    from sigforge.notifications.daily_report import experimental_alert_event
    from sigforge.notifications.dispatcher import NotificationDispatcher

    try:
        adapter = EmailChannelAdapter.for_data_dir(data)
        dispatcher = NotificationDispatcher.for_data_dir(data, channels={adapter.name: adapter})
        event = experimental_alert_event(env, state, title=title, body=body,
                                         evidence_ref=f"experimental_live/{env}/ledger.jsonl", observed_at=utcnow(),
                                         occurrence=occurrence)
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
    scope = xl.load_scope(now=now, environment=env, allow_expired=True)
    plan = xl.flatten_plan(client, own_symbols=to_close)
    acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=f"event-{now:%Y%m%d%H%M}")
    _cancel_after_close(client, scope, env, set(to_close))
    lines = "\n".join(f"· {s}（{excluded[s].get('kind')}）：{excluded[s].get('title')}" for s in to_close)
    send_alert(data, env, "event_exit", "事件风险：已平仓 " + "、".join(to_close),
               f"以下持仓在排除名单上（币安公告的事件风险，或所有者在 OMS 页手动平仓）：\n{lines}\n"
               f"已只减仓平掉 {len(acks)} 笔；这些合约已列入排除名单"
               f"（{sd.name}/{er.EXCLUSIONS_FILE}），交易簿不会再开。其他仓位未动。")
    return to_close


def record_routes(sd: Path, env: str, now: datetime, client, result: str) -> None:
    """How the routes to the venue fared in this run (``routes.jsonl``; CHG-2026-11-049); never raises."""
    try:
        sd.mkdir(parents=True, exist_ok=True)
        with (sd / "routes.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": now.isoformat(), "env": env, "result": result,
                                **dict(getattr(client, "route_stats", {}) or {})}) + "\n")
    except Exception as exc:  # noqa: BLE001 - a diagnostic must not fail the monitor
        print(f"ROUTES NOT RECORDED: {type(exc).__name__}: {exc}", file=sys.stderr)


def _monitor(args, data: Path, now: datetime) -> int:
    client = None
    result = "failed"
    try:
        code = _monitor_run(args, data, now, holder := {})
        client = holder.get("client")
        result = {0: "ok", 3: "stopped"}.get(code, "failed")
        return code
    finally:
        record_routes(state_dir(data, args.env), args.env, now, client or holder.get("client"), result)
        monitor_health(data, state_dir(data, args.env), args.env, now, failed=result == "failed",
                       error=holder.get("error"))


def monitor_health(data: Path, sd: Path, env: str, now: datetime, *, failed: bool, error: str | None) -> None:
    """Alert on an outage, not on a blip, and say when it ends (CHG-2026-11-055); never raises.

    ``MONITOR_ALERT_AFTER`` failed runs in a row (5 minutes apart) are an outage: one alert, then a reminder every
    ``MONITOR_REALERT_EVERY`` further failures while it lasts; the first run that works after an alerted outage
    sends ``monitor_recovered``. A run that never got as far as an error (``failed`` without ``error``) still counts.
    """
    try:
        path = sd / MONITOR_HEALTH_FILE
        health = _read_json(path) or {}
        n = int(health.get("consecutive_failures") or 0)
        if failed:
            n += 1
            since = health.get("since") or now.isoformat()
            alerted = bool(health.get("alerted"))
            health = {"consecutive_failures": n, "since": since, "alerted": alerted, "last_failed_at": now.isoformat(),
                      "last_error": error or health.get("last_error")}
            extra = n - MONITOR_ALERT_AFTER
            if extra >= 0 and extra % MONITOR_REALERT_EVERY == 0:
                minutes = round((now - datetime.fromisoformat(since)).total_seconds() / 60)
                send_alert(data, env, MONITOR_FAILED_STATE, f"监控连续 {n} 次失败",
                           f"自 {since[:16]} UTC 起（约 {minutes} 分钟）连续 {n} 次没能完成检查，这段时间仓位没人看管。"
                           f"S1 空头的交易所条件单照常有效；多头和累计停止线要等监控恢复。\n最近一次错误：{health['last_error']}",
                           occurrence=f"outage-{since}-{n}")
                health["alerted"] = True
        else:
            if health.get("alerted"):
                send_alert(data, env, MONITOR_RECOVERED_STATE, "监控已恢复",
                           f"自 {str(health.get('since'))[:16]} UTC 起连续 {n} 次失败之后，{now.isoformat()[:16]} UTC 的检查"
                           "已正常完成。", occurrence=f"recovered-{health.get('since')}")
            health = {"consecutive_failures": 0, "since": None, "alerted": False, "last_ok_at": now.isoformat(),
                      "last_error": health.get("last_error")}
        sd.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(health, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - a diagnostic must not fail the monitor
        print(f"MONITOR HEALTH NOT RECORDED: {type(exc).__name__}: {exc}", file=sys.stderr)


def _monitor_run(args, data: Path, now: datetime, holder: dict) -> int:
    try:
        client = make_client(args.env, confirm_live=args.confirm_live)
        holder["client"] = client
        status = cmd_status(args, data, now, client=client)
        sd = state_dir(data, args.env)
        scope = effective_scope(args.env, now, allow_expired=True)
        if scope.is_expired(now):
            return expiry_close(data, sd, args.env, now, client, scope, status)
        expiry_reminder(data, sd, args.env, now, scope)
        held = [p["symbol"] for p in status["positions"] if p.get("amount")]
        if event_guard(data, sd, args.env, now, client, held):
            status = cmd_status(args, data, now, client=client)
        if run_leg_exits(data, sd, args.env, now, client, scope):
            status = cmd_status(args, data, now, client=client)
        if run_sleeve_stops(data, sd, args.env, now, client, scope):
            status = cmd_status(args, data, now, client=client)
        owners = strategy_ownership(sd, scope)
        event_stop(data, sd, args.env, now, client, scope, status, owners["S4"][0])
        s1_own = owners["S1"][0]
        if xl.stop_reached(status["pnl_usdt"], scope) and any(p["symbol"] in s1_own for p in status["positions"]):
            reason = f"cumulative loss {status['pnl_usdt']:.2f} USDT reached the stop at {now.isoformat()}"
            closed = flatten(client, sd, s1_own, reason)
            send_alert(data, args.env, "stopped", "止损触发，已全部平仓",
                       f"累计盈亏 {status['pnl_usdt']:.2f} USDT，达到止损线 -{scope.cumulative_stop_usdt:g} USDT；"
                       f"已只减仓平掉 {closed} 个仓位，并写入停止标记。恢复需要你确认。")
            print(json.dumps({"stopped": True, "closed": closed, "pnl_usdt": status["pnl_usdt"]}))
            return 3
    except Exception as exc:  # noqa: BLE001 - an unwatched account is itself an alert (``monitor_health``)
        holder["error"] = f"{type(exc).__name__}: {exc}"
        print(f"MONITOR FAILED: {holder['error']}", file=sys.stderr)
        return 2
    print(json.dumps({k: status[k] for k in ("pnl_usdt", "stopped")} | {"positions": len(status["positions"])}))
    return 0


def expiry_close(data: Path, sd: Path, env: str, now: datetime, client, scope: xl.ExperimentalScope,
                 status: dict[str, Any]) -> int:
    """The signed scope expired: close every position the trader owns (reduce only), write ``STOP``, alert once."""
    own = ledger_ownership(sd)[0]
    held = [p["symbol"] for p in status["positions"] if p["symbol"] in own and p.get("amount")]
    if not held:
        print(json.dumps({"scope_expired": True, "positions": 0}))
        return 0
    reason = (f"scope {scope.exception_id} expired at {scope.expires_at.isoformat()}; every position closed at "
              f"{now.isoformat()}")
    closed = flatten(client, sd, own, reason)
    send_alert(data, env, "scope_expired", "实验交易授权到期，已全部平仓",
               f"授权 {scope.exception_id} 已于 {scope.expires_at:%Y-%m-%d %H:%M} UTC 到期。已只减仓平掉 {closed} 笔"
               f"（{'、'.join(sorted(held))}），并写入停止标记；之后不会再开仓。续期需要你签字，并删除停止标记。")
    print(json.dumps({"scope_expired": True, "closed": closed}))
    return 3


def expiry_reminder(data: Path, sd: Path, env: str, now: datetime, scope: xl.ExperimentalScope) -> None:
    """14, 7 and 1 days before the expiry: one reminder each (the most urgent when several are due at once)."""
    left = (scope.expires_at - now.astimezone(timezone.utc)).total_seconds() / 86400
    sent = _read_json(sd / EXPIRY_REMINDERS_FILE) or {}
    done = set(sent.get(scope.exception_id) or [])
    due = [d for d in EXPIRY_REMINDER_DAYS if left <= d and d not in done]
    if not due:
        return
    send_alert(data, env, "scope_expiring", f"实验交易授权还有 {max(left, 0):.1f} 天到期",
               f"授权 {scope.exception_id} 将于 {scope.expires_at:%Y-%m-%d %H:%M} UTC 到期。到期后监控会只减仓平掉全部仓位"
               "并停止开仓。如需继续交易，请在到期前签署续期。")
    sent[scope.exception_id] = sorted(done | set(due))
    sd.mkdir(parents=True, exist_ok=True)
    (sd / EXPIRY_REMINDERS_FILE).write_text(json.dumps(sent, indent=2), encoding="utf-8")


def event_stop(data: Path, sd: Path, env: str, now: datetime, client, scope: xl.ExperimentalScope,
               status: dict[str, Any], s4_own: set[str]) -> bool:
    """S4 at its own stop: close its contracts (reduce only), write ``STOP_S4``, alert once. S1 goes on."""
    found = event_strategy(scope, env)
    s4 = (status.get("strategies") or {}).get(found[0].id) if found else None
    held = [p["symbol"] for p in status["positions"] if p["symbol"] in s4_own and p.get("amount")]
    if not found or not s4 or not held or s4["pnl_usdt"] > -found[0].stop_usdt:
        return False
    reason = f"S4 cumulative loss {s4['pnl_usdt']:.2f} USDT reached its stop at {now.isoformat()}"
    (sd / es.STOP_FILE).write_text(reason, encoding="utf-8")
    plan = xl.flatten_plan(client, own_symbols=held)
    acks = xl.execute_plan(client, plan, scope=xl.load_scope(now=now, environment=env, allow_expired=True),
                           state_dir=sd, plan_id=f"{es.PLAN_PREFIX}stop{now:%Y%m%d%H%M}")
    send_alert(data, env, "s4_stopped", "S4 达到停止线，已平掉 S4 全部仓位",
               f"S4（新合约上线后的回落）累计盈亏 {s4['pnl_usdt']:.2f} USDT，达到停止线 -{found[0].stop_usdt:g} USDT；"
               f"已只减仓平掉 {len(acks)} 笔（{'、'.join(held)}），写入 {es.STOP_FILE}。S1 照常。恢复需要你确认。")
    return True


def _announcement_rows(data: Path) -> list[tuple[str, int]]:
    db = data / ANNOUNCEMENTS_RELPATH
    if not db.exists():
        return []
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        return conn.execute("SELECT title, release_ms FROM announcements WHERE catalog_id = ?",
                            (LISTING_CATALOG,)).fetchall()


def _announcements_stale(data: Path, now: datetime) -> str | None:
    status = _read_json(data / ANNOUNCEMENTS_RELPATH.parent / "status.json") or {}
    try:
        age = now - datetime.fromisoformat(str(status.get("finished_utc")))
    except ValueError:
        return "no announcement sync status"
    return None if age <= ANNOUNCEMENTS_MAX_AGE else f"last sync {age} ago (limit {ANNOUNCEMENTS_MAX_AGE})"


def _net_held(client) -> dict[str, float]:
    held: dict[str, float] = {}
    for p in client.positions():
        held[p.symbol] = held.get(p.symbol, 0.0) + p.amount
    return held


def _without_entries(plan: es.EventPlan, dropped: set[str], why: str) -> es.EventPlan:
    kept = [s for s in plan.entries if s not in dropped]
    gone = len(plan.entries) - len(kept)
    if not gone:
        return plan
    return replace(plan, entries=kept, hedge_target_usdt=plan.hedge_target_usdt - gone * plan.notional_usdt,
                   notes=[*plan.notes, *(f"{s}: entry held back ({why})" for s in sorted(dropped & set(plan.entries)))])


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _s4_failures_in_a_row(sd: Path) -> int:
    count = 0
    for row in reversed(_jsonl(sd / S4_RUNS_FILE)):
        if row.get("result") != "FAILED":
            break
        count += 1
    return count


def _record_s4_run(sd: Path, run: dict[str, Any]) -> None:
    sd.mkdir(parents=True, exist_ok=True)
    with (sd / S4_RUNS_FILE).open("a", encoding="utf-8") as f:
        f.write(json.dumps(run, ensure_ascii=False) + "\n")


def cmd_event_sleeve(args, data: Path, now: datetime) -> int:
    """The daily run of the event strategy (CHG-2026-11-038); only S4's own contracts are traded."""
    sd = state_dir(data, args.env)
    run: dict[str, Any] = {"at": now.isoformat(), "env": args.env, "plan_id": None, "executed": 0,
                           "dry_run": bool(args.dry_run)}
    lock = None
    scope = None
    try:
        scope = xl.load_scope(now=now, environment=args.env, allow_expired=True)
        if scope.is_expired(now):  # the monitor closes every position; nothing new opens
            if not args.dry_run:
                _record_s4_run(sd, {**run, "result": "EXPIRED"})
            print(f"REFUSED: the scope expired at {scope.expires_at.isoformat()}", file=sys.stderr)
            return 2
        found = event_strategy(scope, args.env)
        if not found:
            print(f"REFUSED: the scope declares no event strategy on {args.env}", file=sys.stderr)
            return 2
        sleeve, spec = found
        if args.env == "mainnet" and not scope.mainnet_unattended:
            print("REFUSED: the scope does not allow unattended runs on mainnet", file=sys.stderr)
            return 2
        if not args.dry_run:
            lock = trade_lock(sd)
            if lock is None:
                raise xl.ExperimentalLiveError("TRADE_LOCK_BUSY", "another trading run held the lock for 10 minutes")
        client = make_client(args.env, confirm_live=args.confirm_live)
        contracts = client.contracts()
        tradable = {c["symbol"]: str(c.get("status")) for c in contracts}
        events = es.detect_events(_announcement_rows(data), es.perpetual_onboard_days(contracts), now=now)
        held = _net_held(client)
        owners = strategy_ownership(sd, scope)
        s1_own, s4_own, s4_start = owners["S1"][0], owners["S4"][0], owners["S4"][1]
        s4_pnl = xl.experiment_pnl(client, start_ms=s4_start, own_symbols=s4_own) if s4_start else 0.0
        blockers = []
        if not spec.can_enter:
            blockers.append("S4_NOT_ACTIVATED: the owner's funding confirmation and the start day are not in the scope")
        for marker in ("STOP", es.STOP_FILE):
            if (sd / marker).exists():
                blockers.append(f"{marker}: {(sd / marker).read_text(encoding='utf-8')[:160]}")
        if s4_pnl <= -spec.warning_loss_usdt:
            blockers.append(f"WARNING_LINE: S4 {s4_pnl:.2f} USDT at or below -{spec.warning_loss_usdt:g}")
        silence = _monitor_silence(sd, now, scope)
        if silence:
            blockers.append(f"MONITOR_NOT_RUNNING: {silence}")
        stale = _announcements_stale(data, now)
        if stale:
            blockers.append(f"ANNOUNCEMENTS_STALE: {stale}")
        blockers += kill_switch_blockers(data, sd, args.env, now, scope, record=not args.dry_run)
        wallet = client.wallet_balance_usdt()
        if wallet < spec.min_wallet_usdt:
            blockers.append(f"S4_NOT_FUNDED: wallet {wallet:.2f} USDT below {spec.min_wallet_usdt:g}")
        recent = (now.date() - timedelta(days=spec.entry_late_days + 2)).isoformat()
        hits = er.guard(data / ANNOUNCEMENTS_RELPATH, sorted({e["symbol"] for e in events if e["entry_day"] >= recent}),
                        now=now)
        if hits and not args.dry_run:
            er.record_exclusions(sd, hits, now=now)
        s1_book = set((load_sleeve_state(sd).get("S1") or {}).get("targets") or {})
        blocked = (set(scope.excluded_symbols) | set(er.load_exclusions(sd)) | set(hits) | s1_book | s1_own
                   | {spec.hedge_symbol})
        state, plan = es.advance(load_event_state(sd), events, now=now, spec=spec, held=held, tradable=tradable,
                                 blocked=blocked, new_risk=not blockers)
        s4_scope = replace(scope, gross_cap_usdt=sleeve.gross_cap_usdt or 2 * sleeve.equity_usdt,
                           cumulative_stop_usdt=sleeve.stop_usdt)
        if plan.entries and scope.max_price_deviation is not None:  # an entry far from the close it should take
            marks = client.marks()
            far = set()
            for sym in [*plan.entries, plan.hedge_symbol]:
                close = client.prev_daily_close(sym)
                if sym not in marks or close <= 0 or abs(marks[sym] / close - 1) > scope.max_price_deviation:
                    far.add(sym)
            if plan.hedge_symbol in far:
                far |= set(plan.entries)
            plan = _without_entries(plan, far, f"price beyond {scope.max_price_deviation:.0%} of the close")
        rplan = xl.plan_rebalance(client, plan.targets(), scope=s4_scope, own_symbols=set(plan.targets()))
        need = xl.required_margin_usdt(rplan, s4_scope, leverage=plan.leverage()) * scope.margin_buffer
        if plan.entries and need > 0:
            free = client.available_balance_usdt()
            if free < need:
                blockers.append(f"BALANCE_INSUFFICIENT: {free:.2f} USDT free < {need:.2f} USDT needed")
                plan = _without_entries(plan, set(plan.entries), "too little free margin")
                rplan = xl.plan_rebalance(client, plan.targets(), scope=s4_scope, own_symbols=set(plan.targets()))
        if blockers and any(o.purpose == "increase" for o in rplan.orders):
            rplan = xl.reductions_only(rplan)
        violations = xl.run_limit_violations(rplan, scope)
        if violations:
            raise xl.ExperimentalLiveError(violations[0].split(":")[0], "; ".join(violations))
        summary = {"entries": plan.entries, "exits": plan.exits, "hedge_target_usdt": plan.hedge_target_usdt,
                   "blockers": blockers, "notes": [*plan.notes, *rplan.notes], "s4_pnl_usdt": s4_pnl,
                   "pending": sorted(s for s, e in state["events"].items() if e["status"] == es.PENDING)}
        if args.dry_run:
            print(json.dumps({"dry_run": True, **summary, "orders": [o.__dict__ for o in rplan.orders]},
                             indent=2, ensure_ascii=False))
            return 0
        run["plan_id"] = f"{es.PLAN_PREFIX}{now:%Y%m%d%H%M}"
        acks = []
        if rplan.orders:
            acks = xl.execute_plan(client, rplan, scope=s4_scope, state_dir=sd, plan_id=run["plan_id"],
                                   leverage=plan.leverage())
        state = es.record_fills(state, plan, held=_net_held(client) if rplan.orders else held, marks=client.marks(),
                                at=now)
        save_event_state(sd, state)
    except Exception as exc:  # noqa: BLE001 - every failure is alerted, never retried
        error = f"{type(exc).__name__}: {exc}"
        if args.dry_run:  # a look at the plan: no record, no alert, never towards the circuit breaker
            print(f"EVENT SLEEVE DRY RUN FAILED: {error}", file=sys.stderr)
            return 2
        _record_s4_run(sd, {**run, "result": "FAILED", "error": error})
        send_alert(data, args.env, "s4_failed", "S4 每日运行失败，未重试", f"{error}。下次运行在明天。")
        limit = scope.consecutive_failure_limit if scope else None
        if limit and _s4_failures_in_a_row(sd) >= limit:
            (sd / es.STOP_FILE).write_text(f"{limit} S4 failures in a row, last at {now.isoformat()}", encoding="utf-8")
            send_alert(data, args.env, "s4_disabled", "S4 已熔断",
                       f"连续 {limit} 次失败，已写入 {es.STOP_FILE}：不再开新仓，到期平仓照常。查明原因后删除该文件即可恢复。")
        print(f"EVENT SLEEVE FAILED: {error}", file=sys.stderr)
        return 2
    finally:
        if lock is not None:
            lock.release()
    _record_s4_run(sd, {**run, "result": "OK", "executed": len(acks), "orders": len(rplan.orders), **summary})
    if acks and args.env == "mainnet":
        lines = "".join(f"\n· {n}" for n in summary["notes"])
        send_summary(data, args.env, f"S4 事件策略：成交 {len(acks)} 笔",
                     f"入场 {'、'.join(plan.entries) or '无'}；平仓 {'、'.join(plan.exits) or '无'}；"
                     f"ALLUSDT 对冲目标 {plan.hedge_target_usdt:g} USDT。{lines}")
    print(json.dumps({"plan_id": run["plan_id"], "executed": len(acks), **summary}, ensure_ascii=False))
    return 0


def newest_book_day(data: Path) -> date | None:
    """Newest day in the crypto index daily bars (``None`` when the store is missing or empty)."""
    db = data / DAILY_BARS_RELPATH
    if not db.exists():
        return None
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        newest = conn.execute("SELECT MAX(day) FROM daily_bars").fetchone()[0]
    return date.fromisoformat(newest) if newest else None


def lagging_members(data: Path, now: datetime, needed: date) -> list[str]:
    """This month's crypto 20 members whose newest daily bar is before ``needed``. The index refresh writes the bars
    one symbol at a time, so a store whose newest day is fresh can still lack most members while it runs; a book
    formed then is empty or ranked on a subset of the month (2026-11-09)."""
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view

    members = month_view(load_index_contract(data / CONTRACT_RELPATH), now).members
    db = data / DAILY_BARS_RELPATH
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        newest = dict(conn.execute("SELECT symbol, MAX(day) FROM daily_bars GROUP BY symbol"))
    return [m for m in members if not newest.get(m) or date.fromisoformat(newest[m]) < needed]


def stale_book_data(data: Path, now: datetime, *, scope: xl.ExperimentalScope | None = None) -> str | None:
    """Why the book's daily bars are not ready for a rebalance on ``now`` (``None``: ready)."""
    if scope is not None and scope.universe_source == "target_council_30":
        syms, _sel = target_council_symbols(data)
        if len(syms) < 5:
            return f"target council universe has only {len(syms)} symbols (need >= 5); run Target Council first"
        return None
    needed = now.date() - timedelta(days=1)
    newest = newest_book_day(data)
    if newest is None or newest < needed:
        return f"newest daily bar {newest}, needed {needed}"
    lagging = lagging_members(data, now, needed)
    if lagging:
        return (f"{len(lagging)} of this month's members have no {needed} bar ({', '.join(lagging)}); the index "
                "refresh may still be writing them, or a member stopped trading")
    return None


def wait_for_book_data(data: Path, minutes: float, *, now=None, sleep=None, monotonic=None,
                       scope: xl.ExperimentalScope | None = None) -> bool:
    """Wait up to ``minutes`` for the book's daily bars (a machine waking from sleep starts every missed task at once,
    the rebalance with the index refresh). Places nothing and holds no lock; the run checks the bars again after it.
    True when they are ready; an unreadable store or contract (being rewritten) counts as not ready."""
    now, sleep, monotonic = now or utcnow, sleep or time.sleep, monotonic or time.monotonic
    deadline = monotonic() + minutes * 60
    while True:
        try:
            if stale_book_data(data, now(), scope=scope) is None:
                return True
        except Exception:  # noqa: BLE001 - not ready yet; the run's own check reports what is wrong
            pass
        left = deadline - monotonic()
        if left <= 0:
            return False
        sleep(min(DATA_WAIT_POLL_SECONDS, left))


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


def _envelope_violations(client, plan: xl.RebalancePlan, scope: xl.ExperimentalScope, *,
                         leverage: dict[str, int] | None = None) -> list[str]:
    """Per-run caps, free margin and price sanity (HG-UNATTENDED-1105 section 4)."""
    out = xl.run_limit_violations(plan, scope)
    need = xl.required_margin_usdt(plan, scope, leverage=leverage) * scope.margin_buffer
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
    lock = None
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
        # the backend Kill Switch: before the trade lock and before any exit order is cancelled; the whole run stands
        # still, alerted once when the Kill Switch changed, never counted by the circuit breaker (CHG-2026-11-064)
        blocked = kill_switch_blockers(data, sd, args.env, now, scope)
        if blocked:
            record_unattended_run(sd, {**run, "result": "KILL_SWITCH", "detail": blocked[0]})
            print(json.dumps({"kill_switch": True, "executed": 0, "detail": blocked[0]}, ensure_ascii=False))
            return 3
        lock = trade_lock(sd)
        if lock is None:
            raise xl.ExperimentalLiveError("TRADE_LOCK_BUSY", "another trading run held the lock for 10 minutes")
        _, start_ms = ledger_ownership(sd)
        own, s1_start = strategy_ownership(sd, scope)["S1"]  # S4's contracts are never part of this plan
        if args.env == "mainnet" and scope.unattended_requires_prior_attended_rebalance and start_ms is None:
            raise xl.ExperimentalLiveError("FIRST_MAINNET_REBALANCE_NEEDS_OWNER",
                                           "the first mainnet plan is approved by the owner at a terminal")
        silence = _monitor_silence(sd, now, scope)
        if silence:
            raise xl.ExperimentalLiveError("MONITOR_NOT_RUNNING", silence)
        stale = stale_book_data(data, now, scope=scope)
        if stale:
            raise xl.ExperimentalLiveError("BOOK_DATA_STALE", stale)
        client = make_client(args.env, confirm_live=args.confirm_live)
        filters = client.filters()
        quality_notes: list[str] = []
        shared_inputs = _book_inputs(data, now, scope=scope, client=client, quality_notes=quality_notes) if (
            scope.universe_source == "target_council_30" or scope.dynamic_leverage
        ) else None
        books = strategy_books(data, now, scope, args.env, {s: f.min_notional for s, f in filters.items()}, sd,
                               client=client, inputs=shared_inputs)
        books, halted = apply_sleeve_stops(data, sd, args.env, scope, client, books)
        targets = net_targets(books)
        if not targets:
            if not getattr(args, "allow_empty_book", False):
                raise xl.ExperimentalLiveError("BOOK_EMPTY", "no book targets; an empty book would close every position")
            run["empty_book_reason"] = "NO_QUALIFIED_OPPORTUNITIES"
        plan = xl.plan_rebalance(client, targets, scope=scope, own_symbols=own)
        if quality_notes:
            plan = replace(plan, notes=tuple(quality_notes) + tuple(plan.notes))
        if scope.warning_loss_usdt is not None and s1_start is not None:
            pnl = xl.experiment_pnl(client, start_ms=s1_start, own_symbols=own)
            if pnl <= -scope.warning_loss_usdt and any(o.purpose == "increase" for o in plan.orders):
                plan = xl.reductions_only(plan)
                send_alert(data, args.env, "warning_line", "亏损预警线：本次只减仓",
                           f"累计盈亏 {pnl:.2f} USDT，达到预警线 -{scope.warning_loss_usdt:g} USDT，本次调仓只执行减仓。"
                           f"累计亏损 {scope.cumulative_stop_usdt:g} USDT 时会全部平仓。")
        symbol_leverages, leverage_details = compute_dynamic_leverages(
            client, plan, scope=scope, closes=shared_inputs[2] if shared_inputs else {}, now=now)
        violations = _envelope_violations(client, plan, scope, leverage=symbol_leverages or None)
        if violations:
            raise xl.ExperimentalLiveError(violations[0].split(":")[0], "; ".join(violations))
        multi = bool(multi_sleeves(scope, args.env))
        sel_id = target_council_symbols(data)[1] if scope.universe_source == "target_council_30" else None
        run["plan_id"] = save_plan(sd, plan, env=args.env, now=now, scope=scope, unattended=True,
                                   sleeve_targets=books if multi else None, halted=halted,
                                   symbol_leverages=symbol_leverages or None,
                                   leverage_details=leverage_details or None,
                                   council_selection_id=sel_id)["plan_id"]
        old = None
        if exchange_exits_active(scope, args.env):  # no closePosition order may survive into the new book
            old = _read_json(sd / lx.STATE_FILE) or {}
            cancel_exchange_exits(client, set(own) | {o.symbol for o in plan.orders} | set(old.get("levels") or {}))
        try:
            try:
                acks = xl.execute_plan(client, plan, scope=scope, state_dir=sd, plan_id=run["plan_id"],
                                       leverage=symbol_leverages or None,
                                       max_leverage=scope.max_symbol_leverage if symbol_leverages else None)
            except Exception:
                if old is not None:
                    restore_exits(data, sd, args.env, scope, client, old, now)
                raise
            record_sleeves(sd, client, books, now, halted)  # the single book is attributed as S1 too
            set_leg_exits(data, sd, args.env, scope, client, books, now, run["plan_id"], inputs=shared_inputs)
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
    finally:
        if lock is not None:
            lock.release()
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


def cmd_drift_check(args, data: Path, now: datetime) -> int:
    """Evaluate portfolio drift vs active sleeve targets without placing orders."""
    scope = effective_scope(args.env, now, allow_expired=True)
    sd = state_dir(data, args.env)
    status = _read_json(sd / "status.json") or {}
    sleeves_state = _read_json(sd / SLEEVES_FILE) or {}
    target_books = {
        str(sid): dict((entry or {}).get("targets") or {})
        for sid, entry in (sleeves_state.items() if isinstance(sleeves_state, dict) else ())
        if isinstance(entry, dict) and not entry.get("stopped")
    }
    targets = sl.combine(target_books)
    mark_ref = {
        str(s): float(px)
        for entry in (sleeves_state.values() if isinstance(sleeves_state, dict) else ())
        if isinstance(entry, dict)
        for s, px in (entry.get("marks") or {}).items()
        if float(px or 0) > 0
    }
    current: dict[str, float] = {}
    for p in status.get("positions") or []:
        sym = str(p.get("symbol") or "")
        amt = float(p.get("amount") or 0)
        px = float(p.get("mark_price") or 0) or mark_ref.get(sym, 0.0)
        if sym and amt != 0 and px > 0:
            current[sym] = current.get(sym, 0.0) + amt * px
    threshold = max(0.01, float(getattr(args, "threshold_pct", 15.0)) / 100.0)
    report = sl.evaluate_rebalance_drift(current, targets, gross_cap_usdt=scope.gross_cap_usdt, threshold_pct=threshold)
    print(json.dumps({"env": args.env, **report}, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "approve", "status", "monitor", "flatten",
                                            "unattended-rebalance", "event-sleeve", "set-exits", "close",
                                            "drift-check"])
    parser.add_argument("plan_id", nargs="?")
    parser.add_argument("--env", required=True, choices=["demo", "mainnet"])
    parser.add_argument("--confirm-live", action="store_true")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--dry-run", action="store_true", help="event-sleeve: print the plan, change nothing")
    parser.add_argument("--symbol", help="close: the contract to close (e.g. SOLUSDT)")
    parser.add_argument("--operator", help="close / flatten: who asked (recorded with the exclusion or in STOP)")
    parser.add_argument("--reason", help="close / flatten: why (recorded with the exclusion or in STOP)")
    parser.add_argument("--lock-wait-seconds", type=float, default=CLOSE_LOCK_WAIT_SECONDS,
                        help="close: how long to wait for a running rebalance or event run")
    parser.add_argument("--wait-for-data-minutes", type=float, default=0.0,
                        help="unattended-rebalance: wait up to this long for the daily bars of every member "
                             "(placing nothing) before the run starts; the scheduled task passes it")
    parser.add_argument("--twap-slices", type=int, default=1,
                        help="approve: optionally split orders into N deterministic TWAP child slices (default 1)")
    parser.add_argument("--twap-interval", type=float, default=0.0,
                        help="approve: sleep seconds between TWAP child slices when --twap-slices > 1")
    parser.add_argument("--threshold-pct", type=float, default=15.0,
                        help="drift-check: gross notional drift % threshold (default 15.0)")
    parser.add_argument("--allow-empty-book", action="store_true",
                        help="plan/unattended-rebalance: allow 0-position target book when data is healthy but no opportunities qualify")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data, now = Path(args.data_dir), utcnow()
    if args.command == "drift-check":
        return cmd_drift_check(args, data, now)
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
        wait_scope = None
        try:
            wait_scope = effective_scope(args.env, now)
        except Exception:  # noqa: BLE001
            pass
        if args.wait_for_data_minutes > 0 and not wait_for_book_data(data, args.wait_for_data_minutes, scope=wait_scope):
            print(f"daily bars still not ready after {args.wait_for_data_minutes:g} minutes", file=sys.stderr)
        return cmd_unattended_rebalance(args, data, utcnow())  # the run starts when the wait ends
    if args.command == "event-sleeve":
        return cmd_event_sleeve(args, data, now)
    if args.command == "set-exits":
        return cmd_set_exits(args, data, now)
    if args.command == "close":
        return cmd_close(args, data, now)
    client = make_client(args.env, confirm_live=args.confirm_live)
    sd = state_dir(data, args.env)
    who = " ".join(x for x in (str(args.operator or "").strip(), str(args.reason or "").strip()) if x)
    closed = flatten(client, sd, ledger_ownership(sd)[0], f"manual flatten: {who}" if who else "manual flatten")
    _refresh_status(args, data, now, client)
    print(json.dumps({"closed": closed}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
