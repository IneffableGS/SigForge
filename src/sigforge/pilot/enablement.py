"""Pilot enablement readiness - read-only 20+ item checklist (fail-closed).

Every item must PASS for ``ready=True``. Items that require runtime evidence
(credentials, execution truth/reconciliation, venue readiness) FAIL until a
human-managed enablement run provides that evidence. This module never reads
secret values (presence-only), never calls Binance APIs, and never modifies
the pilot software gate.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sigforge.pilot.context import PilotConfig


@dataclass(frozen=True)
class EnablementItem:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class P3EnablementEvidence:
    """Evidence a human enablement run must supply (no secrets)."""

    mainnet_credentials_present: bool = False
    runtime_truth: dict[str, Any] | None = None
    venue_readiness: dict[str, Any] | None = None


@dataclass(frozen=True)
class P3EnablementReport:
    ready: bool
    items: tuple[EnablementItem, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ready": self.ready,
            "items": [i.__dict__ for i in self.items],
        }


def _item(name: str, ok: bool, detail: str) -> EnablementItem:
    return EnablementItem(name=name, ok=bool(ok), detail=detail)


def _importable(module: str, attr: str | None = None) -> bool:
    try:
        mod = __import__(module, fromlist=[attr] if attr else None)
        if attr is not None:
            return hasattr(mod, attr)
        return True
    except Exception:  # noqa: BLE001
        return False


def _no_scheduler_in_pilot_package() -> tuple[bool, str]:
    root = Path(__file__).resolve().parent
    patterns = ("while True", "create_task", "asyncio.sleep", "schedule(")
    for path in root.rglob("*.py"):
        if path.name == "enablement.py":
            # The checker module itself contains the pattern literals.
            continue
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if any(p in stripped for p in patterns):
                return False, f"scheduler-like pattern in {path.name}: {stripped}"
    return True, "no scheduler in pilot package (manual CLI only)"


def evaluate_p3_enablement(
    *,
    config: PilotConfig,
    config_dir: str | Path = "config/pilot",
    data_dir: str | Path = "pilot_data",
    settings: Any = None,
    evidence: P3EnablementEvidence | None = None,
) -> P3EnablementReport:
    evidence = evidence or P3EnablementEvidence()
    items: list[EnablementItem] = []

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.pilot.readiness import pilot_data_isolated, risk_yaml_valid

    if settings is None:
        try:
            settings = load_sigforge_settings(config_dir)
        except Exception as exc:  # noqa: BLE001
            settings = None
            items.append(
                _item("config_validation", False, f"settings load failed: {exc}")
            )

    if settings is not None:
        exec_s = getattr(settings, "execution", None)
        alpha = getattr(settings, "alpha", None)
        obs = getattr(settings, "observability", None)

        items.append(
            _item(
                "config_validation",
                bool(
                    getattr(settings, "profile_role", None) == "trading"
                    and getattr(exec_s, "backend", None) == "native"
                ),
                (
                    f"profile_role={getattr(settings, 'profile_role', None)!r} "
                    f"backend={getattr(exec_s, 'backend', None)!r}"
                ),
            )
        )
        auto_confirm = list(getattr(exec_s, "auto_confirm_modes", None) or [])
        items.append(
            _item(
                "no_auto_confirm",
                auto_confirm == [],
                f"auto_confirm_modes={auto_confirm!r}",
            )
        )
        force_open = None
        if alpha is not None and getattr(alpha, "ops_gate", None) is not None:
            force_open = alpha.ops_gate.force_open
        items.append(
            _item(
                "force_open",
                force_open is False,
                f"alpha.ops_gate.force_open={force_open!r}",
            )
        )
        capital_min = float(getattr(settings, "live_capital_min_usdt", 0))
        capital_max = float(getattr(settings, "live_capital_max_usdt", 0))
        items.append(
            _item(
                "capital_cap",
                capital_min >= 100 and capital_max <= 200 and capital_min < capital_max,
                f"min={capital_min} max={capital_max}",
            )
        )
        symbols = list(getattr(settings, "symbols", None) or [])
        items.append(
            _item(
                "symbol_allowlist",
                len(symbols) == 1
                and symbols[0] == config.symbol
                and config.symbol in config.allowed_symbols,
                f"symbols={symbols!r}",
            )
        )
        watchdog = bool(
            obs is not None
            and getattr(obs, "watchdog", None) is not None
            and obs.watchdog.enabled is True
        )
        items.append(
            _item(
                "watchdog",
                watchdog,
                f"observability.watchdog.enabled={watchdog!r}",
            )
        )
        kill = bool(getattr(exec_s, "kill_switch_v0", False))
        items.append(
            _item(
                "kill_switch",
                kill,
                f"execution.kill_switch_v0={kill!r}",
            )
        )
        flatten = bool(
            getattr(exec_s, "emergency_gate_v0", False)
            and getattr(exec_s, "protector_stops_v0", False)
        )
        items.append(
            _item(
                "emergency_flatten",
                flatten,
                "emergency_gate_v0/protector_stops_v0 wiring",
            )
        )
        idem = bool(getattr(exec_s, "adapter_idempotency_v0", False))
        items.append(
            _item(
                "idempotency",
                idem
                and _importable(
                    "sigforge.layer5_execution.exchange.binance",
                    "IdempotencyCollisionError",
                ),
                f"adapter_idempotency_v0={idem!r}",
            )
        )
        fill_truth = bool(
            getattr(exec_s, "fill_immutable_v0", False)
            or getattr(exec_s, "oms_lifecycle_v0", False)
        )
        items.append(
            _item(
                "fill_truth",
                fill_truth,
                f"fill_immutable/oms_lifecycle={fill_truth!r}",
            )
        )
        protection = bool(getattr(exec_s, "protector_stops_v0", False))
        items.append(
            _item(
                "protection_order",
                protection,
                f"protector_stops_v0={protection!r}",
            )
        )
        reconciliation_cap = bool(getattr(exec_s, "submission_ledger_v0", False))
        recon_evidence = bool(
            evidence.runtime_truth
            and evidence.runtime_truth.get("passed")
            and evidence.runtime_truth.get("reconciliation_ok")
        )
        items.append(
            _item(
                "reconciliation",
                reconciliation_cap
                and _importable(
                    "sigforge.application.trading_runtime", "run_ledger_recovery"
                )
                and recon_evidence,
                (
                    "submission ledger wired; runtime reconciliation evidence "
                    "required"
                    if not recon_evidence
                    else "runtime reconciliation evidence present"
                ),
            )
        )
        truth_cap = bool(getattr(exec_s, "recovery_v0", False))
        truth_evidence = bool(
            evidence.runtime_truth and evidence.runtime_truth.get("passed")
        )
        items.append(
            _item(
                "execution_truth",
                truth_cap
                and _importable(
                    "sigforge.layer5_execution.truth.verified", "is_truth_verified"
                )
                and truth_evidence,
                (
                    "recovery/truth wiring present; runtime truth evidence required"
                    if not truth_evidence
                    else "runtime truth evidence present"
                ),
            )
        )
        hitl = bool(getattr(exec_s, "approval_expired_v0", False)) and auto_confirm == []
        items.append(
            _item(
                "hitl_mandatory",
                hitl,
                "live OPEN requires PendingApproval (approval_expired_v0 + no auto-confirm)",
            )
        )

    creds_present = (
        evidence.mainnet_credentials_present
        or (
            "BINANCE_MAINNET_API_KEY" in os.environ
            and "BINANCE_MAINNET_API_SECRET" in os.environ
        )
    )
    items.append(
        _item(
            "credential_boundary",
            creds_present,
            (
                "presence-only check; no secret values read"
                if creds_present
                else "BINANCE_MAINNET_API_KEY/SECRET env source missing"
            ),
        )
    )
    items.append(
        _item(
            "leverage_one",
            config.leverage == 1,
            f"leverage={config.leverage}",
        )
    )
    items.append(_item("no_scheduler", *_no_scheduler_in_pilot_package()))
    risk_ok, risk_detail = risk_yaml_valid(config_dir)
    items.append(_item("risk_validation", risk_ok, risk_detail))
    isolated, isolation_detail = pilot_data_isolated(
        data_dir, Path(config_dir).resolve().parents[1]
    )
    items.append(_item("data_isolation", isolated, isolation_detail))
    items.append(
        _item(
            "exit_authority",
            _importable(
                "sigforge.application.strategy_engine.exit_controller",
                "ExitController",
            )
            and _importable(
                "sigforge.application.strategy_engine.position_lifecycle",
                "ExitReason",
            ),
            "ExitController/PositionManager authority importable",
        )
    )
    items.append(
        _item(
            "tca_evidence_isolation",
            _importable(
                "sigforge.layer7_evolution.alpha.tca_record", "build_tca_record"
            )
            and _importable("sigforge.pilot.evidence", "PilotEvidenceStore"),
            "pilot evidence namespace + canonical TCA record",
        )
    )
    venue_ok = bool(evidence.venue_readiness and evidence.venue_readiness.get("ready"))
    items.append(
        _item(
            "venue_readiness",
            venue_ok,
            (
                "venue readiness evidence required"
                if not venue_ok
                else "venue readiness evidence present"
            ),
        )
    )

    return P3EnablementReport(
        ready=all(i.ok for i in items),
        items=tuple(items),
    )
