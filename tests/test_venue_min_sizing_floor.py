"""Option B: venue-minimum-aware PM sizing floor (step-aware, live-only).

Covers the design-review matrix:
  * step-aware floor conversion (minExec -> size_pct_equity);
  * PM natural >= floor -> unchanged; natural < floor -> floored;
  * floor > PM cap 0.05 -> FAIL-CLOSED hold (cap never expanded);
  * close/reduce/add never floored;
  * no floor param -> PM output identical to legacy formula;
  * live-only injection (paper/testnet/demo untouched);
  * floor survives amount_to_precision (notional >= venue min).
"""

from __future__ import annotations

import asyncio
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.venue_filters import (
    VenueOrderFilters,
    VenueOrderValidator,
    compute_venue_min_size_pct,
    parse_market_filters,
)
from sigforge.application.decision_pipeline import (
    resolve_venue_min_size_pct,
    run_council,
)
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    DebateRound,
    RiskAssessment,
)
from sigforge.layer5_execution.risk.sizing import compute_order_amount


def _bars(n: int = 30):
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=100,
            high=101,
            low=99,
            close=100,
            volume=10.0,
        )
        for i in range(n)
    ]


def _debate(bias: str, confidence: float):
    return DebateConclusion(
        bias=bias,
        confidence=confidence,
        summary="test",
        rounds=[
            DebateRound(
                round_num=1,
                bull_thesis="up",
                bear_thesis="down",
                bull_confidence=confidence,
                bear_confidence=1.0 - confidence,
            )
        ],
    )


def _risk():
    return RiskAssessment(approved=True, risk_score=0.2, notes=[])


def _pm():
    return PortfolioManagerAgent(
        weights={
            "ranging": {
                "technical": 0.5,
                "flow": 0.2,
                "macro": 0.15,
                "sentiment": 0.15,
            }
        }
    )


def _bullish_reports():
    return [
        AnalystReport(agent_id="technical", bias="long", confidence=0.55, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.5, thesis="sent"),
    ]


def _bearish_reports():
    return [
        AnalystReport(agent_id="technical", bias="short", confidence=0.55, thesis="down"),
        AnalystReport(agent_id="flow", bias="short", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="short", confidence=0.5, thesis="sent"),
    ]


def _sol_filters() -> VenueOrderFilters:
    return VenueOrderFilters(Decimal("0.01"), Decimal("0.01"), Decimal("5"))


def _floor_to_step(amount: Decimal, step: Decimal) -> Decimal:
    return (amount / step).to_integral_value(rounding=ROUND_FLOOR) * step


# ---------------------------------------------------------------- pure floor


def test_floor_sol_at_75_86() -> None:
    floor = compute_venue_min_size_pct(_sol_filters(), Decimal("75.86"), Decimal("120.0"))
    assert floor == Decimal("0.0443")


def test_floor_price_100() -> None:
    floor = compute_venue_min_size_pct(_sol_filters(), Decimal("100"), Decimal("120.0"))
    assert floor == Decimal("0.0417")


def test_floor_price_350_exceeds_pm_cap() -> None:
    floor = compute_venue_min_size_pct(_sol_filters(), Decimal("350"), Decimal("120.0"))
    assert floor > Decimal("0.05")
    assert floor == Decimal("0.0584")


def test_floor_survives_amount_to_precision() -> None:
    price = Decimal("75.86")
    floor = compute_venue_min_size_pct(_sol_filters(), price, Decimal("120.0"))
    amount = compute_order_amount(Decimal("120.0"), floor, price, 1)
    amount = _floor_to_step(amount, Decimal("0.01"))
    assert amount == Decimal("0.07")
    assert amount * price >= Decimal("5.0")


def test_floor_rounds_up_to_intent_precision_at_75_48() -> None:
    """P1 precision hole: intent_builder rounds size_pct to 4dp; the floor must
    be pre-aligned UP to 4dp so the final qty never drops below the step
    boundary (price 75.48: exact 0.04403 -> 4dp-down 0.0440 -> qty 0.06)."""

    price = Decimal("75.48")
    floor = compute_venue_min_size_pct(_sol_filters(), price, Decimal("120.0"))
    assert floor == Decimal("0.0441")  # ceil to 4dp
    amount = compute_order_amount(Decimal("120.0"), floor, price, 1)
    amount = _floor_to_step(amount, Decimal("0.01"))
    assert amount == Decimal("0.07")
    assert amount * price >= Decimal("5.0")


