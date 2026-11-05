"""Weekly ladder report of the experimental trader (资金阶梯进级报告; CHG-2026-11-033). READ ONLY.

For each strategy the signed scope declares for ``--env`` (or the single S1 book): its tier, the weeks observed
(``<state dir>/sleeves.json`` history), the unattended runs that failed since it started, the measured cost of
the executed plans (fees plus slippage against the planned price, from the account fills) and its returns
against the halved expectation in the scope (``application/ladder``). Writes ``<state dir>/ladder_report.json``;
the daily report shows it. A ``PROMOTABLE`` verdict is a report: the owner transfers the funds and confirms.

Usage:
    python scripts/ops/ladder_report.py --env demo|mainnet [--data-dir data] [--now ISO]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application import experimental_live as xl
from sigforge.application import ladder as ld
from sigforge.application import sleeves as sl

ROOT = Path(__file__).resolve().parents[2]
ASSUMED_ROUND_TRIP_BPS = 17.0  # the research cost assumption the ladder checks against


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _scope_strategies(now: datetime, env: str) -> tuple[list[sl.SleeveSpec], dict[str, dict], str]:
    scope = xl.load_scope(now=now, environment=env)
    raw = json.loads((ROOT / xl.SCOPE_PATH).read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in raw.get("sleeves") or []}
    specs = sl.for_environment(scope.sleeves, env)
    if not specs:
        specs = [sl.SleeveSpec(id="S1", rule=scope.rule, environments=(env,), tier=1, equity_usdt=scope.equity_usdt,
                               stop_usdt=scope.cumulative_stop_usdt, gross_cap_usdt=scope.gross_cap_usdt)]
    return specs, by_id, scope.client_order_prefix


def measured_cost(data: Path, env: str, sd: Path, prefix: str) -> dict[str, float] | None:
    db = data / "account_events" / env / "account_events.db"
    if not db.exists() or not (sd / "plans").is_dir():
        return None
    orders = []
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        for path in sorted((sd / "plans").glob("*.json")):
            body = json.loads(path.read_text(encoding="utf-8"))
            for i, o in enumerate(body.get("orders") or []):
                rows = conn.execute("SELECT qty, price, commission FROM fills WHERE client_order_id = ?",
                                    (f"{prefix}-{str(body['plan_id'])[:16]}-{i}",)).fetchall()
                qty = sum(float(q) for q, _, _ in rows)
                if not rows or qty <= 0 or not float(o.get("quantity") or 0):
                    continue
                notional = sum(float(q) * float(p) for q, p, _ in rows)
                orders.append({"side": o["side"], "planned_price": abs(float(o["notional_usdt"])) / float(o["quantity"]),
                               "fill_price": notional / qty, "notional": notional,
                               "fee": sum(float(c) for _, _, c in rows)})
    return ld.measured_cost(orders)


def build_report(data: Path, env: str, now: datetime) -> dict[str, Any]:
    sd = data / "experimental_live" / env
    specs, raw, prefix = _scope_strategies(now, env)
    state = json.loads((sd / "sleeves.json").read_text(encoding="utf-8")) if (sd / "sleeves.json").exists() else {}
    runs = _jsonl(sd / "unattended_runs.jsonl")
    cost = measured_cost(data, env, sd, prefix)
    strategies = []
    for spec in specs:
        entry = state.get(spec.id) or {}
        history = entry.get("history") or []
        start = history[0]["at"] if history else None
        failed = sum(1 for r in runs if r.get("result") == "FAILED" and (start is None or str(r.get("at")) >= start))
        expectation = (raw.get(spec.id) or {}).get("expectation")
        result = ld.verdict(tier=spec.tier, history=history, equity=spec.equity_usdt, expectation=expectation,
                            runs_failed=failed, cost=cost, assumed_round_trip_bps=ASSUMED_ROUND_TRIP_BPS,
                            stopped=bool(entry.get("stopped")),
                            executions=len(history) + (1 if entry.get("last_at") else 0))
        strategies.append({"id": spec.id, "rule": spec.rule, "equity_usdt": spec.equity_usdt, "started_at": start,
                           "runs_failed": failed, "cost": cost, **result})
    return {"generated_at": now.isoformat(), "env": env, "assumed_round_trip_bps": ASSUMED_ROUND_TRIP_BPS,
            "strategies": strategies}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", required=True, choices=["demo", "mainnet"])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--now", default=None)
    args = parser.parse_args(argv)
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    data = Path(args.data_dir)
    report = build_report(data, args.env, now)
    sd = data / "experimental_live" / args.env
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "ladder_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for s in report["strategies"]:
        print(f"{args.env} {s['id']} tier {s['tier']}: {s['verdict']} weeks={s['weeks']} criteria={s.get('criteria')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
