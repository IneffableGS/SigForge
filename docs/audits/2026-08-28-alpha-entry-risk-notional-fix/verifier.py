"""Independent verifier for the risk-budget notional carry-through fix.

Re-reads the adapter and OMS sizing contract and independently asserts:
1. strategy_decision_to_intent carries decision.notional_usdt into EntrySpec;
2. a None notional keeps legacy equity-pct semantics;
3. compute_order_amount uses the fixed notional when provided (OMS path),
   so risk-budget sizing is actually consumed, not dropped.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve()
EVIDENCE_DIR = ROOT.parent
REPO = EVIDENCE_DIR.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.application.strategy_engine.contract import (  # noqa: E402
    StrategyAction,
    StrategyDecision,
)
from sigforge.application.strategy_engine.intent_adapter import (  # noqa: E402
    strategy_decision_to_intent,
)
from sigforge.layer5_execution.oms import compute_order_amount  # noqa: E402


def _decision(notional: Decimal | None) -> StrategyDecision:
    return StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        expected_net_edge_bps=Decimal("25"),
        net_edge_ci_low_bps=Decimal("25"),
        confidence=Decimal("0.7"),
        horizon=6,
        stop_distance_bps=Decimal("200"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_bps=Decimal("600"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=notional,
        leverage=1,
        candidate_id="cand-1",
        evidence_id="ev-1",
        model_version="v1",
        feature_version="v1",
        regime="trending",
        expiry=datetime.now(timezone.utc) + timedelta(minutes=5),
        decision_reason="certified positive net edge",
    )


def main() -> int:
    problems: list[str] = []

    intent = strategy_decision_to_intent(_decision(Decimal("12.5")), symbol="BTC/USDT")
    if intent is None or intent.entry is None:
        problems.append("intent/entry missing")
    elif intent.entry.notional_usdt != Decimal("12.5"):
        problems.append(f"notional not carried: {intent.entry.notional_usdt}")
    elif intent.entry.type != "market" or intent.entry.price is not None:
        problems.append("entry semantics regressed (must be market, price=None)")

    intent_none = strategy_decision_to_intent(_decision(None), symbol="BTC/USDT")
    if intent_none is None or intent_none.entry is None or intent_none.entry.notional_usdt is not None:
        problems.append("None notional must stay None (legacy equity-pct preserved)")

    # OMS sizing: fixed notional must dominate size_pct_equity when provided.
    amount_notional = compute_order_amount(
        Decimal("1000"), Decimal("0.05"), Decimal("100"), 1, notional_usdt=Decimal("12.5")
    )
    amount_equity = compute_order_amount(
        Decimal("1000"), Decimal("0.05"), Decimal("100"), 1, notional_usdt=None
    )
    if abs(amount_notional - Decimal("0.125")) > Decimal("1e-9"):
        problems.append(f"notional sizing wrong: {amount_notional}")
    if abs(amount_equity - Decimal("0.5")) > Decimal("1e-9"):
        problems.append(f"equity-pct sizing changed: {amount_equity}")

    report = {
        "harness": str(Path(__file__).relative_to(REPO)),
        "notional_carried": intent.entry.notional_usdt == Decimal("12.5") if intent and intent.entry else False,
        "legacy_none_preserved": intent_none is not None and intent_none.entry is not None and intent_none.entry.notional_usdt is None,
        "oms_notional_amount": str(amount_notional),
        "oms_equity_amount": str(amount_equity),
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    (EVIDENCE_DIR / "verify_report.json").write_text(
        __import__("json").dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(__import__("json").dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
