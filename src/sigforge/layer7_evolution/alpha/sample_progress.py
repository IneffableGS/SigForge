from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.sample_quality import assess_live_alpha_row
from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class LiveSampleProgress:
    live_count: int          # valid samples only
    total_count: int         # all rows (valid + invalid)
    valid_ratio: float       # live_count / total_count  (0.0 when total=0)
    min_samples: int
    remaining: int
    progress_pct: float
    gate_ready: bool
    first_sample_at: str | None
    last_sample_at: str | None
    soak_days: float | None
    soak_days_target: int
    soak_ready: bool
    message: str = ""


def build_live_sample_progress(
    ledger: EvaluationLedger,
    alpha_settings: AlphaSettings,
) -> LiveSampleProgress:
    min_samples = alpha_settings.min_live_samples
    soak_target = alpha_settings.soak_days_target

    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT payload, created_at FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            """,
        ).fetchall()

    # Split into valid / invalid using sample_quality assessor
    valid_rows_ts: list[str] = []
    total_count = len(rows)
    for payload_json, created_at in rows:
        try:
            payload = json.loads(payload_json)
        except (json.JSONDecodeError, TypeError):
            continue
        mode = payload.get("mode")
        ok, _ = assess_live_alpha_row(payload, mode=mode)
        if ok:
            valid_rows_ts.append(created_at)

    count = len(valid_rows_ts)
    valid_ratio = count / total_count if total_count else 0.0

    remaining = max(0, min_samples - count)
    progress_pct = min(100.0, (count / min_samples) * 100.0) if min_samples else 100.0
    first_at = valid_rows_ts[0] if valid_rows_ts else None
    last_at = valid_rows_ts[-1] if valid_rows_ts else None

    soak_days: float | None = None
    soak_ready = False
    if first_at and last_at:
        try:
            start = datetime.fromisoformat(first_at.replace("Z", "+00:00"))
            end = datetime.fromisoformat(last_at.replace("Z", "+00:00"))
            soak_days = max(0.0, (end - start).total_seconds() / 86_400.0)
            soak_ready = soak_days >= soak_target
        except ValueError:
            soak_days = None

    gate_ready = count >= min_samples and soak_ready
    message = ""
    if count == 0:
        message = "no valid live_alpha samples; run testnet + fill-ingest"
    elif remaining > 0:
        message = f"need {remaining} more valid live_alpha samples"
    elif not soak_ready:
        need = soak_target - (soak_days or 0)
        message = f"need {need:.1f} more soak days (target {soak_target})"

    return LiveSampleProgress(
        live_count=count,
        total_count=total_count,
        valid_ratio=valid_ratio,
        min_samples=min_samples,
        remaining=remaining,
        progress_pct=progress_pct,
        gate_ready=gate_ready,
        first_sample_at=first_at,
        last_sample_at=last_at,
        soak_days=soak_days,
        soak_days_target=soak_target,
        soak_ready=soak_ready,
        message=message,
    )


def sample_progress_to_dict(progress: LiveSampleProgress) -> dict:
    return {
        "live_count": progress.live_count,
        "total_count": progress.total_count,
        "valid_ratio": progress.valid_ratio,
        "min_samples": progress.min_samples,
        "remaining": progress.remaining,
        "progress_pct": progress.progress_pct,
        "gate_ready": progress.gate_ready,
        "first_sample_at": progress.first_sample_at,
        "last_sample_at": progress.last_sample_at,
        "soak_days": progress.soak_days,
        "soak_days_target": progress.soak_days_target,
        "soak_ready": progress.soak_ready,
        "message": progress.message,
    }


def render_sample_progress_text(progress: LiveSampleProgress) -> str:
    lines = [
        "Live Sample Progress",
        f"  samples={progress.live_count}/{progress.min_samples}  remaining={progress.remaining}",
        f"  valid_ratio={progress.valid_ratio:.2f}  total={progress.total_count}",
        f"  progress={progress.progress_pct:.0f}%  gate_ready={progress.gate_ready}",
    ]
    if progress.soak_days is not None:
        lines.append(
            f"  soak={progress.soak_days:.1f}/{progress.soak_days_target}d  soak_ready={progress.soak_ready}"
        )
    if progress.message:
        lines.append(f"  note={progress.message}")
    return "\n".join(lines)


def render_sample_progress_feishu(progress: LiveSampleProgress) -> str:
    status = "\u2705 \u8fbe\u6807" if progress.gate_ready else "\u23f3 \u8fdb\u884c\u4e2d"
    soak_val = f"{progress.soak_days:.1f}" if progress.soak_days is not None else "0"
    ratio_pct = f"{progress.valid_ratio * 100:.0f}%"
    return (
        f"**Alpha \u6837\u672c\u8fdb\u5ea6** {status}\n"
        f"- live_alpha (valid): {progress.live_count}/{progress.min_samples}"
        f"\uff08\u8fd8\u5dee {progress.remaining}\uff09\n"
        f"- \u8fdb\u5ea6: {progress.progress_pct:.0f}%\n"
        f"- valid_ratio: {ratio_pct} (total={progress.total_count})\n"
        f"- soak: {soak_val}/{progress.soak_days_target} \u5929\n"
        f"- gate_ready: {progress.gate_ready}\n"
        f"{progress.message or ''}"
    )
