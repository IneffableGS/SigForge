from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class SymbolGapRow:
    symbol: str
    paper_n: int = 0
    live_n: int = 0
    paper_mean_alpha_bps: float | None = None
    live_mean_alpha_bps: float | None = None
    paper_gap_p50_bps: float | None = None
    live_gap_p50_bps: float | None = None
    alpha_delta_bps: float | None = None
    gap_delta_bps: float | None = None


@dataclass
class PaperLiveGapReport:
    window: str
    symbols: list[SymbolGapRow] = field(default_factory=list)
    note: str = ""


def _parse_window(value: str) -> timedelta:
    text = value.strip().lower()
    if text.endswith("d"):
        return timedelta(days=int(text[:-1]))
    if text.endswith("h"):
        return timedelta(hours=int(text[:-1]))
    return timedelta(days=int(text))


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[idx]


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def build_paper_live_gap_report(
    ledger: EvaluationLedger,
    *,
    window: str = "30d",
    symbol: str | None = None,
) -> PaperLiveGapReport:
    cutoff = (datetime.now(timezone.utc) - _parse_window(window)).isoformat()
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT symbol, kind, payload, created_at
            FROM evaluation_entries
            WHERE created_at >= ?
            ORDER BY created_at DESC
            """,
            (cutoff,),
        ).fetchall()

    by_symbol: dict[str, dict[str, list]] = {}
    for sym, kind, payload_json, _created_at in rows:
        if symbol and sym != symbol:
            continue
        payload = json.loads(payload_json)
        bucket = by_symbol.setdefault(sym, {"paper_alpha": [], "live_alpha": [], "paper_gap": [], "live_gap": []})
        if kind == "paper_alpha":
            bucket["paper_alpha"].append(payload)
        elif kind == "live_alpha":
            bucket["live_alpha"].append(payload)
        elif kind == "execution_gap":
            engine = str(payload.get("engine", "live")).lower()
            gap = abs(float(payload.get("gap_bps", payload.get("alpha_bps", 0.0))))
            if engine == "paper":
                bucket["paper_gap"].append(gap)
            else:
                bucket["live_gap"].append(gap)

    report_rows: list[SymbolGapRow] = []
    for sym, data in sorted(by_symbol.items()):
        paper_alphas = [
            float(p["excess_alpha_bps"])
            for p in data["paper_alpha"]
            if p.get("excess_alpha_bps") is not None
        ]
        if not paper_alphas:
            paper_alphas = [float(p.get("alpha_bps", 0.0)) for p in data["paper_alpha"]]
        live_alphas = [
            float(p["excess_alpha_bps"])
            for p in data["live_alpha"]
            if p.get("excess_alpha_bps") is not None
        ]
        if not live_alphas:
            live_alphas = [float(p.get("alpha_bps", 0.0)) for p in data["live_alpha"]]

        paper_mean = _mean(paper_alphas)
        live_mean = _mean(live_alphas)
        paper_p50 = _percentile(data["paper_gap"], 0.5)
        live_p50 = _percentile(data["live_gap"], 0.5)
        report_rows.append(
            SymbolGapRow(
                symbol=sym,
                paper_n=len(data["paper_alpha"]),
                live_n=len(data["live_alpha"]),
                paper_mean_alpha_bps=paper_mean,
                live_mean_alpha_bps=live_mean,
                paper_gap_p50_bps=paper_p50,
                live_gap_p50_bps=live_p50,
                alpha_delta_bps=(paper_mean - live_mean) if paper_mean is not None and live_mean is not None else None,
                gap_delta_bps=(paper_p50 - live_p50) if paper_p50 is not None and live_p50 is not None else None,
            )
        )

    note = "alpha_delta = paper_mean - live_mean; gap_delta = paper_p50 - live_p50 (bps)"
    return PaperLiveGapReport(window=window, symbols=report_rows, note=note)


def render_paper_live_gap_text(report: PaperLiveGapReport) -> str:
    lines = [f"Paper vs Live gap (window={report.window})", f"  {report.note}", ""]
    if not report.symbols:
        lines.append("  (no rows in window)")
        return "\n".join(lines)
    for row in report.symbols:
        lines.append(
            f"  {row.symbol}: paper_n={row.paper_n} live_n={row.live_n} "
            f"paper_alpha={_fmt(row.paper_mean_alpha_bps)} live_alpha={_fmt(row.live_mean_alpha_bps)} "
            f"delta={_fmt(row.alpha_delta_bps)} | "
            f"paper_gap_p50={_fmt(row.paper_gap_p50_bps)} live_gap_p50={_fmt(row.live_gap_p50_bps)} "
            f"gap_delta={_fmt(row.gap_delta_bps)}"
        )
    return "\n".join(lines)


def render_paper_live_gap_json(report: PaperLiveGapReport) -> str:
    import json as json_mod

    return json_mod.dumps(
        {
            "window": report.window,
            "note": report.note,
            "symbols": [row.__dict__ for row in report.symbols],
        },
        ensure_ascii=False,
        indent=2,
    )


def _fmt(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}"
