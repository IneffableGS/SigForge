"""HG-BM contract invariants: scope, authorization, frozen constants."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts.bootstrap_measurement import (
    ATTEMPT_CAP,
    AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT,
    AUTHORIZATION_STATUS_ACTIVE,
    AUTHORIZATION_STATUS_EXPIRED,
    AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE,
    AUTHORIZATION_STATUS_REVOKED,
    AUTOMATIC_LOOP_PERMITTED,
    MAXIMUM_CONCURRENT_MEASUREMENT,
    MAXIMUM_OPEN_MEASUREMENT,
    VALID_SAMPLE_TARGET,
    MeasurementAuthorization,
    MeasurementScope,
    assert_governance_constants,
)

NOW = datetime(2026, 9, 20, 12, 0, 0, tzinfo=timezone.utc)


def _scope(**overrides) -> MeasurementScope:
    base = {
        "maximum_notional": Decimal("25"),
        "maximum_capital": Decimal("500"),
        "window_start": "2026-09-20T00:00:00Z",
        "window_end": "2026-09-21T00:00:00Z",
        "symbol_allowlist": ("BTC/USDT",),
    }
    base.update(overrides)
    return MeasurementScope(**base)


def _authorization(**overrides) -> MeasurementAuthorization:
    base = {
        "authorization_id": "auth-1",
        "authorizing_human": "human-operator",
        "issued_at": "2026-09-20T00:00:00Z",
        "expires_at": "2026-09-21T00:00:00Z",
        "scope": _scope(),
        "measurement_procedure_identity": "proc-v1",
    }
    base.update(overrides)
    return MeasurementAuthorization(**base)


def test_governance_constants_are_frozen() -> None:
    assert VALID_SAMPLE_TARGET == 50
    assert ATTEMPT_CAP == 60
    assert MAXIMUM_CONCURRENT_MEASUREMENT == 1
    assert MAXIMUM_OPEN_MEASUREMENT == 1
    assert AUTOMATIC_LOOP_PERMITTED is False
    assert_governance_constants()


@pytest.mark.parametrize(
    "field",
    ["maximum_notional", "maximum_capital", "window_start", "window_end", "symbol_allowlist"],
)
def test_scope_fields_are_required_no_unbounded_default(field: str) -> None:
    with pytest.raises(ValidationError):
        _scope(**{field: None})


def test_scope_window_order_is_enforced() -> None:
    with pytest.raises(ValidationError):
        _scope(window_start="2026-09-21T00:00:00Z", window_end="2026-09-20T00:00:00Z")


def test_authorization_rejects_raised_governance_constants() -> None:
    with pytest.raises(ValidationError):
        _authorization(valid_sample_target=100)
    with pytest.raises(ValidationError):
        _authorization(attempt_cap=1000)
    with pytest.raises(ValidationError):
        _authorization(maximum_open_measurement=2)


def test_authorization_kind_and_purpose_are_fail_closed() -> None:
    assert _authorization().authority_kind == AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT
    with pytest.raises(ValidationError):
        _authorization(authority_kind="PRODUCTION_STRATEGY")
    with pytest.raises(ValidationError):
        _authorization(purpose="TRADING")


def test_authorization_status_transitions() -> None:
    authorization = _authorization()
    assert authorization.status(NOW) == AUTHORIZATION_STATUS_ACTIVE
    assert (
        authorization.status(NOW - timedelta(days=1))
        == AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE
    )
    assert authorization.status(NOW + timedelta(days=2)) == AUTHORIZATION_STATUS_EXPIRED
    revoked = _authorization(revoked_at="2026-09-20T06:00:00Z")
    assert revoked.status(NOW) == AUTHORIZATION_STATUS_REVOKED


def test_authorization_fingerprint_is_deterministic_and_scope_sensitive() -> None:
    first = _authorization()
    second = _authorization()
    assert first.authorization_fingerprint == second.authorization_fingerprint
    other = _authorization(scope=_scope(maximum_notional=Decimal("30")))
    assert other.authorization_fingerprint != first.authorization_fingerprint


def test_authorization_symbol_and_window_membership() -> None:
    authorization = _authorization()
    assert authorization.allows_symbol("BTC/USDT") is True
    assert authorization.allows_symbol("SOL/USDT") is False
    assert authorization.window_contains(NOW) is True
    assert authorization.window_contains(NOW + timedelta(days=3)) is False
