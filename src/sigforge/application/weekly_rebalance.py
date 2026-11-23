"""Application adapter bridging Research Target Council -> Dynamic Weekly Rebalance Spine.

Implements Step 2 (dynamic coin screening via active 6-seat Target Council without fixed
universes or whitelists, never touching Evidence-Frozen layer4_decision) and exposes clean
end-to-end orchestration entry points for planning, HITL/Policy execution, reconciliation,
and continuous lifecycle risk monitoring.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from decimal import Decimal
import math
from pathlib import Path
from typing import Any, Literal

from sigforge.application.target_discovery import store as td_store
from sigforge.layer5_execution.risk.leverage_engine import VenueLeverageBracket
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.application.weekly_rebalance_spine import (
    AccountMarketSnapshot,
    LifecycleAccountSnapshot,
    LifecycleMonitorDecision,
    RebalanceReconciliationReport,
    SpineExecutionReport,
    WeeklyCandidateInput,
    WeeklyRebalancePlan,
    build_dynamic_weekly_portfolio,
    evaluate_post_trade_lifecycle_risk,
    reconcile_weekly_rebalance,
)


def _normalize_perp_symbol(sym: str) -> str:
    s = str(sym or "").strip().upper()
    if "/" not in s and s.endswith("USDT"):
        return f"{s[:-4]}/USDT"
    return s


def _compute_return_correlations(
    closes_by_symbol: Mapping[str, Mapping[str, float]],
    symbols: Iterable[str],
    *,
    window_days: int = 28,
) -> dict[str, dict[str, float]]:
    """Compute pairwise Pearson return correlations over the trailing daily close window."""
    rets: dict[str, list[float]] = {}
    for raw_sym in symbols:
        norm = _normalize_perp_symbol(raw_sym)
        series = closes_by_symbol.get(raw_sym) or closes_by_symbol.get(norm) or closes_by_symbol.get(norm.replace("/", ""))
        if not series:
            continue
        ordered = [float(v) for _, v in sorted(series.items())][- (window_days + 1) :]
        if len(ordered) < 8:
            continue
        r = [
            math.log(ordered[i] / ordered[i - 1])
            for i in range(1, len(ordered))
            if ordered[i] > 0 and ordered[i - 1] > 0
        ]
        if len(r) >= 7:
            rets[norm] = r

    matrix: dict[str, dict[str, float]] = {}
    keys = sorted(rets)
    for sa in keys:
        matrix[sa] = {}
        ra = rets[sa]
        for sb in keys:
            if sa == sb:
                matrix[sa][sb] = 1.0
                continue
            rb = rets[sb]
            n = min(len(ra), len(rb))
            if n < 7:
                matrix[sa][sb] = 0.0
                continue
            xa, xb = ra[-n:], rb[-n:]
            ma, mb = sum(xa) / n, sum(xb) / n
            num = sum((a - ma) * (b - mb) for a, b in zip(xa, xb))
            da = math.sqrt(sum((a - ma) ** 2 for a in xa))
            db = math.sqrt(sum((b - mb) ** 2 for b in xb))
            matrix[sa][sb] = max(-1.0, min(1.0, num / (da * db))) if da > 0 and db > 0 else 0.0
    return matrix


def council_run_to_weekly_candidates(
    council_run: Mapping[str, Any],
    *,
    market_prices: Mapping[str, Decimal] | None = None,
    min_notionals: Mapping[str, float] | None = None,
) -> list[WeeklyCandidateInput]:
    """Translate active 6-seat Research Target Council output into non-authorizing candidates.

    Respects the invariant ``authorizes_orders = False``: Council supplies candidate thesis,
    direction, expected return basis, risk evaluation, and evidence citations only.
    """
    finalists = list(council_run.get("finalists") or [])
    prices = dict(market_prices or {})
    mins = dict(min_notionals or {})
    out: list[WeeklyCandidateInput] = []

    for row in finalists:
        sym = _normalize_perp_symbol(str(row.get("symbol") or ""))
        if not sym:
            continue
        seats = {s.get("seat_id"): s for s in (row.get("seats") or []) if isinstance(s, Mapping)}
        struct_seat = seats.get("structure") or {}
        cat_seat = seats.get("catalyst") or {}
        deriv_seat = seats.get("derivatives") or {}
        feas_seat = seats.get("feasibility") or {}
        risk_seat = seats.get("risk_critique") or {}

        struct_sig = struct_seat.get("signals") or {}
        deriv_sig = deriv_seat.get("signals") or {}
        mom_24h = float(row.get("price_change_pct_24h") or 0.0)
        taker = float(deriv_sig.get("taker_ratio") or 1.0)
        funding_bps = float(deriv_sig.get("funding_bps") or 0.0)
        atr_pct_1h = float(struct_sig.get("atr_pct_1h") or row.get("atr_pct_1h") or 1.2)
        adx_1h = float(struct_sig.get("adx_14_1h") or 20.0)

        # Infer direction dynamically from derivatives taker flow & multi-day/recent structure
        explicit_dir = str(row.get("direction") or "").upper()
        if explicit_dir in ("LONG", "SHORT"):
            side: Literal["LONG", "SHORT"] = explicit_dir  # type: ignore[assignment]
        elif taker < 0.92 and funding_bps > 15.0:
            side = "SHORT"
        elif mom_24h < -3.0 and adx_1h >= 22.0 and taker <= 1.0:
            side = "SHORT"
        else:
            side = "LONG"

        weekly_vol = max(0.04, min(0.60, (atr_pct_1h / 100.0) * math.sqrt(24.0 * 7.0) * 0.45))
        # Calibrate stop & take-profit proportionally to asset microstructure volatility
        stop_loss_pct = max(0.012, min(0.10, weekly_vol * 0.32))
        comp_score = float(row.get("composite_score") or 0.0)
        # Expected gross return scales cautiously with risk-adjusted conviction and horizon volatility
        conviction_mult = max(0.25, (comp_score - 45.0) / 50.0)
        expected_return_pct = float(row.get("expected_return_pct") or (weekly_vol * 0.55 * conviction_mult))
        take_profit_pct = max(stop_loss_pct * 2.0, min(0.30, max(expected_return_pct * 1.5, weekly_vol * 0.85)))

        spread_bps = float(row.get("spread_bps") or (feas_seat.get("signals") or {}).get("spread_bps") or 4.0)
        top10_depth = float(row.get("top10_depth_usdt") or 80_000.0)
        qvol = float(row.get("quote_volume_24h") or 20_000_000.0)
        liq_score = max(0.05, min(1.0, float(feas_seat.get("score") or 70.0) / 100.0))

        price_val = prices.get(sym) or prices.get(sym.replace("/", "")) or row.get("last_price")
        cited: list[str] = []
        for s in seats.values():
            cited.extend(str(e) for e in (s.get("cited_evidence_ids") or []))

        support_txt = "；".join(str(x) for x in (row.get("support_summary") or []))
        risk_txt = "；".join(str(x) for x in (row.get("risks") or []))

        out.append(
            WeeklyCandidateInput(
                symbol=sym,
                side=side,
                council_score=comp_score,
                confidence=float(row.get("confidence") or 0.65),
                expected_return_pct=expected_return_pct,
                stop_loss_pct=stop_loss_pct,
                take_profit_pct=take_profit_pct,
                volatility_weekly_pct=weekly_vol,
                quote_volume_24h_usdt=qvol,
                top10_depth_usdt=top10_depth,
                spread_bps=spread_bps,
                funding_rate_bps_8h=funding_bps,
                liquidity_score=liq_score,
                structure_score=float(struct_seat.get("score") or 55.0),
                catalyst_score=float(cat_seat.get("score") or 55.0),
                hotspot_score=float(row.get("hotspot_score") or cat_seat.get("score") or 50.0),
                derivatives_score=float(deriv_seat["score"]) if deriv_seat.get("score") is not None else None,
                risk_veto=bool(row.get("risk_veto") or risk_seat.get("veto")),
                risk_level=str(risk_seat.get("risk_level") or row.get("risk_level") or "LOW"),
                min_notional_usdt=float(mins.get(sym, mins.get(sym.replace("/", ""), 5.0))),
                entry_price=float(price_val) if price_val else None,
                rationale=support_txt or f"六席位 Council 综合评分 {comp_score:.1f}",
                return_basis=(
                    f"周度期望毛收益 {expected_return_pct:.2%}（止损 {stop_loss_pct:.2%} / 目标 {take_profit_pct:.2%}，合议置信度 {float(row.get('confidence') or 0.65):.2f}）"
                ),
                risk_evaluation=risk_txt or str(risk_seat.get("rationale") or f"风控评级 {risk_seat.get('risk_level') or 'LOW'}"),
                cited_evidence_ids=tuple(dict.fromkeys(cited)),
                authorizes_orders=False,  # Council NEVER authorizes execution directly
            )
        )
    return out


def plan_dynamic_weekly_rebalance(
    *,
    snapshot: AccountMarketSnapshot,
    limits: RiskLimits,
    candidates: Sequence[WeeklyCandidateInput] | None = None,
    council_run: Mapping[str, Any] | None = None,
    data_dir: Path | str | None = None,
    selection_id: str | None = None,
    closes_by_symbol: Mapping[str, Mapping[str, float]] | None = None,
    plan_id: str | None = None,
) -> WeeklyRebalancePlan:
    """Orchestrate Steps 1-8 for dynamic Council screening + portfolio + leverage optimization."""
    active_run = council_run
    if candidates is None and active_run is None and data_dir is not None:
        root_data = Path(data_dir)
        st = td_store.read_store(root_data)
        runs = list(st.get("runs") or [])
        if selection_id:
            active_run = td_store.get_run(root_data, selection_id)
        elif runs:
            active_run = runs[-1]

    if candidates is None:
        if active_run is None:
            cand_list: list[WeeklyCandidateInput] = []
        else:
            cand_list = council_run_to_weekly_candidates(
                active_run,
                market_prices=snapshot.market_prices,
            )
    else:
        cand_list = list(candidates)

    if closes_by_symbol and not snapshot.pairwise_correlations:
        syms = [c.symbol for c in cand_list] + [p.symbol for p in snapshot.existing_positions]
        corr = _compute_return_correlations(closes_by_symbol, syms)
        snapshot = AccountMarketSnapshot(
            as_of_utc=snapshot.as_of_utc,
            equity_usdt=snapshot.equity_usdt,
            free_margin_usdt=snapshot.free_margin_usdt,
            data_healthy=snapshot.data_healthy,
            data_issue=snapshot.data_issue,
            daily_pnl_pct=snapshot.daily_pnl_pct,
            weekly_drawdown_pct=snapshot.weekly_drawdown_pct,
            trading_halted=snapshot.trading_halted,
            market_prices=snapshot.market_prices,
            existing_positions=snapshot.existing_positions,
            brackets_by_symbol=snapshot.brackets_by_symbol,
            venue_max_leverage_by_symbol=snapshot.venue_max_leverage_by_symbol,
            pairwise_correlations=corr,
        )

    return build_dynamic_weekly_portfolio(
        snapshot,
        cand_list,
        limits,
        plan_id=plan_id,
    )


def execute_and_reconcile_weekly_rebalance(
    plan: WeeklyRebalancePlan,
    pipeline: Any,
    *,
    auto_confirm: bool = False,
    trace_id: str | None = None,
) -> tuple[SpineExecutionReport, RebalanceReconciliationReport]:
    """Execute Steps 9-10 through ExecutionPipeline._execute_via_policy_spine and reconcile."""
    exec_report = pipeline.execute_weekly_rebalance_plan(
        plan,
        auto_confirm=auto_confirm,
        trace_id=trace_id,
    )
    recon = reconcile_weekly_rebalance(plan, pipeline.exchange, exec_report)
    return exec_report, recon


def monitor_weekly_portfolio_risk(
    snapshot: LifecycleAccountSnapshot,
    limits: RiskLimits,
    pipeline: Any | None = None,
    *,
    trace_id: str | None = None,
) -> tuple[LifecycleMonitorDecision, tuple[Any, ...]]:
    """Run independent post-trade risk check (Step 11) and optionally enact de-risk via L5 spine."""
    if pipeline is not None:
        return pipeline.run_lifecycle_risk_monitor(snapshot, limits=limits, trace_id=trace_id)
    return evaluate_post_trade_lifecycle_risk(snapshot, limits), ()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def default_snapshot_from_client(
    client: Any,
    *,
    as_of_utc: datetime | None = None,
    brackets_by_symbol: Mapping[str, tuple[VenueLeverageBracket, ...]] | None = None,
    daily_pnl_pct: Decimal = Decimal("0"),
    weekly_drawdown_pct: Decimal = Decimal("0"),
) -> AccountMarketSnapshot:
    """Build verified snapshot from an exchange client (fail-closed if critical feeds missing)."""
    now = as_of_utc or _utcnow()
    try:
        equity = Decimal(str(client.fetch_total_balance_usdt()))
        free_margin = Decimal(str(client.fetch_balance_usdt()))
    except Exception as exc:  # noqa: BLE001
        return AccountMarketSnapshot(
            as_of_utc=now,
            equity_usdt=Decimal("0"),
            free_margin_usdt=Decimal("0"),
            data_healthy=False,
            data_issue=f"ACCOUNT_FEED_ERROR: {exc}",
        )
    return AccountMarketSnapshot(
        as_of_utc=now,
        equity_usdt=equity,
        free_margin_usdt=free_margin,
        data_healthy=equity > 0,
        data_issue="" if equity > 0 else "ZERO_EQUITY",
        daily_pnl_pct=daily_pnl_pct,
        weekly_drawdown_pct=weekly_drawdown_pct,
        brackets_by_symbol=dict(brackets_by_symbol or {}),
    )
