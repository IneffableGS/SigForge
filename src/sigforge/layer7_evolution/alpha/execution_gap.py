from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class ExecutionGapRow:
    trace_id: str
    symbol: str
    regime: str
    gap_bps: float
    fill_price: float | None
    expected_price: float | None
    created_at: str


@dataclass
class ExecutionGapReport:
    count: int = 0
    mean_gap_bps: float | None = None
    p50_gap_bps: float | None = None
    p95_gap_bps: float | None = None
    max_gap_bps: float | None = None
    rows: list[ExecutionGapRow] = field(default_factory=list)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[idx]


def build_execution_gap_report(
    ledger: EvaluationLedger,
    *,
    limit: int = 50,
) -> ExecutionGapReport:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT trace_id, symbol, regime, payload, created_at
            FROM evaluation_entries
            WHERE kind = 'execution_gap'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    gap_rows: list[ExecutionGapRow] = []
    gaps: list[float] = []
    for trace_id, symbol, regime, payload_json, created_at in rows:
        payload = json.loads(payload_json)
        gap = float(payload.get("gap_bps", payload.get("alpha_bps", 0.0)))
        gaps.append(abs(gap))
        gap_rows.append(
            ExecutionGapRow(
                trace_id=trace_id,
                symbol=symbol,
                regime=regime or "",
                gap_bps=gap,
                fill_price=payload.get("fill_price"),
                expected_price=payload.get("expected_price"),
                created_at=created_at,
            )
        )

    abs_gaps = [abs(g) for g in gaps]
    return ExecutionGapReport(
        count=len(gap_rows),
        mean_gap_bps=(sum(abs_gaps) / len(abs_gaps)) if abs_gaps else None,
        p50_gap_bps=_percentile(abs_gaps, 0.5),
        p95_gap_bps=_percentile(abs_gaps, 0.95),
        max_gap_bps=max(abs_gaps) if abs_gaps else None,
        rows=gap_rows,
    )


def render_execution_gap_text(report: ExecutionGapReport) -> str:
    lines = [
        "Execution Gap Report",
        f"  count={report.count}",
        f"  mean_bps={_fmt(report.mean_gap_bps)}  p50={_fmt(report.p50_gap_bps)}  "
        f"p95={_fmt(report.p95_gap_bps)}  max={_fmt(report.max_gap_bps)}",
        "",
        "Recent Fills",
    ]
    if not report.rows:
        lines.append("  (none)")
    else:
        for row in report.rows:
            lines.append(
                f"  [{row.created_at}] {row.symbol} trace={row.trace_id} "
                f"gap_bps={row.gap_bps:.2f} fill={row.fill_price} expected={row.expected_price}"
            )
    return "\n".join(lines)


def render_execution_gap_json(report: ExecutionGapReport) -> str:
    import json as json_mod

    payload = {
        "count": report.count,
        "mean_gap_bps": report.mean_gap_bps,
        "p50_gap_bps": report.p50_gap_bps,
        "p95_gap_bps": report.p95_gap_bps,
        "max_gap_bps": report.max_gap_bps,
        "rows": [
            {
                "trace_id": r.trace_id,
                "symbol": r.symbol,
                "regime": r.regime,
                "gap_bps": r.gap_bps,
                "fill_price": r.fill_price,
                "expected_price": r.expected_price,
                "created_at": r.created_at,
            }
            for r in report.rows
        ],
    }
    return json_mod.dumps(payload, ensure_ascii=False, indent=2)


def _fmt(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}"
