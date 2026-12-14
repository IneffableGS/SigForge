"""Live-path preflight gate (Production Hardening Phase 3).

Read-only, fail-closed validation run BEFORE any live execution path:
  * config-level invariants (profile / backend / safety flags / HITL /
    capital band / symbol set / data isolation);
  * environment / credential consistency (mainnet only, no cross-env fallback);
  * optional read-only venue probe (fetch_balance_usdt) when explicitly requested.

Never submits orders and never mutates trading state.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    BinanceEnvironmentProfile,
)
from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

REQUIRED_SAFETY_FLAGS: tuple[tuple[str, str], ...] = (
    ("mode_runtime_v0", "mode runtime"),
    ("oms_lifecycle_v0", "OMS lifecycle"),
    ("execution_quote_v0", "execution quote"),
    ("risk_guard_v0", "risk guard"),
    ("fill_immutable_v0", "immutable fills"),
    ("outcome_lifecycle_v0", "outcome lifecycle"),
    ("approval_expired_v0", "approval expiry"),
    ("kill_switch_v0", "kill switch"),
    ("adapter_idempotency_v0", "adapter idempotency"),
    ("recovery_v0", "startup recovery"),
    ("submission_ledger_v0", "submission ledger"),
    ("native_alpha_projection_v0", "native alpha projection"),
    ("emergency_gate_v0", "emergency gate"),
    ("ops_gate_phases_v0", "ops gate phases"),
    ("capital_thin_limits_v0", "thin capital limits"),
    ("risk_rules_v0", "risk rule engine"),
    ("risk_halting_v0", "auto risk halting"),
    ("protector_stops_v0", "protective stop escalation"),
)

# Single-asset live MVP: exactly one symbol from this allowlist.
ALLOWED_LIVE_SYMBOLS: frozenset[str] = frozenset({"BTC/USDT", "SOL/USDT"})

# Target-profile invariant coverage: the live preflight must cover these
# categories for the target trading profile. Additive (no new semantics).
TARGET_PROFILE_INVARIANTS: tuple[tuple[str, str], ...] = (
    ("profile_role", "profile_role"),
    ("execution_backend", "execution_backend"),
    ("safety_flags", "flag:"),
    ("risk_rule_limits", "risk_rule_limits"),
    ("auto_confirm", "auto_confirm_modes"),
    ("capital_band", "capital_band"),
    ("data_isolation", "data_dir_isolated"),
    ("credential_isolation", "credentials"),
)


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class LivePreflightResult:
    passed: bool
    checks: tuple[PreflightCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": [c.to_dict() for c in self.checks],
        }


def _check(name: str, ok: bool, detail: str) -> PreflightCheck:
    return PreflightCheck(name=name, ok=bool(ok), detail=detail)


def preflight_coverage_matrix(result: LivePreflightResult) -> dict[str, bool]:
    """Map target-profile invariants to their presence in the result checks."""
    names = {c.name for c in result.checks}
    coverage: dict[str, bool] = {}
    for invariant, needle in TARGET_PROFILE_INVARIANTS:
        if needle == "flag:":
            coverage[invariant] = any(n.startswith("flag:") for n in names)
        else:
            coverage[invariant] = needle in names
    return coverage


def _check_target_profile(result: LivePreflightResult) -> PreflightCheck:
    """Target-profile coverage gate: every required invariant must be present."""
    coverage = preflight_coverage_matrix(result)
    missing = [k for k, v in coverage.items() if not v]
    return _check(
        "target_profile_coverage",
        not missing,
        "; ".join(missing) or "all target-profile invariants covered",
    )


def _check_isolation_config(
    settings,
    *,
    data_dir: str | Path,
    root: str | Path,
) -> PreflightCheck:
    """Fail when an isolated live runtime could still write CWD-relative
    provider caches/traces outside data_dir (approved design §4/§5)."""
    from sigforge.application.data_isolation import data_dir_is_isolated

    isolated, _ = data_dir_is_isolated(data_dir, root)
    if not isolated:
        return _check(
            "isolation_config",
            True,
            "data_dir not isolated; isolation-config gate not applicable",
        )

    problems: list[str] = []
    dp = settings.data_providers
    if dp.santiment.enabled:
        problems.append(
            "data_providers.santiment.enabled must be false "
            "(writes data/santiment CWD-relative)"
        )
    if dp.derivatives_extra_enabled:
        problems.append(
            "data_providers.derivatives_extra_enabled must be false "
            "(writes etf_flow/ + liquidation_rollup.db CWD-relative)"
        )
    at = getattr(settings.observability, "analysis_trace", None)
    if at is not None and at.enabled:
        problems.append(
            "observability.analysis_trace.enabled must be false "
            "(writes data/traces CWD-relative)"
        )
    return _check(
        "isolation_config",
        not problems,
        "; ".join(problems) or "no CWD-relative provider leakage",
    )


def _check_risk_rule_limits(config_dir: str | Path) -> PreflightCheck:
    """Live gate: the Risk Rule Engine thresholds must be present, finite and
    positive in the profile's ``sigforge_risk.yaml`` (single source of truth).
    ``capital_thin_limits`` is NOT interpreted as the daily-loss threshold."""

    problems: list[str] = []
    try:
        from sigforge.core.config.center import ConfigCenter

        raw = ConfigCenter(str(config_dir)).load("sigforge_risk")
    except Exception as exc:  # noqa: BLE001 - fail-closed on unreadable limits
        return _check(
            "risk_rule_limits",
            False,
            f"risk yaml load failed for {config_dir!r}: {exc}",
        )

    def _finite_positive(key: str) -> bool:
        value = raw.get(key)
        if value is None or isinstance(value, bool):
            return False
        try:
            number = float(value)
        except (TypeError, ValueError):
            return False
        return math.isfinite(number) and number > 0

    if not _finite_positive("max_daily_loss_pct"):
        problems.append("max_daily_loss_pct must be finite and > 0")
    if not _finite_positive("max_drawdown_pct"):
        problems.append("max_drawdown_pct must be finite and > 0")
    return _check(
        "risk_rule_limits",
        not problems,
        "; ".join(problems) or "risk yaml limits valid",
    )


def run_live_preflight(
    *,
    config_dir: str | Path,
    data_dir: str | Path,
    environment: Any = BinanceEnvironment.MAINNET,
    credential_provider: Any = None,
    confirm_live: bool | None = None,
    probe_exchange: Any = None,
    preauth_mandate: Any = None,
    preauth_store: Any = None,
) -> LivePreflightResult:
    """Run the full live-path gate. Pass only when every check passes."""

    checks: list[PreflightCheck] = []

    try:
        settings = load_sigforge_settings(config_dir)
    except Exception as exc:  # noqa: BLE001
        checks.append(
            _check("config_load", False, f"{config_dir!r}: {exc}")
        )
        return LivePreflightResult(passed=False, checks=tuple(checks))

    checks.append(
        _check(
            "profile_role",
            settings.profile_role == "trading",
            f"profile_role={settings.profile_role!r}",
        )
    )
    checks.append(
        _check(
            "execution_backend",
            settings.execution.backend == "native",
            f"backend={settings.execution.backend!r}",
        )
    )
    for flag, label in REQUIRED_SAFETY_FLAGS:
        value = getattr(settings.execution, flag, None)
        checks.append(_check(f"flag:{flag}", value is True, f"{label}={value!r}"))
    checks.append(_check_risk_rule_limits(config_dir))
    checks.append(
        _check(
            "auto_confirm_modes",
            settings.execution.auto_confirm_modes == [],
            f"auto_confirm_modes={settings.execution.auto_confirm_modes!r}",
        )
    )
    force_open = (
        settings.alpha.ops_gate.force_open
        if settings.alpha and settings.alpha.ops_gate
        else None
    )
    checks.append(
        _check(
            "force_open",
            force_open is False,
            f"alpha.ops_gate.force_open={force_open!r}",
        )
    )
    checks.append(
        _check(
            "symbols",
            len(settings.symbols) == 1
            and settings.symbols[0] in ALLOWED_LIVE_SYMBOLS,
            f"symbols={list(settings.symbols)!r}",
        )
    )
    capital_ok = (
        settings.live_capital_min_usdt >= 100
        and settings.live_capital_max_usdt <= 200
        and settings.live_capital_min_usdt < settings.live_capital_max_usdt
    )
    checks.append(
        _check(
            "capital_band",
            capital_ok,
            (
                f"min={settings.live_capital_min_usdt} "
                f"max={settings.live_capital_max_usdt}"
            ),
        )
    )

    from sigforge.application.data_isolation import data_dir_is_isolated

    isolated, reason = data_dir_is_isolated(data_dir, Path(__file__).resolve().parents[3])
    checks.append(_check("data_dir_isolated", isolated, reason))
    checks.append(
        _check_isolation_config(
            settings,
            data_dir=data_dir,
            root=Path(__file__).resolve().parents[3],
        )
    )

    if confirm_live is not None:
        checks.append(
            _check(
                "live_confirmation",
                bool(confirm_live),
                f"confirm_live={bool(confirm_live)!r}",
            )
        )

    env_ok = False
    env_detail = "environment resolution skipped"
    try:
        from sigforge.application.factory import resolve_environment_credentials

        env, resolved = resolve_environment_credentials(
            environment,
            None,
            confirm_live=True,
            credential_provider=credential_provider,
        )
        profile = BinanceEnvironmentProfile.for_environment(resolved)
        env_ok = bool(
            isinstance(env, EnvSettings)
            and env.is_configured
            and resolved == BinanceEnvironment.MAINNET
        )
        env_detail = (
            f"environment={resolved.value!r} endpoint={profile.endpoint} "
            f"credential_source={profile.api_key_source} "
            f"configured={bool(env and env.is_configured)}"
        )
    except Exception as exc:  # noqa: BLE001 - fail-closed: missing/mismatched creds
        env_detail = f"{type(exc).__name__}: {exc}"
    checks.append(_check("credentials", env_ok, env_detail))

    if probe_exchange is not None:
        try:
            balance = probe_exchange.fetch_balance_usdt()
            probe_ok = isinstance(balance, Decimal)
            probe_detail = (
                "read-only balance probe succeeded"
                if probe_ok
                else f"unexpected probe result type: {type(balance)!r}"
            )
        except Exception as exc:  # noqa: BLE001 - probe failure is a gate failure
            probe_ok = False
            probe_detail = f"balance probe failed: {exc}"
        checks.append(_check("venue_probe", probe_ok, probe_detail))

    if preauth_mandate is not None:
        from sigforge.application.autonomous_preauth import (
            validate_mandate_for_live_preflight,
        )

        env_val = (
            environment.value
            if isinstance(environment, BinanceEnvironment)
            else str(environment)
        )
        mandate_ok, mandate_detail = validate_mandate_for_live_preflight(
            preauth_mandate,
            environment_value=env_val,
            symbols=list(settings.symbols),
            live_capital_max_usdt=float(settings.live_capital_max_usdt),
            store=preauth_store,
        )
        checks.append(_check("preauth_mandate", mandate_ok, mandate_detail))

    # Additive target-profile coverage gate: derived only from checks already
    # present above, so it never changes the outcome of a complete preflight.
    checks.append(
        _check_target_profile(
            LivePreflightResult(passed=True, checks=tuple(checks))
        )
    )

    return LivePreflightResult(
        passed=all(c.ok for c in checks),
        checks=tuple(checks),
    )


def render_preflight(result: LivePreflightResult) -> list[str]:
    lines = [
        "LIVE PREFLIGHT GATE",
        f"VERDICT: {'PASS' if result.passed else 'FAIL'}",
    ]
    for c in result.checks:
        lines.append(f"  [{'OK' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return lines
