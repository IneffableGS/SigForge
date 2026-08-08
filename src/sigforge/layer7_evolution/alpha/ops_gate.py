from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sigforge.core.config.settings import AlphaSettings, OpsGateSettings
from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.sample_progress import build_live_sample_progress
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.signal_store import SignalStore


OpsCheckStatus = Literal["pass", "fail", "inconclusive", "skipped"]
OpsGateVerdict = Literal["go", "no_go", "disabled"]
_OPEN_LIKE_INTENTS = {
    "open",
    "open_long",
    "open_short",
    "add",
    "add_position",
    "increase",
    "enter",
    "reverse",
}


@dataclass
class OpsCheck:
    key: str
    status: OpsCheckStatus
    value: float | int | str | None
    threshold: float | int | str | None
    message: str = ""


@dataclass
class OpsGateResult:
    verdict: OpsGateVerdict
    checks: list[OpsCheck]
    reason: str
    live_count: int = 0
    total_count: int = 0
    valid_ratio: float = 1.0
    soak_days: float | None = None
    p50_gap_bps: float | None = None
    excess_mean_bps: float | None = None


def render_ops_gate_feishu(result: OpsGateResult) -> str:
    lines = [
        f"Live Alpha Ops Gate: {result.verdict.upper()}",
        f"Reason: {result.reason}",
    ]
    metrics: list[str] = [f"live_count={result.live_count}"]
    if result.soak_days is not None:
        metrics.append(f"soak_days={result.soak_days:.1f}")
    if result.p50_gap_bps is not None:
        metrics.append(f"p50_gap_bps={result.p50_gap_bps:.2f}")
    if result.excess_mean_bps is not None:
        metrics.append(f"excess_mean_bps={result.excess_mean_bps:.2f}")
    if metrics:
        lines.append("Metrics: " + " | ".join(metrics))
    if result.checks:
        lines.append("Checks:")
        for check in result.checks:
            detail = f"- {check.key}: {check.status}"
            if check.value is not None or check.threshold is not None:
                detail += f" value={check.value} threshold={check.threshold}"
            if check.message:
                detail += f" ({check.message})"
            lines.append(detail)
    return "\n".join(lines)


def render_ops_gate_phased_feishu(result: "OpsGatePhasedResult") -> str:
    lines = [
        f"Live Alpha Ops Gate (phased): {result.verdict.upper()}",
        f"Reason: {result.reason}",
        f"Phase 1: {result.phase1.verdict.upper()} — {result.phase1.reason}",
        f"Phase 2: {result.phase2.verdict.upper()} — {result.phase2.reason}",
    ]
    return "\n".join(lines)


def capital_thin_limits_configured(
    *,
    capital_thin_limits_v0: bool,
    live_capital_max_usdt: float,
) -> bool:
    if not capital_thin_limits_v0:
        return True
    return live_capital_max_usdt > 0


def should_soft_block_open(
    *,
    mode: str,
    intent_type,
    result: OpsGateResult,
    settings: OpsGateSettings,
    emergency_active: bool = False,
) -> tuple[bool, str]:
    """Return (block, reason).

    C4 rules:
    - emergency_active=True  => block OPEN on live/testnet (never starve recovery)
    - mode="live" + no_go    => block OPEN
    - mode="testnet" + no_go => NOT blocked (testnet soak must continue)
    - force_open             => bypass soft-block (ops override)
    """
    intent_value = getattr(intent_type, "value", str(intent_type))
    if intent_value not in _OPEN_LIKE_INTENTS:
        return False, ""

    if emergency_active:
        if mode in {"live", "testnet"}:
            return True, f"P0 emergency active: blocking open intent ({intent_value})"
        return False, ""

    if not getattr(settings, "enabled", False):
        return False, ""
    if mode not in set(getattr(settings, "soft_block_modes", [])):
        return False, ""
    if result.verdict != "no_go":
        return False, ""
    if getattr(settings, "force_open", False):
        return False, f"ops_gate no_go bypassed by force_open: {result.reason}"
    return True, f"ops_gate no_go: {result.reason}"

