from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class LiveSampleProgress:
    live_count: int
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
            SELECT created_at FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            """,
        ).fetchall()

    count = len(rows)
    remaining = max(0, min_samples - count)
    progress_pct = min(100.0, (count / min_samples) * 100.0) if min_samples else 100.0
    first_at = rows[0][0] if rows else None
    last_at = rows[-1][0] if rows else None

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
        message = "no live_alpha samples; run testnet + fill-ingest"
    elif remaining > 0:
        message = f"need {remaining} more live_alpha samples"
    elif not soak_ready:
        need = soak_target - (soak_days or 0)
        message = f"need {need:.1f} more soak days (target {soak_target})"

    return LiveSampleProgress(
        live_count=count,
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
    status = "✅ 达标" if progress.gate_ready else "⏳ 进行中"
    soak_val = f"{progress.soak_days:.1f}" if progress.soak_days is not None else "0"
    return (
        f"**Alpha 样本进度** {status}\n"
        f"- live_alpha: {progress.live_count}/{progress.min_samples}（还差 {progress.remaining}）\n"
        f"- 进度: {progress.progress_pct:.0f}%\n"
        f"- soak: {soak_val}/{progress.soak_days_target} 天\n"
        f"- gate_ready: {progress.gate_ready}\n"
        f"{progress.message or ''}"
    )
