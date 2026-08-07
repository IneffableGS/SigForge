"""WP-06 D5: approval timeout alignment across profiles (config-only).

WP-03 approved a unified ``approval_timeout_sec = 600``. This test guards the
config value in both shipped profiles and the runtime default, and asserts the
WP-03 ``expires_at`` semantics (min(valid_until, created_at + timeout)) are
unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.core.config.center import ConfigCenter
from sigforge.layer5_execution.risk.limits import load_risk_limits
from sigforge.layer5_execution.store import ExecutionStore


def test_default_profile_approval_timeout_600() -> None:
    limits = load_risk_limits(ConfigCenter("config"))
    assert limits.approval_timeout_sec == 600


def test_soak_testnet_profile_approval_timeout_600() -> None:
    limits = load_risk_limits(ConfigCenter("config/soak_testnet"))
    assert limits.approval_timeout_sec == 600


def test_execution_store_runtime_default_600(tmp_path) -> None:
    from sigforge.persistence.repository import Repository

    store = ExecutionStore(Repository(tmp_path / "qf.db"))
    assert store.approval_timeout_sec == 600


def test_expires_at_uses_min_of_valid_until_and_timeout(tmp_path) -> None:
    """WP-03 semantics: expires_at = min(valid_until, created_at + timeout)."""
    from sigforge.contracts.execution import PendingApproval
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.persistence.repository import Repository

    now = datetime.now(timezone.utc)
    intent = TradeIntent(
        intent_id="wp06-expiry",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=0.05),
        exit=ExitSpec(stop_loss_pct=0.02, take_profit_pct=0.06),
        valid_until=now + timedelta(seconds=300),  # stricter than 600s timeout
        agent_votes={},
        dissent=[],
        thesis_summary="wp06",
    )
    approval = PendingApproval(
        approval_id="appr-wp06",
        intent=intent,
        created_at=now,
    )
    store = ExecutionStore(Repository(tmp_path / "qf.db"))
    expires_at = store._expires_at(approval)  # noqa: SLF001
    expected = now + timedelta(seconds=300)
    parsed = datetime.fromisoformat(expires_at)
    assert abs((parsed - expected).total_seconds()) < 2.0