def evaluate_ops_gate(
    ledger: EvaluationLedger,
    alpha_settings: AlphaSettings,
    *,
    ft_health_ok: bool | None = None,
    decay_ok: bool | None = None,
    decay_monitor: AlphaDecayMonitor | None = None,
) -> OpsGateResult:
    settings = alpha_settings.ops_gate
    if not settings.enabled:
        return OpsGateResult(
            verdict="disabled",
            checks=[],
            reason="ops_gate disabled",
        )

    progress = build_live_sample_progress(ledger, alpha_settings)
    gap_report = build_execution_gap_report(ledger)
    excess_mean = _mean_recent_excess_alpha_bps(
        ledger,
        window_days=settings.excess_window_days,
    )

    decay_check = (
        _bool_check(
            key="decay",
            ok=decay_ok,
            required=True,
            message_when_none="decay health unavailable",
            message_when_false="decay halt threshold breached",
        )
        if decay_ok is not None or decay_monitor is None
        else _decay_check_from_monitor(ledger, alpha_settings, decay_monitor)
    )

    checks = [
        OpsCheck(
            key="samples",
            status="pass" if progress.live_count >= progress.min_samples else "fail",
            value=progress.live_count,
            threshold=progress.min_samples,
            message=progress.message,
        ),
        OpsCheck(
            key="soak",
            status="pass" if progress.soak_ready else "fail",
            value=progress.soak_days,
            threshold=progress.soak_days_target,
            message=progress.message if not progress.soak_ready else "",
        ),
        OpsCheck(
            key="valid_ratio",
            status="warning" if progress.total_count > 0 and progress.valid_ratio < 0.95 else "pass",
            value=round(progress.valid_ratio, 4) if progress.total_count > 0 else None,
            threshold=0.95,
            message=(
                f"valid_ratio {progress.valid_ratio:.3f} < 0.95"
                f" ({progress.live_count}/{progress.total_count} valid)"
                if progress.total_count > 0 and progress.valid_ratio < 0.95
                else ""
            ),
        ),
        _gap_check(gap_report.p50_gap_bps, settings.gap_p50_max_bps),
        _excess_check(excess_mean, settings.excess_min_bps),
        decay_check,
    ]

    if settings.require_ft_health:
        checks.append(
            _bool_check(
                key="ft_health",
                ok=ft_health_ok,
                required=True,
                message_when_none="freqtrade health unavailable",
                message_when_false="freqtrade health failed",
            )
        )
    else:
        checks.append(
            OpsCheck(
                key="ft_health",
                status="skipped",
                value=ft_health_ok,
                threshold="required",
                message="freqtrade health not required",
            )
        )

    blockers = [check for check in checks if check.status in {"fail", "inconclusive"}]
    verdict: OpsGateVerdict = "no_go" if blockers else "go"
    reason = "all required ops checks passed"
    if blockers:
        reason = "; ".join(
            f"{check.key}: {check.message or check.status}" for check in blockers
        )

    return OpsGateResult(
        verdict=verdict,
        checks=checks,
        reason=reason,
        live_count=progress.live_count,
        total_count=progress.total_count,
        valid_ratio=progress.valid_ratio,
        soak_days=progress.soak_days,
        p50_gap_bps=gap_report.p50_gap_bps,
        excess_mean_bps=excess_mean,
    )


def build_alpha_decay_monitor(
    alpha_settings: AlphaSettings,
    signal_store: SignalStore | None,
) -> AlphaDecayMonitor | None:
    if signal_store is None or not alpha_settings.enabled:
        return None
    return AlphaDecayMonitor(
        signal_store,
        window_days=alpha_settings.decay_window_days,
        metric=alpha_settings.decay_metric,
    )


def _gap_check(value: float | None, threshold: float) -> OpsCheck:
    if value is None:
        return OpsCheck(
            key="gap_p50",
            status="inconclusive",
            value=None,
            threshold=threshold,
            message="no execution_gap samples",
        )
    return OpsCheck(
        key="gap_p50",
        status="pass" if value < threshold else "fail",
        value=value,
        threshold=threshold,
        message="" if value < threshold else f"p50_gap_bps {value:.2f} >= {threshold:.2f}",
    )


def _excess_check(value: float | None, threshold: float) -> OpsCheck:
    if value is None:
        return OpsCheck(
            key="excess",
            status="inconclusive",
            value=None,
            threshold=threshold,
            message="no recent excess_alpha_bps samples",
        )
    return OpsCheck(
        key="excess",
        status="pass" if value > threshold else "fail",
        value=value,
        threshold=threshold,
        message="" if value > threshold else f"excess mean {value:.2f} <= {threshold:.2f}",
    )


