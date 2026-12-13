from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

from sigforge.application.experimental_live import (
    ExperimentalFuturesClient,
    OrderPlan,
    RebalancePlan,
    execute_plan,
    load_scope,
)
from sigforge.application.weekly_rebalance import (
    council_run_to_weekly_candidates,
    execute_and_reconcile_weekly_rebalance,
    monitor_weekly_portfolio_risk,
    plan_dynamic_weekly_rebalance,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.leverage_engine import ABSOLUTE_MAX_LEVERAGE, VenueLeverageBracket
from sigforge.layer5_execution.risk.limits import RiskLimits, WeeklyRebalanceLimits
from sigforge.application.weekly_rebalance_spine import (
    AccountMarketSnapshot,
    ExistingPositionInput,
    LifecycleAccountSnapshot,
    WeeklyCandidateInput,
    build_dynamic_weekly_portfolio,
)
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context


def _now() -> datetime:
    """Same wall clock the risk engine uses for TradeIntent expiry."""
    return datetime.now(timezone.utc)


def _limits(**weekly_overrides) -> RiskLimits:
    w_defaults = dict(
        enabled=True,
        system_max_leverage=37,
        max_risk_per_trade_pct=0.015,
        max_portfolio_risk_budget_pct=0.06,
        max_portfolio_gross_leverage=3.0,
        min_free_margin_buffer_pct=0.30,
        max_single_margin_pct=0.35,
        max_correlated_cluster_pct=0.50,
        max_pairwise_correlation=0.75,
        max_open_positions=None,
        max_stop_loss_pct=0.10,
        liquidation_buffer_pct=0.20,
        de_risk_margin_utilization_pct=0.70,
        emergency_margin_utilization_pct=0.85,
        max_weekly_drawdown_pct=0.08,
    )
    w_defaults.update(weekly_overrides)
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=600,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
        weekly_rebalance=WeeklyRebalanceLimits(**w_defaults),
    )


def _cand(
    symbol: str,
    *,
    side: str = "LONG",
    council_score: float = 82.0,
    confidence: float = 0.85,
    expected_return_pct: float = 0.08,
    stop_loss_pct: float = 0.015,
    take_profit_pct: float = 0.06,
    volatility_weekly_pct: float = 0.04,
    quote_volume_24h_usdt: float = 500_000_000.0,
    top10_depth_usdt: float = 200_000.0,
    spread_bps: float = 2.0,
    funding_rate_bps_8h: float = 1.0,
    liquidity_score: float = 0.95,
    structure_score: float = 82.0,
    catalyst_score: float = 70.0,
    hotspot_score: float = 65.0,
    risk_veto: bool = False,
    entry_price: float = 100.0,
) -> WeeklyCandidateInput:
    return WeeklyCandidateInput(
        symbol=symbol,
        side=side,  # type: ignore[arg-type]
        council_score=council_score,
        confidence=confidence,
        expected_return_pct=expected_return_pct,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        volatility_weekly_pct=volatility_weekly_pct,
        quote_volume_24h_usdt=quote_volume_24h_usdt,
        top10_depth_usdt=top10_depth_usdt,
        spread_bps=spread_bps,
        funding_rate_bps_8h=funding_rate_bps_8h,
        liquidity_score=liquidity_score,
        structure_score=structure_score,
        catalyst_score=catalyst_score,
        hotspot_score=hotspot_score,
        risk_veto=risk_veto,
        entry_price=entry_price,
        rationale=f"Council thesis for {symbol}",
        return_basis=f"Expected return {expected_return_pct:.1%}",
        risk_evaluation=f"Vol {volatility_weekly_pct:.1%}",
        cited_evidence_ids=(f"ev-{symbol}-1",),
        authorizes_orders=False,
    )


def _snapshot(
    *,
    equity: str = "1000",
    free_margin: str = "1000",
    data_healthy: bool = True,
    prices: dict[str, Decimal] | None = None,
    positions: tuple[ExistingPositionInput, ...] = (),
    brackets: dict[str, tuple[VenueLeverageBracket, ...]] | None = None,
    corr: dict[str, dict[str, float]] | None = None,
    as_of: datetime | None = None,
) -> AccountMarketSnapshot:
    return AccountMarketSnapshot(
        as_of_utc=as_of or _now(),
        equity_usdt=Decimal(equity),
        free_margin_usdt=Decimal(free_margin),
        data_healthy=data_healthy,
        data_issue="" if data_healthy else "MARKET_FEED_TIMEOUT",
        market_prices=prices or {},
        existing_positions=positions,
        brackets_by_symbol=brackets or {},
        pairwise_correlations=corr or {},
    )