def test_floor_rounds_up_to_intent_precision_at_75_86() -> None:
    price = Decimal("75.86")
    floor = compute_venue_min_size_pct(_sol_filters(), price, Decimal("120.0"))
    assert floor == Decimal("0.0443")
    amount = compute_order_amount(Decimal("120.0"), floor, price, 1)
    amount = _floor_to_step(amount, Decimal("0.01"))
    assert amount == Decimal("0.07")
    assert amount * price >= Decimal("5.0")


def test_size_below_venue_min_observation_at_75_48() -> None:
    """The pre-fix 4dp-down size (0.0440) at 75.48 must be rejected by the
    venue gate WITH the size_below_venue_min marker; the fixed floor (0.0441)
    must pass."""

    exchange = _FakeExchange()
    validator = VenueOrderValidator(exchange)
    price = Decimal("75.48")

    legacy = SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0440")),
        leverage=1,
    )
    blocked = validator.validate_intent(legacy, price=price, equity=Decimal("120.0"))
    assert blocked.ok is False
    assert "size_below_venue_min" in blocked.reason

    fixed = SimpleNamespace(
        symbol="SOL/USDT",
        entry=SimpleNamespace(size_pct_equity=Decimal("0.0441")),
        leverage=1,
    )
    allowed = validator.validate_intent(fixed, price=price, equity=Decimal("120.0"))
    assert allowed.ok is True


# ------------------------------------------------------------ PM behavior


def test_pm_natural_above_floor_unchanged() -> None:
    pm = _pm()
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.9),
        _risk(),
        "ranging",
        venue_min_size_pct=0.044252,
    )
    assert decision is not None
    assert decision.action == "open_long"
    # confidence=0.9 -> natural = min(0.05, 0.03 + 0.018) = 0.048
    assert decision.position_size == pytest.approx(0.048, abs=1e-4)


def test_pm_natural_below_floor_uses_floor() -> None:
    pm = _pm()
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        venue_min_size_pct=0.044252,
    )
    assert decision is not None
    assert decision.action == "open_long"
    # confidence=0.5 -> natural = 0.04 < floor 0.044252
    assert decision.position_size == pytest.approx(0.044252, abs=1e-4)


def test_pm_floor_exceeds_cap_fails_closed_hold() -> None:
    pm = _pm()
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.9),
        _risk(),
        "ranging",
        venue_min_size_pct=0.06,
    )
    assert decision is not None
    assert decision.action == "hold"
    assert decision.position_size == 0.0
    assert "venue_min_exceeds_pm_cap" in (decision.rationale or "")


def test_pm_no_floor_param_output_unchanged() -> None:
    pm = _pm()
    baseline = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
    )
    with_floor_none = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        venue_min_size_pct=None,
    )
    assert baseline is not None and with_floor_none is not None
    assert baseline.action == with_floor_none.action
    assert baseline.position_size == with_floor_none.position_size


def test_pm_floor_ignored_for_close() -> None:
    pm = _pm()
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bearish_reports(),
        _debate("neutral", 0.5),
        _risk(),
        "ranging",
        has_position=True,
        position_side="long",
        venue_min_size_pct=0.06,
    )
    assert decision is not None
    assert decision.action == "close"
    assert decision.position_size > 0.0


def test_pm_floor_ignored_for_add() -> None:
    pm = _pm()
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish_reports(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        has_position=True,
        position_side="long",
        venue_min_size_pct=0.06,
    )
    assert decision is not None
    assert decision.action == "add"
    assert decision.position_size > 0.0


def test_pm_floor_ignored_for_reduce() -> None:
    pm = _pm()
    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.08, thesis="up"),
        AnalystReport(agent_id="flow", bias="neutral", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="neutral", confidence=0.5, thesis="sent"),
    ]
    decision = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        reports,
        _debate("neutral", 0.5),
        _risk(),
        "ranging",
        has_position=True,
        position_side="short",
        venue_min_size_pct=0.06,
    )
    assert decision is not None
    assert decision.action == "reduce"
    assert decision.position_size > 0.0


