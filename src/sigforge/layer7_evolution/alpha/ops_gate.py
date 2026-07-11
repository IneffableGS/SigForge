from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sigforge.core.config.settings import AlphaSettings, OpsGateSettings
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.sample_progress import build_live_sample_progress
from sigforge.layer7_evolution.ledger import EvaluationLedger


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


def should_soft_block_open(
    *,
    mode: str,
    intent_type,
    result: OpsGateResult,
    settings: OpsGateSettings,
) -> tuple[bool, str]:
    if not getattr(settings, "enabled", False):
        return False, ""
    if mode not in set(getattr(settings, "soft_block_modes", [])):
        return False, ""

    intent_value = getattr(intent_type, "value", str(intent_type))
    if intent_value not in _OPEN_LIKE_INTENTS:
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
        _gap_check(gap_report.p50_gap_bps, settings.gap_p50_max_bps),
        _excess_check(excess_mean, settings.excess_min_bps),
        _bool_check(
            key="decay",
            ok=decay_ok,
            required=True,
            message_when_none="decay health unavailable",
            message_when_false="decay halt threshold breached",
        ),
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
        soak_days=progress.soak_days,
        p50_gap_bps=gap_report.p50_gap_bps,
        excess_mean_bps=excess_mean,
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


def _is_recent(created_at: str, cutoff: datetime) -> bool:
    try:
        parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed >= cutoff