def test_1_council_dynamic_selection_anti_hype_and_non_authorizing() -> None:
    council_run = {
        "selection_id": "CD-20261123-001",
        "authorizes_orders": False,
        "finalists": [
            {
                "symbol": "ETHUSDT",
                "last_price": 3000.0,
                "composite_score": 84.0,
                "confidence": 0.86,
                "quote_volume_24h": 400_000_000.0,
                "spread_bps": 2.0,
                "seats": [
                    {"seat_id": "catalyst", "score": 76.0, "cited_evidence_ids": ["ev-cat-1"]},
                    {"seat_id": "structure", "score": 85.0, "signals": {"atr_pct_1h": 0.9, "adx_14_1h": 28.0}, "cited_evidence_ids": ["ev-st-1"]},
                    {"seat_id": "derivatives", "score": 78.0, "signals": {"taker_ratio": 1.25, "funding_bps": 1.2}, "cited_evidence_ids": ["ev-der-1"]},
                    {"seat_id": "feasibility", "score": 90.0, "cited_evidence_ids": ["ev-feas-1"]},
                    {"seat_id": "risk_critique", "score": 80.0, "veto": False, "risk_level": "LOW"},
                ],
                "support_summary": ["趋势延续且买盘主动性增强"],
                "risks": ["留意宏观波动"],
            },
            {
                "symbol": "MEMEHYPEUSDT",
                "last_price": 0.25,
                "composite_score": 68.0,
                "confidence": 0.65,
                "quote_volume_24h": 90_000_000.0,
                "hotspot_score": 92.0,
                "seats": [
                    {"seat_id": "catalyst", "score": 92.0, "cited_evidence_ids": ["ev-hype-1"]},
                    {"seat_id": "structure", "score": 38.0, "signals": {"atr_pct_1h": 3.5, "adx_14_1h": 14.0}},
                    {"seat_id": "derivatives", "score": 60.0, "signals": {"taker_ratio": 1.05, "funding_bps": 18.0}},
                    {"seat_id": "feasibility", "score": 75.0},
                    {"seat_id": "risk_critique", "score": 45.0, "veto": False, "risk_level": "MEDIUM"},
                ],
            },
        ],
    }
    candidates = council_run_to_weekly_candidates(council_run)
    assert len(candidates) == 2
    assert all(not c.authorizes_orders for c in candidates)

    plan = plan_dynamic_weekly_rebalance(
        snapshot=_snapshot(prices={"ETH/USDT": Decimal("3000"), "MEMEHYPE/USDT": Decimal("0.25")}),
        limits=_limits(),
        candidates=candidates,
    )
    assert plan.authorizes_orders is False
    assert [p.symbol for p in plan.target_positions] == ["ETH/USDT"]
    elim_syms = {e.symbol: e.reasons for e in plan.eliminated_candidates}
    assert "HYPE_WITHOUT_STRUCTURE" in elim_syms["MEMEHYPE/USDT"]
    assert plan.target_positions[0].cited_evidence_ids == ("ev-cat-1", "ev-st-1", "ev-der-1", "ev-feas-1")


def test_2_mediocre_opportunities_reduce_exposure_and_preserve_cash() -> None:
    mediocre = [
        _cand("ADA/USDT", council_score=54.0, confidence=0.52, expected_return_pct=0.025, stop_loss_pct=0.04, take_profit_pct=0.06, volatility_weekly_pct=0.18, entry_price=0.5),
        _cand("XRP/USDT", council_score=55.0, confidence=0.50, expected_return_pct=0.024, stop_loss_pct=0.04, take_profit_pct=0.06, volatility_weekly_pct=0.18, entry_price=1.0),
    ]
    plan = build_dynamic_weekly_portfolio(
        _snapshot(equity="1000", free_margin="1000", prices={"ADA/USDT": Decimal("0.5"), "XRP/USDT": Decimal("1.0")}),
        mediocre,
        _limits(),
    )
    assert plan.status == "READY"
    assert plan.cash_retention_pct >= 0.70
    assert plan.pre_trade_risk.total_risk_budget_pct <= 0.03