# ------------------------------------------------- live-only injection seam


class _FakeExchange:
    def market_filters(self, symbol):
        return {"min_qty": "0.01", "step_size": "0.01", "min_notional": "5"}

    def amount_to_precision(self, symbol, amount):
        return (amount / Decimal("0.01")).to_integral_value(rounding=ROUND_FLOOR) * Decimal("0.01")


class _FakeRepository:
    def load_risk_state(self):
        return {"equity_usdt": "120.0"}


class _FakePipeline:
    exchange = _FakeExchange()


class _FakeApp:
    def __init__(self, mode):
        self.mode = mode
        self.pipeline = _FakePipeline()
        self.repository = _FakeRepository()


def test_resolve_venue_min_size_pct_live_only() -> None:
    floor = resolve_venue_min_size_pct(_FakeApp("live"), "SOL/USDT", Decimal("75.86"))
    assert floor is not None
    assert floor == pytest.approx(0.0443, abs=1e-5)


@pytest.mark.parametrize("mode", ["paper", "testnet", "demo", "dry_run"])
def test_resolve_venue_min_size_pct_skips_non_live(mode) -> None:
    assert resolve_venue_min_size_pct(_FakeApp(mode), "SOL/USDT", Decimal("75.86")) is None


def test_resolve_venue_min_size_pct_missing_equity_returns_none() -> None:
    app = _FakeApp("live")
    app.repository = SimpleNamespace(load_risk_state=lambda: None)
    assert resolve_venue_min_size_pct(app, "SOL/USDT", Decimal("75.86")) is None


def test_resolve_venue_min_size_pct_missing_exchange_returns_none() -> None:
    app = _FakeApp("live")
    app.pipeline.exchange = SimpleNamespace()
    assert resolve_venue_min_size_pct(app, "SOL/USDT", Decimal("75.86")) is None


def test_resolve_floor_uses_app_repository_not_pipeline() -> None:
    """Regression (P1): ExecutionPipeline exposes exchange but no repository;
    the Repository lives on the SigForgeApp. The floor must resolve from
    app.repository so the live path actually applies it."""

    pipeline = SimpleNamespace(exchange=_FakeExchange())
    app = SimpleNamespace(
        mode="live",
        pipeline=pipeline,
        repository=_FakeRepository(),
    )
    floor = resolve_venue_min_size_pct(app, "SOL/USDT", Decimal("75.58"))
    assert floor is not None
    # ceil(5.0/(0.01*75.58))*0.01*75.58/120 = 0.044088... -> ceil to 4dp
    assert floor == pytest.approx(0.0441, abs=1e-5)


def test_resolve_floor_none_without_app_repository() -> None:
    pipeline = SimpleNamespace(exchange=_FakeExchange())
    app = SimpleNamespace(mode="live", pipeline=pipeline, repository=None)
    assert resolve_venue_min_size_pct(app, "SOL/USDT", Decimal("75.58")) is None


# ------------------------------------------------ run_council wiring (seam)


class _RecorderDecision:
    def __init__(self):
        self.received = []

    async def analyze(self, *args, **kwargs):
        self.received.append(kwargs.get("venue_min_size_pct"))
        return {"decision": None}, None


class _WiringApp(_FakeApp):
    def __init__(self, mode):
        super().__init__(mode)
        self.decision = _RecorderDecision()


async def _call_run_council(app, close):
    snapshot = MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=[
            OHLCVBar(
                timestamp=0,
                open=close,
                high=close,
                low=close,
                close=close,
                volume=1.0,
            )
        ],
    )
    return await run_council(
        app, "SOL/USDT", snapshot, None, None, None, trace_id="t"
    )


def test_run_council_injects_floor_in_live() -> None:
    app = _WiringApp("live")
    asyncio.run(_call_run_council(app, Decimal("75.86")))
    assert app.decision.received == [pytest.approx(0.0443, abs=1e-5)]


def test_run_council_skips_floor_in_paper() -> None:
    app = _WiringApp("paper")
    asyncio.run(_call_run_council(app, Decimal("75.86")))
    assert app.decision.received == [None]
