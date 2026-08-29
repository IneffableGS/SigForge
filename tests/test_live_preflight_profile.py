"""Production Hardening Task 6: live preflight target-profile coverage.

The live preflight gate must cover every target-profile invariant
(profile role / backend / safety flags / HITL / risk limits / capital band /
data isolation / credential isolation). This test pins that coverage matrix
and the additive ``target_profile_coverage`` check. No gate semantics change:
the new check is derived from checks that already exist.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.application.live_preflight import (
    LivePreflightResult,
    PreflightCheck,
    TARGET_PROFILE_INVARIANTS,
    _check_target_profile,
    preflight_coverage_matrix,
    run_live_preflight,
)

ROOT = Path(__file__).resolve().parents[1]


def _fake_provider():
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    return BinanceCredentialProvider(
        environ={
            "BINANCE_MAINNET_API_KEY": "preflight-key",
            "BINANCE_MAINNET_API_SECRET": "preflight-secret",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )


class _FakeExchange:
    def __init__(self, balance=None, error=None):
        self._balance = balance
        self._error = error

    def fetch_balance_usdt(self):
        if self._error is not None:
            raise self._error
        return self._balance or Decimal("0")


def _run(**kwargs):
    return run_live_preflight(
        config_dir=ROOT / "config" / "small_live",
        data_dir=ROOT / "data" / "small_live",
        credential_provider=_fake_provider(),
        **kwargs,
    )


def _result_with_names(names) -> LivePreflightResult:
    return LivePreflightResult(
        passed=True,
        checks=tuple(PreflightCheck(name=n, ok=True, detail="") for n in names),
    )


def _all_names(names) -> set[str]:
    return set(names) | {
        "profile_role",
        "execution_backend",
        "risk_rule_limits",
        "auto_confirm_modes",
        "capital_band",
        "data_dir_isolated",
        "credentials",
        "flag:kill_switch_v0",
    }


def test_preflight_covers_target_profile_invariants() -> None:
    """The live preflight result must expose every target-profile invariant."""
    result = _run(probe_exchange=_FakeExchange(balance=Decimal("150.0")))
    assert result.passed is True, [
        (c.name, c.detail) for c in result.checks if not c.ok
    ]
    names = {c.name for c in result.checks}
    for invariant, needle in TARGET_PROFILE_INVARIANTS:
        if needle == "flag:":
            assert any(n.startswith("flag:") for n in names), invariant
        else:
            assert needle in names, f"{invariant} missing ({needle!r})"
    coverage = preflight_coverage_matrix(result)
    assert all(coverage.values()), coverage
    # Additive gate check must be part of the run result.
    assert "target_profile_coverage" in names
    by_name = {c.name: c for c in result.checks}
    assert by_name["target_profile_coverage"].ok is True


def test_check_target_profile_detects_missing_invariant() -> None:
    """A result missing any invariant must fail the coverage check."""
    names = _all_names(set()) - {"capital_band"}
    check = _check_target_profile(_result_with_names(names))
    assert check.name == "target_profile_coverage"
    assert check.ok is False
    assert "capital_band" in check.detail


def test_check_target_profile_passes_when_all_covered() -> None:
    names = _all_names(set())
    check = _check_target_profile(_result_with_names(names))
    assert check.ok is True
    assert check.detail == "all target-profile invariants covered"


def test_coverage_matrix_flag_prefix_mapping() -> None:
    """flag:* invariants are matched by prefix, others by exact check name."""
    names = _all_names(set())
    coverage = preflight_coverage_matrix(_result_with_names(names))
    assert coverage["safety_flags"] is True
    assert coverage["profile_role"] is True
    missing = _result_with_names(names - {"capital_band"})
    coverage_missing = preflight_coverage_matrix(missing)
    assert coverage_missing["capital_band"] is False
    assert coverage_missing["safety_flags"] is True