def test_3_no_qualified_opportunities_allows_empty_book_vs_data_unavailable() -> None:
    held = (
        ExistingPositionInput(
            symbol="SOL/USDT",
            side="LONG",
            quantity=Decimal("2"),
            notional_usdt=Decimal("200"),
            entry_price=Decimal("100"),
            mark_price=Decimal("100"),
            leverage=5,
            isolated_margin_usdt=Decimal("40"),
        ),
    )
    vetoed = [_cand("SOL/USDT", risk_veto=True), _cand("ETH/USDT", expected_return_pct=0.001)]
    empty_plan = build_dynamic_weekly_portfolio(
        _snapshot(equity="1000", free_margin="960", positions=held, prices={"SOL/USDT": Decimal("100"), "ETH/USDT": Decimal("3000")}),
        vetoed,
        _limits(),
    )
    assert empty_plan.status == "NO_QUALIFIED_OPPORTUNITIES"
    assert empty_plan.target_positions == ()
    assert empty_plan.cash_retention_pct == 1.0
    assert len(empty_plan.orders) == 1
    assert empty_plan.orders[0].symbol == "SOL/USDT"
    assert empty_plan.orders[0].intent_type.value == "close"

    # Data outage must block without blindly closing existing positions
    broken_plan = build_dynamic_weekly_portfolio(
        _snapshot(equity="1000", free_margin="960", data_healthy=False, positions=held),
        vetoed,
        _limits(),
    )
    assert broken_plan.status == "BLOCKED_DATA_UNAVAILABLE"
    assert broken_plan.orders == ()


def test_4_and_7_high_quality_low_vol_tight_stop_hits_37x_absolute_cap() -> None:
    # Exchange permits up to 125x, stop=1.5%, vol=4% -> theoretical/liquidity > 37x, clamped to 37x
    brackets = {
        "BTC/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("500000"), 125, Decimal("0.004")),)
    }
    high_quality = [
        _cand(
            "BTC/USDT",
            council_score=93.0,
            confidence=0.92,
            expected_return_pct=0.08,
            stop_loss_pct=0.015,
            take_profit_pct=0.06,
            volatility_weekly_pct=0.04,
            liquidity_score=0.98,
            entry_price=50000.0,
        )
    ]
    plan = build_dynamic_weekly_portfolio(
        _snapshot(equity="1000", free_margin="1000", prices={"BTC/USDT": Decimal("50000")}, brackets=brackets),
        high_quality,
        _limits(),
    )
    assert plan.status == "READY"
    assert len(plan.target_positions) == 1
    alloc = plan.target_positions[0]
    assert alloc.leverage == ABSOLUTE_MAX_LEVERAGE == 37
    assert alloc.leverage_decision.binding_constraint == "SYSTEM_MAX_37X"
    assert "37" in alloc.leverage_decision.next_leverage_blocker
    assert alloc.potential_loss_usdt <= Decimal("15.05")
    assert alloc.required_margin_usdt < Decimal("35")


def test_5_correlated_candidates_receive_penalty_and_cluster_cap() -> None:
    cands = [
        _cand("ETH/USDT", council_score=85.0, stop_loss_pct=0.02, volatility_weekly_pct=0.06, entry_price=3000.0),
        _cand("SOL/USDT", council_score=83.0, stop_loss_pct=0.02, volatility_weekly_pct=0.06, entry_price=150.0),
        _cand("PAXG/USDT", council_score=80.0, stop_loss_pct=0.02, volatility_weekly_pct=0.05, entry_price=2600.0),
    ]
    corr = {
        "ETH/USDT": {"SOL/USDT": 0.90, "PAXG/USDT": 0.05},
        "SOL/USDT": {"ETH/USDT": 0.90, "PAXG/USDT": 0.05},
        "PAXG/USDT": {"ETH/USDT": 0.05, "SOL/USDT": 0.05},
    }
    plan = build_dynamic_weekly_portfolio(
        _snapshot(
            equity="1000",
            free_margin="1000",
            prices={"ETH/USDT": Decimal("3000"), "SOL/USDT": Decimal("150"), "PAXG/USDT": Decimal("2600")},
            corr=corr,
        ),
        cands,
        _limits(),
    )
    assert plan.pre_trade_risk.passed is True
    by_sym = {a.symbol: a for a in plan.target_positions}
    assert by_sym["SOL/USDT"].correlation_penalty_factor < by_sym["PAXG/USDT"].correlation_penalty_factor
    cluster_risk_pct = float((by_sym["ETH/USDT"].potential_loss_usdt + by_sym["SOL/USDT"].potential_loss_usdt) / Decimal("1000"))
    assert cluster_risk_pct <= 0.06 * 0.50 + 0.001