def _bool_check(
    *,
    key: str,
    ok: bool | None,
    required: bool,
    message_when_none: str,
    message_when_false: str,
) -> OpsCheck:
    if ok is None:
        return OpsCheck(
            key=key,
            status="inconclusive" if required else "skipped",
            value=None,
            threshold=True if required else None,
            message=message_when_none,
        )
    return OpsCheck(
        key=key,
        status="pass" if ok else "fail",
        value=ok,
        threshold=True,
        message="" if ok else message_when_false,
    )


def _decay_check_from_monitor(
    ledger: EvaluationLedger,
    alpha_settings: AlphaSettings,
    decay_monitor: AlphaDecayMonitor,
) -> OpsCheck:
    threshold = alpha_settings.decay_halt_threshold
    pairs = _recent_live_alpha_pairs(ledger, window_days=alpha_settings.decay_window_days)
    if not pairs:
        return OpsCheck(
            key="decay",
            status="pass",
            value=None,
            threshold=threshold,
            message="no live alpha symbols yet; treating decay as not halted",
        )

    snapshots = [decay_monitor.snapshot(symbol, regime) for symbol, regime in pairs]
    halted = [snap for snap in snapshots if float(snap["decay"]) < threshold]
    if halted:
        worst = min(halted, key=lambda snap: float(snap["decay"]))
        return OpsCheck(
            key="decay",
            status="fail",
            value=float(worst["decay"]),
            threshold=threshold,
            message=(
                f"decay {float(worst['decay']):.3f} below threshold for "
                f"{worst['symbol']} {worst['regime']}"
            ),
        )

    min_decay = min(float(snap["decay"]) for snap in snapshots)
    insufficient = all(
        int(snap["sample_count"]) < int(snap["min_samples"]) for snap in snapshots
    )
    message = (
        "decay sample count below minimum; treating as not halted"
        if insufficient
        else ""
    )
    return OpsCheck(
        key="decay",
        status="pass",
        value=min_decay,
        threshold=threshold,
        message=message,
    )


def _mean_recent_excess_alpha_bps(
    ledger: EvaluationLedger,
    *,
    window_days: int,
) -> float | None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    values: list[float] = []
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT payload, created_at
            FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at DESC
            """,
        ).fetchall()

    for payload_json, created_at in rows:
        if not _is_recent(created_at, cutoff):
            continue
        payload = json.loads(payload_json)
        if "excess_alpha_bps" not in payload:
            continue
        values.append(float(payload["excess_alpha_bps"]))

    if not values:
        return None
    return sum(values) / len(values)


def _recent_live_alpha_pairs(
    ledger: EvaluationLedger,
    *,
    window_days: int,
) -> list[tuple[str, str]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT symbol, regime, created_at
            FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at DESC
            """,
        ).fetchall()

    for symbol, regime, created_at in rows:
        if not _is_recent(created_at, cutoff):
            continue
        pair = (str(symbol), str(regime or ""))
        if pair in seen:
            continue
        seen.add(pair)
        pairs.append(pair)
    return pairs


def _is_recent(created_at: str, cutoff: datetime) -> bool:
    try:
        parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed >= cutoff



# ---------------------------------------------------------------------------
# C2: Phased ops gate (ops_gate_phases_v0)
# ---------------------------------------------------------------------------

from typing import Literal as _Literal


@dataclass
class OpsGatePhasedResult:
    phase1: OpsGateResult
    phase2: OpsGateResult
    verdict: OpsGateVerdict   # "go" only when both phases go
    reason: str


def _phase1_result(
    *,
    emergency_active: bool,
) -> OpsGateResult:
    """Phase 1: only hard check is Emergency CLEAR."""
    if emergency_active:
        return OpsGateResult(
            verdict="no_go",
            checks=[OpsCheck(key="emergency", status="fail", value=True, threshold=False,
                             message="P0 emergency active — clear before Phase 1")],
            reason="P0 emergency active",
        )
    return OpsGateResult(
        verdict="go",
        checks=[OpsCheck(key="emergency", status="pass", value=False, threshold=False,
                         message="emergency clear")],
        reason="Phase 1 operational gate: emergency clear",
    )


