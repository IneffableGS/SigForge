"""RC.2 P0/P1 defect counterexample & closure regression suite.

Reproduces and verifies closure of all RC.1 independent audit P0/P1 findings:
- P0 T01 + P1 T02: Whole-account out-of-scope inventory check, protective order verification,
  worst-case risk buffers, and fee/funding-aware multi-fill settlement.
- P1 R04: Pairs stop_z same-bar re-entry prevention, cooldown, valid entry band, cost parity.
- P1 R02/R03: Partial-TP metadata preservation across all exit paths, next-bar-open signal exit,
  and per-leg daily cashflow attribution.
- P1 D02: Observer startup isolation from synthetic model training and frozen cognitive stack.
- P1 G01: Historic preregistration lock git-origin provenance & additive AST compatibility.
- P1 M01/M02: Adaptive raw-trade polling, gap reconciliation against aggTrades without fabrication,
  and head-clipping/coverage reporting.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import numpy as np
import pytest

from sigforge.application.lock_provenance import (
    HistoricLockOrigin,
    is_additive_python_compatible,
    verify_historic_lock_compatibility,
)
from sigforge.application.paper_portfolio_budget import PaperBudgetError, PaperPortfolioBudget
from sigforge.application.production_execution_attempt_ledger import STATE_COMPLETE, STATE_SUBMITTED
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    run_backtest,
)
from sigforge.layer7_evolution.research.stat_arb_backtest import PairBacktestSpec, run_pair_backtest
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.test_execution_paper_flow_integration import _limits
from tests.test_intraday_backtest import _make_series
from tests.test_paper_portfolio_budget import ACCOUNT, _case
from tests.test_paper_replay import SYMBOLS, _scope
from tools.ops import public_market_capture as cap

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# P0 T01 & P1 T02: Whole-account inventory, protection coverage & costed settle
# ---------------------------------------------------------------------------


def test_t01_out_of_scope_sol_position_blocks_admission_and_reservation(tmp_path):
    """Exact reproduction of RC.1 T01 counterexample (paper.py): SOL/USDT outside BTC/ETH scope."""
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(20), loss_limit=D(1))
    ex = FakeExchange(balance=D(200), prices={s: D(100) for s in (*SYMBOLS, "SOL/USDT")})
    case = _case(tmp_path, now, "T01")
    del case["now"]
    guard.bind_window(
        valid_from=now,
        expires=now + timedelta(seconds=60),
        max_entries=1,
        scopes={s: _scope(case["intent"]) for s in SYMBOLS},
    )

    # Out-of-scope SOL inventory blocks even before reservation.
    ex.set_position_size("SOL/USDT", D(2))
    with pytest.raises(PaperBudgetError, match="UNTRACKED_INVENTORY:SOL/USDT"):
        guard.reserve(now=now, exchange=ex, **case)

    # Clear SOL, reserve cleanly, then inject SOL before begin_submission (RC.1 exact probe).
    ex.set_position_size("SOL/USDT", D(0))
    guard.reserve(now=now, exchange=ex, **case)
    repo = Repository(tmp_path / "repo.db")

    # In-scope untracked ETH blocked.
    ex.set_position_size("ETH/USDT", D(2))
    with pytest.raises(PaperBudgetError, match="UNTRACKED_INVENTORY:ETH/USDT"):
        guard.begin_submission(now=now, exchange=ex, repository=repo, **case)
    ex.set_position_size("ETH/USDT", D(0))

    # Out-of-scope untracked SOL MUST ALSO be blocked!
    ex.set_position_size("SOL/USDT", D(2))
    with pytest.raises(PaperBudgetError, match="UNTRACKED_INVENTORY:OUT_OF_SCOPE:SOL/USDT"):
        guard.begin_submission(now=now, exchange=ex, repository=repo, **case)

    recon = guard.reconcile_account(exchange=ex, repository=repo)
    assert not recon["clean"]
    assert any("OUT_OF_SCOPE_POSITION:SOL/USDT" in a for a in recon["anomalies"])

    # Once SOL is cleared, admission succeeds.
    ex.set_position_size("SOL/USDT", D(0))
    guard.begin_submission(now=now, exchange=ex, repository=repo, **case)


def test_t02_inadequate_protection_and_costed_settlement(tmp_path):
    """Verify protective order qty/side/trigger checks and fee/funding-aware settlement."""
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(
        tmp_path,
        ACCOUNT,
        capital=D(30),
        loss_limit=D("2.00"),
        fee_bps=D("5"),
        gap_buffer_bps=D("10"),
    )
    ex = FakeExchange(balance=D(200), prices={s: D(100) for s in SYMBOLS})
    repo = Repository(tmp_path / "paper.db")
    pipe = ExecutionPipeline(
        ex, repo, _limits(), audit_dir=tmp_path / "audit", risk_guard_v0=True, trading_context=make_paper_trading_context()
    )

    c1 = _case(tmp_path, now, "A1")
    del c1["now"]
    c2 = _case(tmp_path, now, "A2")
    del c2["now"]
    # Point c2 at ETH/USDT via separate chain helper would need different symbol; test protection on c1 directly.
    guard.bind_window(
        valid_from=now,
        expires=now + timedelta(minutes=2),
        max_entries=2,
        scopes={s: _scope(c1["intent"], cap=D(20)) for s in SYMBOLS},
    )
    prop = pipe.propose(c1["intent"])
    assert prop.approval
    guard.reserve(now=now, exchange=ex, **c1)
    guard.begin_submission(now=now, exchange=ex, repository=repo, **c1)
    order = pipe.confirm_and_execute(prop.approval.approval_id)
    assert order.success
    ex.set_position_size(c1["intent"].symbol, order.amount)
    observed = ex.query_order(c1["intent"].symbol, client_order_id=order.client_order_id)
    c1["ledger"].mark(c1["attempt_id"], STATE_SUBMITTED, exchange_order_id=observed["id"])
    c1["ledger"].mark(c1["attempt_id"], STATE_COMPLETE)

    # Corrupt stop-loss quantity below position size -> reconcile_account detects INADEQUATE_PROTECTION.
    pos = repo.list_open_positions()[0]
    ex._conditional_orders[str(pos.stop_loss_order_id)]["amount"] = float(pos.size / 2)
    recon = guard.reconcile_account(exchange=ex, repository=repo)
    assert not recon["clean"]
    assert any("INADEQUATE_PROTECTION" in a for a in recon["anomalies"])

    # Restore SL quantity and corrupt SL side to BUY (wrong direction for long) -> still rejected.
    ex._conditional_orders[str(pos.stop_loss_order_id)]["amount"] = float(pos.size)
    ex._conditional_orders[str(pos.stop_loss_order_id)]["side"] = "BUY"
    recon2 = guard.reconcile_account(exchange=ex, repository=repo)
    assert not recon2["clean"]
    assert any("INADEQUATE_PROTECTION" in a for a in recon2["anomalies"])

    # Restore valid SL and close with real fee + funding reconciliation.
    ex._conditional_orders[str(pos.stop_loss_order_id)]["side"] = "SELL"
    assert guard.reconcile_account(exchange=ex, repository=repo)["clean"]

    ex.fill_order(pos.take_profit_order_ids[0])
    assert pipe.run_protector()["closed_positions"] == [pos.position_id]
    for sib in ex.fetch_open_conditional_orders(c1["intent"].symbol):
        ex.cancel_conditional_order(c1["intent"].symbol, sib["algoId"])

    net_cash = guard.settle_flat(
        c1["attempt_id"],
        ledger=c1["ledger"],
        exchange=ex,
        repository=repo,
        allow_fees=True,
        funding_usdt=D("-0.05"),
    )
    assert net_cash == D("0.55")


# ---------------------------------------------------------------------------
# P1 R04: Pairs stop_z same-bar re-entry prevention & cost consistency
# ---------------------------------------------------------------------------


def test_r04_stop_z_forbids_same_bar_reentry_and_charges_full_turnover():
    """Verify stop_z always flattens, enforces cooldown, blocks |z|>=stop_z entry, and charges full cost."""
    n = 160
    ts = [1_700_000_000_000 + i * 3_600_000 for i in range(n)]
    rng = np.random.default_rng(7)
    px = 100.0 + np.cumsum(rng.normal(0.0, 0.3, size=n))
    # Construct stationary spread that drops into entry_z (-2.5), then blows out past stop_z (-5.0),
    # stays blown out for 2 bars, then returns inside entry band.
    spread = rng.normal(0.0, 0.25, size=n)
    spread[95] = -1.2   # entry trigger (~ -2.5..-3.5 sigma)
    spread[96] = -3.0   # blowout well beyond stop_z=4.0
    spread[97] = -3.1   # still beyond stop_z
    spread[98] = -0.1   # reverts
    py = 1.0 * px + 10.0 + spread

    spec = PairBacktestSpec(
        symbol_y="AAVEUSDT",
        symbol_x="ETHUSDT",
        estimation_window=60,
        zscore_window=24,
        entry_z=2.0,
        exit_z=0.5,
        stop_z=4.0,
        stop_cooldown_bars=1,
        cost_bps_per_side=8.5,
        bar_hours=1.0,
        n_boot=10,
    )
    res = run_pair_backtest(ts, py, px, spec)
    stop_trades = [t for t in res["trades"] if t.get("exit_reason") == "stop_z"]
    assert stop_trades, "Expected at least one stop_z exit in counterexample"

    periods_by_ts = {p["ts_ms"]: p for p in res["periods"]}
    for st in stop_trades:
        p = periods_by_ts[st["exit_ts_ms"]]
        # Must NEVER re-enter on the same bar as stop_z!
        assert p["state"] == 0
        assert p["exited_this_bar"] is True
        assert p["entered_this_bar"] is False
        assert p["w_y"] == 0.0 and p["w_x"] == 0.0
        # Full closing turnover (~1.0) and full one-side exit cost (8.5 bp), never ~0.073 bp net delta!
        assert p["turnover"] == pytest.approx(1.0, abs=1e-9)
        assert p["cost"] == pytest.approx(8.5 / 1e4, abs=1e-9)

    # No trade can ever open at |z| >= stop_z!
    for tr in res["trades"]:
        assert abs(tr["entry_z"]) < spec.stop_z
    # And no period can simultaneously have stop_z exit and active position!
    for p in res["periods"]:
        if p["exit_reason"] == "stop_z":
            assert p["state"] == 0


def test_r04_price_beta_units_mode_explicitly_weights_by_notional():
    n = 100
    ts = [1_700_000_000_000 + i * 3_600_000 for i in range(n)]
    px = np.linspace(10.0, 12.0, n)
    py = 50.0 * px + np.sin(np.arange(n) / 3.0) * 5.0
    spec = PairBacktestSpec(
        symbol_y="BTCUSDT",
        symbol_x="XRPUSDT",
        estimation_window=40,
        zscore_window=15,
        entry_z=1.5,
        exit_z=0.3,
        stop_z=4.0,
        hedge_weight_mode="price_beta_units",
        bar_hours=1.0,
        n_boot=10,
    )
    res = run_pair_backtest(ts, py, px, spec)
    assert res["spec"]["hedge_weight_mode"] == "price_beta_units"
    active = [p for p in res["periods"] if p["state"] != 0]
    assert active
    # With py ~= 50 * px and beta ~= 50, notional_y ~= notional_x => |w_y| ~= |w_x| ~= 0.5!
    assert abs(abs(active[0]["w_y"]) - 0.5) < 0.05


# ---------------------------------------------------------------------------
# P1 R02 & R03: Partial-TP metadata preservation & next-bar-open signal exit
# ---------------------------------------------------------------------------


class _Tp1ThenSignalReverseStrategy(IntradayStrategy):
    strategy_id = "test_tp1_reverse"

    def __init__(self, reverse_bar: int | None) -> None:
        self._reverse_bar = reverse_bar

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        if ctx.bar_index == 0:
            return EngineStepOrders(
                submit_orders=[
                    PendingOrder(
                        order_id="ord-1",
                        side="long",
                        order_type="market",
                        trigger_price=100.0,
                        stop_loss=90.0,
                        tp1_price=110.0,
                        tp2_price=140.0,
                        tp1_ratio=0.5,
                        move_to_breakeven_on_tp1=False,
                        fixed_qty=2.0,
                    )
                ]
            )
        if self._reverse_bar is not None and ctx.bar_index == self._reverse_bar and ctx.open_position is not None:
            return EngineStepOrders(close_position_reason="signal_reverse_exit")
        return None


@pytest.mark.parametrize("reverse_bar,expected_reason", [(3, "signal_reverse_exit"), (None, "end_of_sample")])
def test_r02_r03_partial_tp_metadata_preserved_and_next_bar_open_exit(reverse_bar, expected_reason):
    """Reproduces RC.1 R02 (302 lost partial_fills) and R03 (same_close reverse exit)."""
    # 5 daily bars (1440m) across 5 distinct UTC days so cross-day TP1 attribution is tested.
    o = np.array([100.0, 100.0, 105.0, 108.0, 112.0])
    h = np.array([102.0, 104.0, 115.0, 109.0, 113.0])  # Bar 2 hits TP1=110
    lo = np.array([98.0, 99.0, 104.0, 106.0, 110.0])
    c = np.array([100.0, 103.0, 108.0, 107.0, 111.0])
    series = _make_series(o, h, lo, c, tf_min=1440)
    inst = InstrumentSpec(tick_size=0.01, qty_step=0.1, min_qty=0.1, commission_bps=5.0, slippage_ticks=0.0, slippage_bps=3.5)

    report = run_backtest(
        series,
        _Tp1ThenSignalReverseStrategy(reverse_bar),
        instrument=inst,
        risk_config=AccountRiskConfig(initial_equity=100_000.0, max_total_position=10.0),
        signal_exit_timing="next_bar_open",
    )
    assert len(report.trades) == 1
    tr = report.trades[0]
    assert tr.tp1_filled is True
    assert tr.exit_reason == expected_reason

    # R02: partial_fills and fill_legs MUST be preserved on both signal_reverse_exit and end_of_sample!
    partials = tr.metadata.get("partial_fills")
    assert isinstance(partials, list) and len(partials) == 1
    assert partials[0]["qty"] == pytest.approx(1.0)
    legs = tr.metadata.get("fill_legs")
    assert isinstance(legs, list) and len(legs) == 3  # ENTRY + PARTIAL_CLOSE + FINAL_EXIT
    assert sum(leg["gross_pnl"] for leg in legs) == pytest.approx(tr.gross_pnl, abs=1e-9)
    assert sum(leg.get("commission", leg.get("exit_commission", 0.0)) for leg in legs) == pytest.approx(
        tr.commission_paid, abs=1e-9
    )

    # R03: signal_reverse_exit signaled on bar 3 MUST fill on bar 4 OPEN (112.0 - slip), NOT bar 3 close (107.0)!
    if expected_reason == "signal_reverse_exit":
        assert tr.exit_bar == 4
        assert tr.metadata["execution_timing"]["signal_bar"] == 3
        assert tr.metadata["execution_timing"]["fill_bar"] == 4
        assert tr.metadata["execution_timing"]["timing_mode"] == "next_bar_open"
        expected_raw = 112.0
        assert abs(tr.exit_price - expected_raw * (1.0 - 3.5 / 1e4)) < 0.02

    # Cross-day cashflow attribution sums to total trade net PnL!
    cf_rows = report.diagnostics["daily_cashflow_attribution"]
    assert len(cf_rows) >= 3  # entry day + TP1 day + final exit day
    assert sum(row["net_pnl"] for row in cf_rows) == pytest.approx(tr.net_pnl, abs=1e-3)


# ---------------------------------------------------------------------------
# P1 D02: Observer startup isolation from synthetic training & frozen chain
# ---------------------------------------------------------------------------


def test_d02_observer_startup_creates_no_models_or_dbs(tmp_path, monkeypatch):
    """Private observer node must NEVER trigger synthetic model training or frozen cognitive stack."""
    from fastapi.testclient import TestClient

    # Poison _build_cognitive_stack to ensure observer NEVER calls it.
    import sigforge.application.factory as factory_mod

    def _forbid(*args, **kwargs):
        raise AssertionError("Observer startup must never invoke frozen factory_cognitive")

    monkeypatch.setattr(factory_mod, "_build_cognitive_stack", _forbid)

    state = tmp_path / "state"
    state.mkdir()
    (state / "public").mkdir()
    (state / "public" / "campaign.json").write_text(
        json.dumps({"authorizes_orders": False, "stat_kind": "EXPLORATORY", "runs": []}),
        encoding="utf-8",
    )

    spec = importlib.util.spec_from_file_location("rc_serve_d02", ROOT / "deploy/rc/serve.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Point serve.py ROOT at a staged release layout with ui/assets (as in rc.tar.gz).
    fake_root = tmp_path / "release"
    (fake_root / "ui" / "assets").mkdir(parents=True)
    (fake_root / "ui" / "index.html").write_text("<html><body>observer</body></html>", encoding="utf-8")
    (fake_root / "config").mkdir(parents=True)
    monkeypatch.setattr(mod, "ROOT", fake_root)

    gate = mod.observer(state)
    assert list(state.rglob("*.db")) == []
    assert list(state.rglob("*.joblib")) == []
    assert not any("synthetic_ohlcv" in p.read_text(errors="ignore") for p in state.rglob("*.json"))

    # Verify /health and /symbols respond 200 via Starlette/ASGI test client.
    client = TestClient(gate)
    assert client.get("/health").status_code == 200
    assert client.get("/symbols").status_code == 200
    assert client.get("/ui/react/observation/campaign.json").status_code == 200
    assert client.post("/symbols").status_code == 403
    assert client.get("/trade").status_code == 404


# ---------------------------------------------------------------------------
# P1 G01: Historic lock provenance & AST compatibility verifier
# ---------------------------------------------------------------------------


def test_g01_historic_lock_provenance_accepts_additive_withdrawn_and_rejects_incompatible(tmp_path):
    # 1. Real withdrawn lock passes with additive-only risk_metrics.py compatibility.
    verdict = verify_historic_lock_compatibility(
        ROOT / "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
        root=ROOT,
        withdrawn_units=("H-LOWVOL-1W",),
    )
    assert verdict["ok"] is True
    assert verdict["status"] == "ORIGIN_COMPATIBLE_WITHDRAWN"
    assert verdict["origin_matches"] == 15
    assert verdict["additive_compatible"] == ["src/sigforge/contracts/risk_metrics.py"]

    # 2. Modifying an original function AST MUST fail compatibility check.
    orig = b"def sharpe(x):\n    return sum(x)\n"
    additive = b"def sharpe(x):\n    return sum(x)\n\ndef sortino(x):\n    return 0\n"
    mutated = b"def sharpe(x):\n    return sum(x) + 1\n"
    assert is_additive_python_compatible(orig, additive) == (True, [])
    ok, diffs = is_additive_python_compatible(orig, mutated)
    assert not ok and "MODIFIED_SYMBOL:def:sharpe" in diffs

    # 3. Wrong origin revision MUST fail closed (LOCK_TAMPERED / ORIGIN_MISMATCH).
    bad_origin = {
        "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json": HistoricLockOrigin(
            lock_relpath="docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
            origin_revision="0000000000000000000000000000000000000000",
            lock_sha256="",
            withdrawn_units=("H-LOWVOL-1W",),
            withdrawal_reference="UNIT-WITHDRAWAL-2026-12-03",
            additive_compatible_paths=("src/sigforge/contracts/risk_metrics.py",),
        )
    }
    bad_verdict = verify_historic_lock_compatibility(
        ROOT / "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
        root=ROOT,
        withdrawn_units=("H-LOWVOL-1W",),
        origins=bad_origin,
    )
    assert bad_verdict["ok"] is False
    assert bad_verdict["status"] == "LOCK_TAMPERED"

    # 4. Non-withdrawn lock with drift MUST fail closed (INCOMPATIBLE_DRIFT).
    active_origin = {
        "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json": HistoricLockOrigin(
            lock_relpath="docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
            origin_revision="e6bb89a4262eba73cc7d837234a227d9c3893c03",
            lock_sha256="",
            withdrawn_units=(),
            withdrawal_reference=None,
            additive_compatible_paths=("src/sigforge/contracts/risk_metrics.py",),
        )
    }
    active_verdict = verify_historic_lock_compatibility(
        ROOT / "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json",
        root=ROOT,
        withdrawn_units=(),
        origins=active_origin,
    )
    assert active_verdict["ok"] is False
    assert active_verdict["status"] == "INCOMPATIBLE_DRIFT"


# ---------------------------------------------------------------------------
# P1 M01 & M02: BTC raw-trade gap reconciliation, adaptive polling & clipping
# ---------------------------------------------------------------------------


def test_m01_m02_adaptive_polling_gap_reconciliation_and_head_clipping(tmp_path):
    assert cap.adaptive_trade_period(10, gap_detected=False) == cap.TRADE_PERIOD
    assert cap.adaptive_trade_period(300, gap_detected=False) == cap.TRADE_PERIOD_BURST
    assert cap.adaptive_trade_period(600, gap_detected=False) == cap.TRADE_PERIOD_MIN
    assert cap.adaptive_trade_period(5, gap_detected=True) == cap.TRADE_PERIOD_MIN

    c = cap.Capture(tmp_path / "m01")
    s = "BTCUSDT"
    try:
        # Head-clipped aggTrade before book is ready.
        c.market(s, dict(e="aggTrade", E=1700000000100, a=10, f=100, l=101, p="50000", q="0.5", m=False))
        assert c.head_clipped_aggs[s] == 1

        # Raw trade poll creates a 233-ID gap (101..333) just like RC.1 BTCUSDT.
        c.poll(s, "trades", [dict(id=100, price="50000", qty="0.1", time=1700000000000, isBuyerMaker=False)])
        c.poll(s, "trades", [dict(id=334, price="50010", qty="0.2", time=1700000000947, isBuyerMaker=True)])
        assert c.next_trade_wait[s] == cap.TRADE_PERIOD_MIN

        # Incoming aggTrades inside the missing span [101, 333] reconcile without fabricating raw trades!
        c.market(s, dict(e="aggTrade", E=1700000000500, a=11, f=105, l=120, p="50005", q="1.25", m=False))
        c.market(s, dict(e="aggTrade", E=1700000000600, a=12, f=121, l=333, p="50008", q="2.75", m=True))

        q = c.quality_summary()[s]
        assert q["raw_trade_unique"] == 2
        assert q["raw_trade_missing_ids"] == 233
        assert q["raw_trade_complete"] is False
        assert q["fabricated_from_agg"] is False
        assert q["head_clipped_agg_trades"] == 3
        assert q["raw_trade_gap_count"] == 1
        gap = q["raw_trade_gaps"][0]
        assert (gap["start_id"], gap["end_id"], gap["missing_id_span"]) == (101, 333, 233)
        assert gap["status"] == "UNRECOVERABLE_PUBLIC_GAP"
        assert gap["fabricated_from_agg"] is False
        assert gap["reconciled_agg_interior"] == 2
        assert gap["reconciled_interior_qty"] == "4.00"
        # Raw trades state must NEVER contain fabricated IDs inside [101, 333].
        assert [p["t"] for p in c.state[s]["raw_trades"]] == [334]
    finally:
        c.raw.close()