def test_6_high_volatility_compresses_position_notional_and_leverage() -> None:
    cands = [
        _cand("CALM/USDT", council_score=84.0, stop_loss_pct=0.018, volatility_weekly_pct=0.05, entry_price=10.0),
        _cand("WILD/USDT", council_score=84.0, stop_loss_pct=0.075, volatility_weekly_pct=0.32, expected_return_pct=0.14, take_profit_pct=0.22, entry_price=10.0),
    ]
    brackets = {
        "CALM/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("50000"), 50, Decimal("0.005")),),
        "WILD/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("50000"), 50, Decimal("0.005")),),
    }
    plan = build_dynamic_weekly_portfolio(
        _snapshot(equity="1000", free_margin="1000", prices={"CALM/USDT": Decimal("10"), "WILD/USDT": Decimal("10")}, brackets=brackets),
        cands,
        _limits(),
    )
    by_sym = {a.symbol: a for a in plan.target_positions}
    assert by_sym["WILD/USDT"].target_notional_usdt < by_sym["CALM/USDT"].target_notional_usdt
    assert by_sym["WILD/USDT"].leverage < by_sym["CALM/USDT"].leverage
    assert by_sym["WILD/USDT"].leverage <= 5


def test_8_and_9_binance_notional_bracket_and_stop_liquidation_cap_below_37x() -> None:
    brackets = {
        "TIERED/USDT": (
            VenueLeverageBracket(1, Decimal("0"), Decimal("400"), 50, Decimal("0.005")),
            VenueLeverageBracket(2, Decimal("400"), Decimal("5000"), 10, Decimal("0.01")),
        ),
        "WIDE_SL/USDT": (
            VenueLeverageBracket(1, Decimal("0"), Decimal("100000"), 50, Decimal("0.005")),
        ),
    }
    cands = [
        _cand("TIERED/USDT", council_score=88.0, stop_loss_pct=0.015, volatility_weekly_pct=0.04, entry_price=100.0),
        _cand("WIDE_SL/USDT", council_score=88.0, stop_loss_pct=0.045, take_profit_pct=0.15, expected_return_pct=0.11, volatility_weekly_pct=0.04, entry_price=100.0),
    ]
    plan = build_dynamic_weekly_portfolio(
        _snapshot(
            equity="1000",
            free_margin="1000",
            prices={"TIERED/USDT": Decimal("100"), "WIDE_SL/USDT": Decimal("100")},
            brackets=brackets,
        ),
        cands,
        _limits(),
    )
    by_sym = {a.symbol: a for a in plan.target_positions}
    assert by_sym["TIERED/USDT"].leverage == 10
    assert by_sym["TIERED/USDT"].leverage_decision.binding_constraint == "BINANCE_NOTIONAL_BRACKET"
    assert by_sym["WIDE_SL/USDT"].leverage < 20
    assert by_sym["WIDE_SL/USDT"].leverage_decision.binding_constraint == "STOP_LIQUIDATION_BUFFER"
    assert by_sym["WIDE_SL/USDT"].leverage_decision.safety_margin_to_liquidation_pct > Decimal("0")