def _phase2_result(
    base: OpsGateResult,
    *,
    emergency_active: bool,
    capital_configured: bool,
    phase2_min_samples: int = 50,
    phase2_min_soak_days: int = 4,
) -> OpsGateResult:
    """Phase 2: Hard = emergency clear + soak + valid samples + capital."""
    extra_checks: list[OpsCheck] = []

    # Emergency hard check
    if emergency_active:
        extra_checks.append(OpsCheck(
            key="emergency", status="fail", value=True, threshold=False,
            message="P0 emergency active — must be cleared for Phase 2",
        ))

    # Capital thin limits configured
    if not capital_configured:
        extra_checks.append(OpsCheck(
            key="capital_thin_limits", status="fail", value=False, threshold=True,
            message="capital_thin_limits_v0 not configured; set live_capital_max_usdt",
        ))

    # Combine with base checks
    all_checks = base.checks + extra_checks

    # valid samples hard gate (≥50)
    samples_check = next((c for c in base.checks if c.key == "samples"), None)
    valid_ok = samples_check is not None and samples_check.status == "pass" and \
               (samples_check.value or 0) >= phase2_min_samples

    # soak hard gate (design: alpha.soak_days_target, default 14d)
    soak_check = next((c for c in base.checks if c.key == "soak"), None)
    soak_ok = soak_check is not None and soak_check.status == "pass" and \
              (soak_check.value or 0) >= phase2_min_soak_days

    hard_fail = (
        emergency_active
        or not capital_configured
        or not valid_ok
        or not soak_ok
    )

    if hard_fail:
        reasons = []
        if emergency_active:
            reasons.append("emergency active")
        if not valid_ok:
            v = samples_check.value if samples_check else 0
            reasons.append(f"valid_samples {v} < {phase2_min_samples}")
        if not soak_ok:
            d = soak_check.value if soak_check and soak_check.value is not None else 0.0
            reasons.append(f"soak {d:.1f}d < {phase2_min_soak_days}d")
        if not capital_configured:
            reasons.append("capital_thin_limits not configured")
        return OpsGateResult(
            verdict="no_go",
            checks=all_checks,
            reason="Phase 2 hard gate: " + "; ".join(reasons),
            live_count=base.live_count,
            total_count=base.total_count,
            valid_ratio=base.valid_ratio,
            soak_days=base.soak_days,
        )

    return OpsGateResult(
        verdict="go",
        checks=all_checks,
        reason="Phase 2 sample + capital gate: go",
        live_count=base.live_count,
        total_count=base.total_count,
        valid_ratio=base.valid_ratio,
        soak_days=base.soak_days,
    )


def evaluate_ops_gate_phased(
    ledger: "EvaluationLedger",
    alpha_settings: "AlphaSettings",
    *,
    emergency_active: bool = False,
    capital_configured: bool = False,
    ft_health_ok: bool | None = None,
    decay_ok: bool | None = None,
    decay_monitor=None,
    phase: _Literal[1, 2, "all"] = "all",
) -> OpsGatePhasedResult:
    """Phased ops gate evaluation (ops_gate_phases_v0).

    When flag is OFF callers should use evaluate_ops_gate() directly.
    phase=1  -> only Phase 1 evaluated; Phase 2 intentionally short-circuited
                (``_disabled_result``) -- NOT an unimplemented feature. Phase 2
                (capital + soak + samples) is fully implemented and evaluated
                when phase=2 or phase="all".
    phase=2  -> Phase 1 assumed pass; only Phase 2 evaluated
    phase="all" (default) -> both evaluated; verdict = go iff both go
    """
    base = evaluate_ops_gate(
        ledger,
        alpha_settings,
        ft_health_ok=ft_health_ok,
        decay_ok=decay_ok,
        decay_monitor=decay_monitor,
    )

    p1 = _phase1_result(emergency_active=emergency_active)

    if phase == 1:
        return OpsGatePhasedResult(phase1=p1, phase2=_disabled_result(), verdict=p1.verdict, reason=p1.reason)

    p2 = _phase2_result(
        base,
        emergency_active=emergency_active,
        capital_configured=capital_configured,
        phase2_min_soak_days=alpha_settings.soak_days_target,
    )

    if phase == 2:
        return OpsGatePhasedResult(phase1=_pass_result(), phase2=p2, verdict=p2.verdict, reason=p2.reason)

    # "all"
    if p1.verdict == "no_go":
        verdict, reason = "no_go", p1.reason
    elif p2.verdict == "no_go":
        verdict, reason = "no_go", p2.reason
    else:
        verdict, reason = "go", "Phase 1 + Phase 2: go"

    return OpsGatePhasedResult(phase1=p1, phase2=p2, verdict=verdict, reason=reason)


def _disabled_result() -> OpsGateResult:
    return OpsGateResult(verdict="disabled", checks=[], reason="not evaluated")


def _pass_result() -> OpsGateResult:
    return OpsGateResult(verdict="go", checks=[], reason="assumed pass")

