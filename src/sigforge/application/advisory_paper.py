"""Application-layer construction of the research-advisory paper harness.

The control plane (``cli``) must not import the execution plane
(``layer5_execution``) directly — that is an enforced architecture boundary.
The construction of the paper ``ExecutionPipeline`` therefore lives here, in
the application layer, and the CLI only parses arguments, calls this builder
and prints results.

Behaviour is unchanged: this is the same harness the advisory CLI and the
paper end-to-end test have always used (FakeExchange, paper mode,
``live_trading=False``, HITL approval policy, no auto-confirm). It performs no
order placement and no real-trading enablement.
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.core.config.settings import SigForgeSettings, load_sigforge_settings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository

DEFAULT_CONFIG_DIR = "config/pilot"


def build_advisory_paper_pipeline(
    *,
    config_dir: str | Path = DEFAULT_CONFIG_DIR,
    data_dir: str | Path | None = None,
    settings: SigForgeSettings | None = None,
    risk_limits: RiskLimits | None = None,
) -> tuple[ExecutionPipeline, FakeExchange]:
    """Build the paper ExecutionPipeline used by the advisory harness.

    ``risk_limits`` is an optional simulation-scoped override (fixtures only);
    omitting it keeps the original advisory limits exactly as before.
    """
    resolved_data_dir = Path(
        data_dir
        if data_dir is not None
        else os.environ.get("SIGFORGE_DATA_DIR", "data")
    )
    resolved_settings = settings or load_sigforge_settings(config_dir)
    exchange = FakeExchange(
        balance=Decimal("200"),
        prices={"BTCUSDT": Decimal("100000")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(resolved_data_dir / "sigforge.db")
    limits = risk_limits or RiskLimits(
        max_position_pct=Decimal("0.10"),
        max_risk_per_trade_pct=Decimal("0.02"),
        max_daily_loss_pct=Decimal("0.03"),
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=Decimal("0.005"),
        max_leverage=1,
        liquidation_buffer_pct=Decimal("0.2"),
    )
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        limits,
        audit_dir=resolved_data_dir / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=resolved_data_dir,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        capital_thin_limits_v0=bool(
            resolved_settings.execution.capital_thin_limits_v0
        ),
        capital_thin_limits=getattr(resolved_settings, "capital_thin_limits", None),
        trading_context=TradingContext(
            mode=TradingMode.PAPER,
            venue="fake",
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile="advisory",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=Decimal("100"), max_usdt=Decimal("200")
            ),
            allow_real_order=False,
        ),
    )
    return pipeline, exchange