def test_10_end_to_end_policy_spine_execution_reconcile_and_independent_lifecycle_derisk(tmp_path, monkeypatch) -> None:
    ex = FakeExchange(
        balance=Decimal("1000"),
        prices={"BTC/USDT": Decimal("50000"), "ETH/USDT": Decimal("3000")},
    )
    repo = Repository(tmp_path / "weekly.db")
    limits = _limits()
    pipe = ExecutionPipeline(
        ex,
        repo,
        limits,
        audit_dir=tmp_path / "audit",
        risk_guard_v0=True,
        mode="paper",
        trading_context=make_paper_trading_context(),
    )

    spine_calls: list[str] = []
    orig_spine = pipe._execute_via_policy_spine
    monkeypatch.setattr(
        pipe,
        "_execute_via_policy_spine",
        lambda *a, **kw: (spine_calls.append(a[0].symbol), orig_spine(*a, **kw))[1],
    )

    brackets = {
        "BTC/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("500000"), 125, Decimal("0.004")),),
        "ETH/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("500000"), 50, Decimal("0.005")),),
    }
    plan = plan_dynamic_weekly_rebalance(
        snapshot=_snapshot(
            equity="1000",
            free_margin="1000",
            prices={"BTC/USDT": Decimal("50000"), "ETH/USDT": Decimal("3000")},
            brackets=brackets,
        ),
        limits=limits,
        candidates=[
            _cand("BTC/USDT", council_score=90.0, stop_loss_pct=0.015, volatility_weekly_pct=0.04, entry_price=50000.0),
            _cand("ETH/USDT", side="SHORT", council_score=86.0, stop_loss_pct=0.025, volatility_weekly_pct=0.08, entry_price=3000.0),
        ],
    )
    assert plan.status == "READY"
    assert len(plan.orders) == 2

    # Sync fake exchange position size automatically when entry orders run
    orig_create = ex.create_entry_order

    def _recording_order(symbol, side, order_type, amount, price=None, client_order_id=None, **kw):
        res = orig_create(symbol, side, order_type, amount, price, client_order_id, **kw)
        signed = amount if side == "buy" else -amount
        if not kw.get("reduce_only"):
            ex.set_position_size(symbol, ex.fetch_position_size(symbol) + signed)
        return res

    monkeypatch.setattr(ex, "create_entry_order", _recording_order)

    exec_report, recon = execute_and_reconcile_weekly_rebalance(plan, pipe, auto_confirm=True)
    assert exec_report.all_succeeded is True
    assert exec_report.executed_count == 2
    assert set(spine_calls) == {"BTC/USDT", "ETH/USDT"}
    assert repo.count_open_positions() == 2
    assert recon.reconciled is True

    # Independent post-trade lifecycle monitor triggers DE_RISK_REDUCE on high margin utilization
    btc_pos = repo.get_open_position_for_symbol("BTC/USDT")
    eth_pos = repo.get_open_position_for_symbol("ETH/USDT")
    assert btc_pos is not None and eth_pos is not None
    life_snap = LifecycleAccountSnapshot(
        as_of_utc=_now(),
        equity_usdt=Decimal("960"),
        free_margin_usdt=Decimal("220"),
        used_margin_usdt=Decimal("740"),  # 77.1% utilization > 70% de-risk threshold
        daily_pnl_pct=Decimal("-0.015"),
        weekly_drawdown_pct=Decimal("0.04"),
        positions=(
            ExistingPositionInput(
                symbol="BTC/USDT",
                side="LONG",
                quantity=btc_pos.size,
                notional_usdt=btc_pos.size * Decimal("50000"),
                entry_price=btc_pos.entry_price,
                mark_price=Decimal("50000"),
                leverage=btc_pos.leverage,
                isolated_margin_usdt=Decimal("400"),
                stop_price=btc_pos.stop_loss_price,
                liquidation_price=btc_pos.liquidation_price,
            ),
            ExistingPositionInput(
                symbol="ETH/USDT",
                side="SHORT",
                quantity=eth_pos.size,
                notional_usdt=eth_pos.size * Decimal("3000"),
                entry_price=eth_pos.entry_price,
                mark_price=Decimal("3000"),
                leverage=eth_pos.leverage,
                isolated_margin_usdt=Decimal("340"),
                stop_price=eth_pos.stop_loss_price,
                liquidation_price=eth_pos.liquidation_price,
            ),
        ),
    )
    decision, life_orders = monitor_weekly_portfolio_risk(life_snap, limits, pipeline=pipe)
    assert decision.status == "DE_RISK_TRIGGERED"
    assert any(a.action == "DE_RISK_REDUCE" for a in decision.actions)
    assert all(o.success for o in life_orders)


