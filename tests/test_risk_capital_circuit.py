from decimal import Decimal

from sigforge.layer5_execution.risk.capital_guard import check_live_capital
from sigforge.layer5_execution.risk.circuit_breaker import CircuitBreaker


def test_circuit_breaker_halts_after_max_failures():
    cb = CircuitBreaker(max_api_failures=3)
    cb.record_api_failure("timeout")
    cb.record_api_failure("timeout")
    assert cb.trading_halted is False
    cb.record_api_failure("timeout")
    assert cb.trading_halted is True


def test_circuit_breaker_success_resets_count():
    cb = CircuitBreaker(max_api_failures=3)
    cb.record_api_failure("x")
    cb.record_api_success()
    assert cb.api_failure_count == 0


def test_circuit_breaker_manual_halt_and_reset():
    cb = CircuitBreaker()
    cb.halt("manual")
    assert cb.trading_halted is True
    cb.reset()
    assert cb.trading_halted is False
    assert cb.halt_reasons == []


def test_capital_guard_within_range_passes():
    result = check_live_capital(Decimal("300"), Decimal("100"), Decimal("500"))
    assert result.passed is True


def test_capital_guard_below_min_fails():
    result = check_live_capital(Decimal("50"), Decimal("100"), Decimal("500"))
    assert result.passed is False
    assert any("低于" in r for r in result.reasons)


def test_capital_guard_above_max_fails():
    result = check_live_capital(Decimal("900"), Decimal("100"), Decimal("500"))
    assert result.passed is False
    assert any("超过" in r for r in result.reasons)
