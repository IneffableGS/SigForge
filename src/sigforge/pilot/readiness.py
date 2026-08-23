"""P0: PilotReadinessGate - composes EXISTING execution-safety capabilities.

Readiness NEVER equals trading authorization: ``trading_authorized`` is always
False and real phases additionally require runtime truth evidence that is not
produced by this gate. This module never imports small_live_readiness,
first_order_authorization or the registry domain.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.pilot.context import PilotConfig, PilotPhase


@dataclass(frozen=True)
class PilotReadinessCheck:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class PilotReadinessReport:
    phase: PilotPhase
    passed: bool
    checks: tuple[PilotReadinessCheck, ...]
    trading_authorized: bool = False
    runtime_truth_verified: bool = False

    @property
    def authorized(self) -> bool:
        """Readiness is never authorization; always False."""
        return self.trading_authorized

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase.value,
            "passed": self.passed,
            "trading_authorized": self.trading_authorized,
            "runtime_truth_verified": self.runtime_truth_verified,
            "checks": [c.__dict__ for c in self.checks],
        }


def _check(name: str, ok: bool, detail: str) -> PilotReadinessCheck:
    return PilotReadinessCheck(name=name, ok=bool(ok), detail=detail)


_DEMO_CREDENTIAL_SOURCES = ("BINANCE_DEMO_API_KEY", "BINANCE_DEMO_API_SECRET")
_MAINNET_CREDENTIAL_SOURCES = (
    "BINANCE_MAINNET_API_KEY",
    "BINANCE_MAINNET_API_SECRET",
)

_REAL_PHASES = frozenset(
    {
        PilotPhase.P2_DEMO,
        PilotPhase.P3_MAINNET_50,
        PilotPhase.P4_MAINNET_200,
    }
)


def _credential_source_present(sources: tuple[str, ...]) -> tuple[bool, str]:
    missing = [s for s in sources if s not in os.environ]
    if missing:
        return False, "missing env source(s): " + ", ".join(missing)
    return True, "credential source(s) present (values never read/logged)"


def _pilot_data_isolated(data_dir: str | Path, root: str | Path) -> tuple[bool, str]:
    """Pilot-specific isolation: never canonical data/, never soak_testnet.

    Existing ``data_isolation.data_dir_is_isolated`` hard-codes the
    ``small_live`` name for dirs under ``data/``; the pilot uses its own
    namespace (``data/pilot``) with the same fail-closed intent.
    """
    data = Path(data_dir).resolve()
    root = Path(root).resolve()
    canonical = (root / "data").resolve()
    soak = (root / "data" / "soak_testnet").resolve()
    if data == canonical:
        return False, "data_dir must not be the canonical data/ dir"
    if data == soak or soak in data.parents:
        return False, "data_dir must not be under data/soak_testnet"
    if canonical in data.parents and data.name != "pilot":
        return False, "data_dir under data/ must be data/pilot"
    return True, "data_dir isolated (pilot namespace)"


pilot_data_isolated = _pilot_data_isolated


def _risk_yaml_valid(config_dir: str | Path) -> tuple[bool, str]:
    try:
        from sigforge.core.config.center import ConfigCenter

        raw = ConfigCenter(str(config_dir)).load("sigforge_risk")
    except Exception as exc:  # noqa: BLE001 - fail-closed
        return False, f"risk yaml load failed: {exc}"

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
        return False, "max_daily_loss_pct must be finite and > 0"
    if not _finite_positive("max_drawdown_pct"):
        return False, "max_drawdown_pct must be finite and > 0"
    if not _finite_positive("max_position_pct"):
        return False, "max_position_pct must be finite and > 0"
    return True, "risk yaml limits valid"


risk_yaml_valid = _risk_yaml_valid


class PilotReadinessGate:
    """Offline/online composition of existing execution safety capabilities."""

    def __init__(self, config_dir: str | Path, data_dir: str | Path) -> None:
        self._config_dir = Path(config_dir)
        self._data_dir = Path(data_dir)
        self._root = self._config_dir.resolve().parents[1]

    def evaluate(
        self,
        config: PilotConfig,
        *,
        settings: Any = None,
        runtime: Any = None,
        runtime_truth: dict[str, Any] | None = None,
        excluding_approval_id: str | None = None,
    ) -> PilotReadinessReport:
        checks: list[PilotReadinessCheck] = []
        if settings is None:
            try:
                from sigforge.core.config.settings import load_sigforge_settings

                settings = load_sigforge_settings(self._config_dir)
            except Exception as exc:  # noqa: BLE001
                checks.append(
                    _check("config_load", False, f"settings load failed: {exc}")
                )
                return PilotReadinessReport(
                    phase=config.phase,
                    passed=False,
                    checks=tuple(checks),
                )

        checks.append(_check("config_valid", True, "PilotConfig frozen"))
        symbols = list(getattr(settings, "symbols", None) or [])
        checks.append(
            _check(
                "symbol_allowlist",
                len(symbols) == 1 and symbols[0] == config.symbol,
                f"symbols={symbols!r} config.symbol={config.symbol!r}",
            )
        )
        checks.append(
            _check(
                "leverage_one",
                config.leverage == 1,
                f"leverage={config.leverage}",
            )
        )
        checks.append(
            _check(
                "notional_cap",
                float(config.notional_cap_usdt) > 0,
                f"cap={config.notional_cap_usdt}",
            )
        )

        exec_settings = getattr(settings, "execution", None)
        auto_confirm = list(getattr(exec_settings, "auto_confirm_modes", None) or [])
        checks.append(
            _check(
                "auto_confirm_modes",
                auto_confirm == [],
                f"auto_confirm_modes={auto_confirm!r}",
            )
        )

        alpha = getattr(settings, "alpha", None)
        force_open = None
        if alpha is not None and getattr(alpha, "ops_gate", None) is not None:
            force_open = alpha.ops_gate.force_open
        checks.append(
            _check(
                "force_open",
                force_open is False,
                f"alpha.ops_gate.force_open={force_open!r}",
            )
        )

        capital_min = float(getattr(settings, "live_capital_min_usdt", 0))
        capital_max = float(getattr(settings, "live_capital_max_usdt", 0))
        checks.append(
            _check(
                "capital_band",
                capital_min >= 100 and capital_max <= 200 and capital_min < capital_max,
                f"min={capital_min} max={capital_max}",
            )
        )

        risk_ok, risk_detail = _risk_yaml_valid(self._config_dir)
        checks.append(_check("risk_yaml", risk_ok, risk_detail))

        isolated, isolation_detail = _pilot_data_isolated(
            self._data_dir, self._root
        )
        checks.append(_check("data_isolation", isolated, isolation_detail))

        phase = config.phase
        real_phase = phase in _REAL_PHASES
        if real_phase:
            if phase == PilotPhase.P2_DEMO:
                cred_ok, cred_detail = _credential_source_present(
                    _DEMO_CREDENTIAL_SOURCES
                )
            else:
                cred_ok, cred_detail = _credential_source_present(
                    _MAINNET_CREDENTIAL_SOURCES
                )
            checks.append(_check("credential_boundary", cred_ok, cred_detail))

            obs = getattr(settings, "observability", None)
            watchdog_ok = bool(
                obs is not None
                and getattr(obs, "watchdog", None) is not None
                and obs.watchdog.enabled is True
            )
            checks.append(
                _check(
                    "watchdog_config",
                    watchdog_ok,
                    f"observability.watchdog.enabled={watchdog_ok!r}",
                )
            )

            if phase in {PilotPhase.P3_MAINNET_50, PilotPhase.P4_MAINNET_200}:
                checks.append(
                    self._live_preflight_check(settings, cred_ok)
                )
        else:
            checks.append(
                _check(
                    "credential_boundary",
                    True,
                    "not required for paper/architecture phases",
                )
            )
            checks.append(
                _check(
                    "watchdog_config",
                    True,
                    "not required for paper/architecture phases",
                )
            )

        runtime_truth_verified = bool(runtime_truth and runtime_truth.get("passed"))
        if real_phase:
            checks.append(
                _check(
                    "runtime_truth",
                    runtime_truth_verified,
                    (
                        "startup truth/reconciliation/venue readiness evidence "
                        "required (not produced by this gate)"
                        if not runtime_truth_verified
                        else "runtime truth evidence present"
                    ),
                )
            )
        else:
            checks.append(
                _check(
                    "runtime_truth",
                    True,
                    "not required for paper/architecture phases",
                )
            )

        if runtime is not None:
            checks.append(self._safety_state_check(runtime, real_phase))
            checks.append(
                self._hitl_pending_check(
                    runtime, real_phase, excluding_approval_id=excluding_approval_id
                )
            )

        return PilotReadinessReport(
            phase=phase,
            passed=all(c.ok for c in checks),
            checks=tuple(checks),
            trading_authorized=False,
            runtime_truth_verified=runtime_truth_verified,
        )

    def _live_preflight_check(self, settings: Any, cred_ok: bool) -> PilotReadinessCheck:
        """Reuse the existing mainnet live preflight gate (offline, no probe)."""
        if not cred_ok:
            return _check("live_preflight", False, "credentials missing")
        try:
            from sigforge.application.live_preflight import run_live_preflight
            from sigforge.core.config.binance_env import BinanceEnvironment

            result = run_live_preflight(
                config_dir=str(self._config_dir),
                data_dir=str(self._data_dir),
                environment=BinanceEnvironment.MAINNET,
            )
            return _check(
                "live_preflight",
                result.passed,
                "; ".join(
                    f"{c.name}={c.ok}"
                    for c in result.checks
                    if not c.ok
                )
                or "live_preflight offline PASS",
            )
        except Exception as exc:  # noqa: BLE001 - fail-closed
            return _check("live_preflight", False, f"live_preflight error: {exc}")

    def _safety_state_check(self, runtime: Any, real_phase: bool) -> PilotReadinessCheck:
        repository = getattr(runtime, "repository", None)
        if repository is None:
            return _check(
                "safety_state", not real_phase, "repository unavailable"
            )
        try:
            raw = repository.load_safety_state()
            if raw is None:
                return _check(
                    "safety_state",
                    not real_phase,
                    "safety state not persisted (paper soft ok)",
                )
            state = raw.get("state") if isinstance(raw, dict) else None
            return _check(
                "safety_state",
                state == "normal" or not real_phase,
                f"safety_state={state!r}",
            )
        except Exception as exc:  # noqa: BLE001
            return _check("safety_state", False, f"safety read error: {exc}")

    def _hitl_pending_check(
        self,
        runtime: Any,
        real_phase: bool,
        *,
        excluding_approval_id: str | None = None,
    ) -> PilotReadinessCheck:
        pipeline = getattr(runtime, "pipeline", None)
        approval_manager = getattr(pipeline, "approval_manager", None)
        if approval_manager is None:
            return _check("hitl_pending", not real_phase, "approval manager unavailable")
        try:
            pending = [
                a
                for a in approval_manager.list_pending()
                if a.approval_id != excluding_approval_id
            ]
            return _check(
                "hitl_pending",
                len(pending) == 0,
                f"pending_approvals={len(pending)}",
            )
        except Exception as exc:  # noqa: BLE001
            return _check("hitl_pending", False, f"pending read error: {exc}")