def test_expired_trade_intent_is_still_rejected(tmp_path) -> None:
    """A snapshot older than the 24h intent window is refused by the live risk clock."""
    ex = FakeExchange(
        balance=Decimal("1000"),
        prices={"BTC/USDT": Decimal("50000"), "ETH/USDT": Decimal("3000")},
    )
    repo = Repository(tmp_path / "weekly-expired.db")
    limits = _limits()
    pipe = ExecutionPipeline(
        ex,
        repo,
        limits,
        audit_dir=tmp_path / "audit-expired",
        risk_guard_v0=True,
        mode="paper",
        trading_context=make_paper_trading_context(),
    )
    brackets = {
        "BTC/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("500000"), 125, Decimal("0.004")),),
        "ETH/USDT": (VenueLeverageBracket(1, Decimal("0"), Decimal("500000"), 50, Decimal("0.005")),),
    }
    stale = datetime.now(timezone.utc) - timedelta(hours=48)
    plan = plan_dynamic_weekly_rebalance(
        snapshot=_snapshot(
            equity="1000",
            free_margin="1000",
            prices={"BTC/USDT": Decimal("50000"), "ETH/USDT": Decimal("3000")},
            brackets=brackets,
            as_of=stale,
        ),
        limits=limits,
        candidates=[
            _cand("BTC/USDT", council_score=90.0, stop_loss_pct=0.015, volatility_weekly_pct=0.04, entry_price=50000.0),
            _cand("ETH/USDT", side="SHORT", council_score=86.0, stop_loss_pct=0.025, volatility_weekly_pct=0.08, entry_price=3000.0),
        ],
    )
    assert plan.status == "READY"
    assert len(plan.orders) == 2
    assert plan.as_of_utc == stale

    exec_report, _recon = execute_and_reconcile_weekly_rebalance(plan, pipe, auto_confirm=True)
    assert exec_report.executed_count == 0
    assert exec_report.all_succeeded is False
    assert exec_report.rejected_messages == (
        "BTC/USDT: TradeIntent 已过期",
        "ETH/USDT: TradeIntent 已过期",
    )
    assert repo.count_open_positions() == 0


def test_experimental_client_leverage_brackets_and_dynamic_execute_plan(tmp_path) -> None:
    def _fake_req(method, url, headers):
        if "/fapi/v1/leverageBracket" in url:
            return 200, json.dumps([
                {
                    "symbol": "BTCUSDT",
                    "brackets": [
                        {"bracket": 1, "initialLeverage": 50, "notionalFloor": 0, "notionalCap": 50000, "maintMarginRatio": 0.004, "cum": 0},
                    ],
                }
            ])
        return 200, json.dumps({"orderId": 1, "clientOrderId": "x"})

    client = ExperimentalFuturesClient(api_key="k", api_secret="s", base_url="https://example.test", request=_fake_req)
    brackets = client.leverage_brackets("BTCUSDT")
    assert brackets["BTCUSDT"][0].max_leverage == 50

    from dataclasses import replace

    import pytest

    from sigforge.application.experimental_live import ExperimentalLiveError
    from tests.test_experimental_live import _ks, _ks_store

    store = tmp_path / "isolated" / "sigforge.db"
    scope = replace(load_scope(now=_now(), environment="demo"), kill_switch=_ks(store))
    assert scope.symbol_leverage <= 3

    rplan = RebalancePlan(
        orders=(OrderPlan("BTCUSDT", "BUY", "0.01", "LONG", False, 500.0, "increase"),),
        notes=(),
        hedge=True,
        opens=("BTCUSDT",),
        targets_usdt={"BTCUSDT": 500.0},
    )
    with pytest.raises(ExperimentalLiveError, match="Kill Switch"):
        execute_plan(client, rplan, scope=scope, state_dir=tmp_path, leverage={"BTCUSDT": 25}, max_leverage=37)
    _ks_store(store)
    acks = execute_plan(
        client,
        rplan,
        scope=scope,
        state_dir=tmp_path,
        leverage={"BTCUSDT": 25},
        max_leverage=37,
    )
    assert len(acks) == 1
