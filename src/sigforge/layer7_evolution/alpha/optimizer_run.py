from __future__ import annotations

import json
import sqlite3
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import ConfigPatch, TradeOutcome

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


async def run_alpha_optimize(app: SigForgeApp, *, apply: bool = False) -> ConfigPatch:
    if app.evaluation_ledger is None:
        return ConfigPatch(dry_run=True, message="evaluation ledger not configured")

    settings = app.settings
    if settings is None:
        return ConfigPatch(dry_run=True, message="settings not configured")

    min_trades = settings.evolution.optimizer_min_trades
    outcomes = _live_outcomes_from_ledger(app.evaluation_ledger.db_path, limit=max(min_trades, 20))
    if len(outcomes) < min_trades:
        return ConfigPatch(
            dry_run=True,
            message=f"live_alpha 样本 {len(outcomes)} 不足最低 {min_trades}",
        )

    evaluator = TradeEvaluator()
    evaluations = []
    for trace_id, outcome in outcomes:
        evaluations.append(await evaluator.evaluate(trace_id, outcome))

    optimizer = RegimeWeightOptimizer(
        min_trades=min_trades,
        use_probabilities=bool(settings.evolution.optimizer_use_probabilities),
    )
    regime = outcomes[-1].regime or "ranging"
    dry_run = True
    if apply:
        dry_run = settings.evolution.optimizer_dry_run or (not settings.evolution.optimizer_auto_apply)
    if apply and settings.evolution.optimizer_dry_run:
        return ConfigPatch(
            dry_run=True,
            message="config evolution.optimizer_dry_run=true — 使用 --apply 时需先在 yaml 设为 false",
        )

    return await optimizer.propose_update(
        evaluations[-min_trades:],
        regime=regime,
        dry_run=dry_run,
    )


def _live_outcomes_from_ledger(db_path, *, limit: int) -> list[tuple[str, TradeOutcome]]:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT trace_id, symbol, regime, payload
            FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results: list[tuple[str, TradeOutcome]] = []
    for trace_id, symbol, regime, payload_json in rows:
        payload = json.loads(payload_json)
        raw_pnl = payload.get("pnl_pct")
        # T1-PnL: no realized evidence (None/PARTIAL) is never coerced to 0.0.
        if not isinstance(raw_pnl, (int, float)):
            continue
        pnl_pct = float(raw_pnl)
        success = bool(payload.get("success", pnl_pct >= 0))
        meta = payload.get("metadata") or {}
        regime_probability = payload.get("regime_probability")
        if not isinstance(regime_probability, dict):
            regime_probability = None
        results.append(
            (
                trace_id,
                TradeOutcome(
                    trace_id=trace_id,
                    symbol=symbol,
                    success=success,
                    side=str(payload.get("side") or "long"),
                    pnl_pct=pnl_pct,
                    agent_votes=meta.get("agent_votes") or payload.get("agent_votes") or {},
                    regime=regime or "",
                    regime_probability=regime_probability,
                    message="from live_alpha ledger",
                ),
            )
        )
    return results
