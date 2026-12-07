"""Read-only offline 7-preset study runner for Swing Trend Breakout.

Strictly READ-ONLY against local SQLite databases (``mode=ro``), outputs
``ExploratoryResultEnvelope`` with ``stat_kind="EXPLORATORY"`` and ``authorizes_orders=False``,
and verifies deterministic replay hash equality across two independent runs.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from sigforge.application.exploratory_result_adapter import (
    adapt_exploratory_result,
    build_exploratory_closure_report,
)
from sigforge.layer7_evolution.research.swing_trend_breakout import (
    iso_day_to_utc_ms,
    load_config_yaml,
    load_local_perpetual_dataset,
    run_swing_breakout_study,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.simulator import _file_sha256


def _fmt_pct(val: float | None) -> str:
    return "N/A" if val is None else f"{val * 100:.2f}%"


def _fmt_num(val: float | None, ndigits: int = 3) -> str:
    return "N/A" if val is None else f"{val:.{ndigits}f}"


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render concise 7-preset comparison + 4-fold Walk-Forward markdown report."""
    lines: list[str] = []
    lines.append("# Swing Trend Breakout (4H/1H) — 6-Year Read-Only Controlled Study Report")
    lines.append("")
    lines.append(f"- **engine**: `{report['engine']}` | **stat_kind**: `{report['stat_kind']}` | **authorizes_orders**: `{report['authorizes_orders']}`")
    lines.append(
        f"- **IS**: `{report['windows']['is'][0]} .. {report['windows']['is'][1]}` | "
        f"**OOS**: `{report['windows']['oos'][0]} .. {report['windows']['oos'][1]}`"
    )
    sel = report["small_cap_is_selection"]
    lines.append(
        f"- **S5/S6 IS-Only Selected Mode**: `{sel['selected_from_is_only']}` "
        f"(`{sel['selection_rule']}`)"
    )
    lines.append(
        f"- **Honest Trials (`number_of_trials`)**: `{report['number_of_trials']}` | "
        f"**CSCV PBO (Full, n=12)**: `{_fmt_num(report['pbo_full'].get('pbo'), 4)}` | "
        f"**CSCV PBO (OOS, n=12)**: `{_fmt_num(report['pbo_oos'].get('pbo'), 4)}`"
    )
    lines.append(
        f"- **Suite SHA-256**: `{report['suite_sha256']}` | "
        f"**Deterministic Replay Match**: `{report.get('deterministic_replay_match')}`"
    )
    lines.append("")
    lines.append("## 1. 7-Preset Comparison (OOS 2025-01-01 .. 2026-12-06 + IS Exp(R))")
    lines.append("")
    lines.append(
        "| Scenario | OOS Trades | WinRate | Payoff | IS Exp(R) | OOS Exp(R) | Decay | "
        "OOS Gross | OOS Net 1x | OOS Net 2x | Fees/Slip/Fund (1x) | Sharpe 1x / 2x | Sortino 1x | "
        "MDD 1x | WouldHalt20% | Liq | StepRej | DSR(OOS 1x) | Verdict |"
    )
    lines.append(
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---:|---:|---:|---|"
    )
    for row in report["scenarios"]:
        is1 = row["is_1x"]
        o1 = row["oos_1x"]
        dsr_val = row["dsr_oos_1x"].get("deflated_sharpe_ratio")
        decay_str = _fmt_pct(row["expectancy_decay_is_to_oos"])
        if row["expectancy_decay_warning"]:
            decay_str += " (!)"
        cost_str = (
            f"{o1['total_fees_1x']:.1f} / {o1['total_slippage_1x']:.1f} / {o1['total_funding_1x']:.1f}"
        )
        sh_str = f"{_fmt_num(o1['sharpe_1x'], 2)} / {_fmt_num(o1['sharpe_2x'], 2)}"
        step_str = f"{o1['step_min_notional_rejections']} ({_fmt_pct(o1['step_min_notional_rejection_rate'])})"
        halt_str = str(o1["would_halt_at_20pct_date"] or "None")
        if o1["circuit_breaker"]:
            halt_str += " [HALTED]"
        lines.append(
            f"| `{row['label']}` | {o1['trades']} | {_fmt_pct(o1['win_rate'])} | "
            f"{_fmt_num(o1['payoff_ratio'], 2)} | {_fmt_num(is1['expectancy_r'], 3)} | "
            f"{_fmt_num(o1['expectancy_r'], 3)} | {decay_str} | {_fmt_pct(o1['gross_return'])} | "
            f"{_fmt_pct(o1['net_return_1x'])} | {_fmt_pct(o1['net_return_2x'])} | {cost_str} | "
            f"{sh_str} | {_fmt_num(o1['sortino_1x'], 2)} | {_fmt_pct(o1['mdd_1x'])} | "
            f"{halt_str} | {o1['liquidations']} | {step_str} | {_fmt_num(dsr_val, 3)} | **{row['verdict']}** |"
        )

    lines.append("")
    lines.append("## 2. 4-Fold Chronological Walk-Forward")
    lines.append("")
    for wf_label, folds in report["walk_forward"].items():
        lines.append(f"### `{wf_label}`")
        lines.append("| Fold | IS Window | OOS Window | IS Trades | IS Exp(R) | OOS Trades | OOS Exp(R) 1x | OOS Net 1x | OOS Net 2x | OOS Sharpe 2x | OOS MDD 1x | Liq |")
        lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for f in folds:
            lines.append(
                f"| {f['fold']} | `{f['is_window'][0]}..{f['is_window'][1]}` | "
                f"`{f['oos_window'][0]}..{f['oos_window'][1]}` | {f['is_trades']} | "
                f"{_fmt_num(f['is_expectancy_r'], 3)} | {f['oos_trades']} | "
                f"{_fmt_num(f['oos_expectancy_r_1x'], 3)} | {_fmt_pct(f['oos_net_return_1x'])} | "
                f"{_fmt_pct(f['oos_net_return_2x'])} | {_fmt_num(f['oos_sharpe_2x'], 2)} | "
                f"{_fmt_pct(f['oos_mdd_1x'])} | {f['oos_liquidations']} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Swing Trend Breakout 7-preset study.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/research/swing_trend_breakout.yaml"),
        help="Path to YAML configuration file.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Root directory containing read-only SQLite research stores.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        required=True,
        help="Output path for full structured JSON report (prefer outside git repo / scratch dir).",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=None,
        help="Optional output path for markdown comparison report.",
    )
    parser.add_argument(
        "--verify-replay",
        action="store_true",
        help="Execute a second deterministic replay pass and assert exact hash equality.",
    )
    args = parser.parse_args(argv)

    cfg, constraints, study_meta = load_config_yaml(args.config)
    is_start = str(study_meta.get("is_start") or "2021-01-01")
    is_end = str(study_meta.get("is_end") or "2024-12-31")
    oos_start = str(study_meta.get("oos_start") or "2025-01-01")
    oos_end = str(study_meta.get("oos_end") or "2026-12-06")
    pbo_blocks = int(study_meta.get("pbo_n_blocks") or 12)
    wf_folds = tuple(tuple(str(x) for x in f) for f in (study_meta.get("walk_forward_folds") or ()))

    # 20-day causal warmup buffer prior to IS start so 4H EMA(50), Donchian(20), ATR(14) are ready on IS day 1
    load_start_ms = iso_day_to_utc_ms(is_start) - 20 * 86_400_000
    load_end_ms = iso_day_to_utc_ms(oos_end, end_of_day=True)

    t0 = time.perf_counter()
    print(f"[swing-study] Loading local read-only 1H dataset for {cfg.symbols}...", file=sys.stderr, flush=True)
    dataset_1h = load_local_perpetual_dataset(
        args.data_dir,
        cfg.symbols,
        timeframe_minutes=60,
        start_ts_ms=load_start_ms,
        end_ts_ms=load_end_ms,
    )
    store_hashes: dict[str, str] = {}
    for lbl, pth in sorted(dataset_1h.store_paths.items()):
        dig = _file_sha256(pth)
        if dig is not None:
            store_hashes[str(lbl)] = dig
    print(f"[swing-study] Loaded 1H dataset & hashed stores in {time.perf_counter() - t0:.1f}s. Running pass 1...", file=sys.stderr, flush=True)

    t1 = time.perf_counter()
    suite = run_swing_breakout_study(
        dataset_1h,
        cfg,
        is_start=is_start,
        is_end=is_end,
        oos_start=oos_start,
        oos_end=oos_end,
        walk_forward_folds=wf_folds,
        venue_constraints=constraints,
        pbo_n_blocks=pbo_blocks,
        store_file_hashes=store_hashes,
    )
    print(f"[swing-study] Pass 1 finished in {time.perf_counter() - t1:.1f}s (sha256={suite['suite_sha256'][:12]}).", file=sys.stderr, flush=True)

    envelope = adapt_exploratory_result(suite["primary_full_result"])
    replay_match: bool | None = None
    replay_envelope = None
    if args.verify_replay:
        t2 = time.perf_counter()
        print("[swing-study] Running independent pass 2 for deterministic replay verification...", file=sys.stderr, flush=True)
        suite_replay = run_swing_breakout_study(
            dataset_1h,
            cfg,
            is_start=is_start,
            is_end=is_end,
            oos_start=oos_start,
            oos_end=oos_end,
            walk_forward_folds=wf_folds,
            venue_constraints=constraints,
            pbo_n_blocks=pbo_blocks,
            store_file_hashes=store_hashes,
        )
        replay_envelope = adapt_exploratory_result(suite_replay["primary_full_result"])
        replay_match = suite["suite_sha256"] == suite_replay["suite_sha256"]
        print(f"[swing-study] Pass 2 finished in {time.perf_counter() - t2:.1f}s (replay_match={replay_match}).", file=sys.stderr, flush=True)

    closure = build_exploratory_closure_report(envelope, replay_envelope=replay_envelope)
    output_payload = {
        k: v
        for k, v in suite.items()
        if k not in ("primary_full_result", "primary_oos_result")
    }
    output_payload["deterministic_replay_match"] = replay_match
    output_payload["primary_envelope_closure"] = closure
    output_payload["primary_envelope_metadata"] = {
        "envelope_version": envelope.envelope_version,
        "engine_id": envelope.engine_id,
        "stat_kind": envelope.stat_kind,
        "authorizes_orders": envelope.authorizes_orders,
        "standardized_metrics": envelope.standardized_metrics,
        "cost_binding": envelope.cost_binding.to_payload(),
        "lineage": envelope.lineage.to_dict(),
        "credibility": envelope.credibility.to_dict(),
    }

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(output_payload, indent=2, sort_keys=True), encoding="utf-8")

    md = render_markdown_summary(output_payload)
    if args.output_md is not None:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(md, encoding="utf-8")

    print(md)
    if args.verify_replay and replay_match is not True:
        raise RuntimeError("DETERMINISTIC_REPLAY_MISMATCH")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
