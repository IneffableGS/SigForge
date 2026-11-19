"""Exits inside the week for one leg of a weekly book (周内退出; owner 2026-11-06 "可以开始做①", CHG-2026-11-042).

The forward test on demo of ``config/research/incubation/2026-11-06-s1-short-leg-exits.json`` (exploratory, post
hoc): each Monday rebalance sets, for every S1 position of the leg, a stop and a take-profit at ``stop_sigma`` /
``take_sigma`` of its own weekly volatility (28-day daily volatility x sqrt 7) around the execution mark; the
trader's monitor closes S1's share of a position whose mark goes through a level, and that position stays out of S1
until the next Monday. Pure functions; the trader persists the state in ``<state dir>/s1_exits.json``.
"""
from __future__ import annotations

import copy
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

STATE_FILE = "s1_exits.json"


@dataclass(frozen=True)
class LegExitSpec:
    environments: tuple[str, ...]
    legs: str  # long / short / both
    stop_sigma: float | None
    take_sigma: float | None
    # where the exits are exchange-side conditional orders (CHG-2026-11-045); elsewhere the monitor closes at the mark
    exchange: tuple[str, ...] = ()

    def applies(self, env: str) -> bool:
        return env in self.environments

    def exchange_side(self, env: str) -> bool:
        return env in self.exchange

    def holds(self, notional: float) -> bool:
        if self.legs == "both":
            return notional != 0
        return (notional < 0) if self.legs == "short" else (notional > 0)


def parse_exit_spec(raw: Mapping[str, Any]) -> LegExitSpec:
    spec = LegExitSpec(environments=tuple(raw.get("environments") or ()), legs=str(raw.get("legs", "short")),
                       stop_sigma=None if raw.get("stop_sigma") is None else float(raw["stop_sigma"]),
                       take_sigma=None if raw.get("take_sigma") is None else float(raw["take_sigma"]),
                       exchange=tuple(raw.get("exchange_environments") or ()))
    if spec.legs not in ("long", "short", "both"):
        raise ValueError(f"legs {spec.legs!r}: long, short, or both")
    if spec.stop_sigma is None and spec.take_sigma is None:
        raise ValueError("an exit needs stop_sigma or take_sigma")
    return spec


def set_levels(book: Mapping[str, float], marks: Mapping[str, float], sigma_w: Mapping[str, float],
               spec: LegExitSpec, *, at: datetime, plan_id: str) -> dict[str, Any]:
    """The week's levels for the positions of the leg (a position without a mark or a volatility gets none)."""
    levels: dict[str, dict[str, float]] = {}
    skipped: list[str] = []
    for sym, notional in sorted(book.items()):
        if not spec.holds(float(notional)):
            continue
        mark, sig = marks.get(sym), sigma_w.get(sym)
        if not mark or not sig or sig <= 0:
            skipped.append(sym)
            continue
        side = 1 if notional > 0 else -1
        levels[sym] = {"side": side, "entry": float(mark), "sigma_w": float(sig), "notional": float(notional),
                       "qty": float(notional) / float(mark),
                       "stop": float(mark) * (1 - side * spec.stop_sigma * sig) if spec.stop_sigma else None,
                       "take": float(mark) * (1 + side * spec.take_sigma * sig) if spec.take_sigma else None}
    return {"set_at": at.isoformat(), "plan_id": plan_id, "spec": spec.__dict__ | {"environments": list(spec.environments)},
            "levels": levels, "skipped": skipped, "done": {}}


def due(state: Mapping[str, Any], marks: Mapping[str, float]) -> dict[str, str]:
    """symbol -> "stop" / "take" for the open levels the mark has gone through."""
    out = {}
    done = (state or {}).get("done") or {}
    for sym, lv in ((state or {}).get("levels") or {}).items():
        mark = marks.get(sym)
        if sym in done or mark is None:
            continue
        side, stop, take = lv["side"], lv.get("stop"), lv.get("take")
        if stop is not None and ((side < 0 and mark >= stop) or (side > 0 and mark <= stop)):
            out[sym] = "stop"
        elif take is not None and ((side < 0 and mark <= take) or (side > 0 and mark >= take)):
            out[sym] = "take"
    return out


def mark_done(state: Mapping[str, Any], sym: str, kind: str, mark: float, *, at: datetime) -> dict[str, Any]:
    st = copy.deepcopy(dict(state))
    st.setdefault("done", {})[sym] = {"kind": kind, "mark": float(mark), "at": at.isoformat()}
    return st


def weekly_sigma(closes: Mapping[str, float], day: date, *, max_lag_days: int = 3) -> float | None:
    """28-day daily volatility x sqrt 7 at ``day``, or at up to ``max_lag_days`` earlier when the newest daily bars
    lag (the crypto index task runs once a day; levels placed between rebalances need it)."""
    from sigforge.application.low_vol_book import vol_28d_at

    for lag in range(max_lag_days + 1):
        vol = vol_28d_at(closes, day - timedelta(days=lag))
        if vol:
            return vol * math.sqrt(7)
    return None


def _on_tick(price: float, tick: Decimal) -> str:
    if not tick:
        return format(Decimal(str(round(price, 8))).normalize(), "f")
    return format(((Decimal(str(price)) / tick).to_integral_value(rounding=ROUND_HALF_UP) * tick).normalize(), "f")


def exit_orders(state: Mapping[str, Any], ticks: Mapping[str, Decimal], *, prefix: str,
                tag: str) -> list[dict[str, str]]:
    """The exchange-side orders of the open levels: a short closes with BUY, a long with SELL; trigger prices on
    the venue's tick grid; client ids ``<prefix>-<tag>-<n><s|t>`` (at most 36 characters)."""
    out = []
    done = (state or {}).get("done") or {}
    for n, (sym, lv) in enumerate(sorted(((state or {}).get("levels") or {}).items())):
        if sym in done:
            continue
        side = "BUY" if lv["side"] < 0 else "SELL"
        for kind in ("stop", "take"):
            if lv.get(kind) is not None:
                out.append({"symbol": sym, "kind": kind, "side": side,
                            "trigger_price": _on_tick(float(lv[kind]), ticks.get(sym, Decimal(0))),
                            "client_algo_id": f"{prefix}-{tag}-{n}{kind[0]}"[:36]})
    return out


def closed_symbols(state: Mapping[str, Any]) -> Iterable[str]:
    return list(((state or {}).get("done") or {}))
