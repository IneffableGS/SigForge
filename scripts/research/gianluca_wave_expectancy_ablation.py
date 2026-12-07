"""Read-only offline ablation runner for Gianluca Wave Expectancy.

Strictly READ-ONLY against local SQLite databases (``mode=ro``), outputs
``ExploratoryResultEnvelope`` with ``stat_kind="EXPLORATORY"`` and ``authorizes_orders=False``,
and verifies deterministic replay hash equality across consecutive runs.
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
from sigforge.layer7_evolution.research.gianluca_wave_expectancy import (
    iso_day_to_utc_ms,
    load_config_yaml,
    load_local_perpetual_dataset,
    run_expectancy_ablation_suite,
)


def _fmt_pct(val: float | None) -> str:
    return "N/A" if val is None else f"{val * 100:.2f}%"


def _fmt_num(val: float | None, ndigits: int = 3) -> str:
    return "N/A" if val is None else f"{val:.{ndigits}f}"


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render concise ablation comparison markdown table from structured ablation output."""
    lines: list[str] = []
    lines.append("# Gianluca Wave Expectancy — 6-Year Read-Only Ablation Report")
    lines.append("")
    lines.append(f"- **stat_kind**: `{report['stat_kind']}` | **authorizes_orders**: `{report['authorizes_orders']}`")
    lines.append(
        f"- **IS**: `{report['windows']['is'][0]} .. {report['windows']['is'][1]}` | "
        f"**OOS**: `{report['windows']['oos'][0]} .. {report['windows']['oos'][1]}`"
    )
    lines.append(
        f"- **Honest Trials (`number_of_trials`)**: `{report['number_of_trials']}` | "
        f"**CSCV PBO (Full)**: `{_fmt_num(report['pbo_full'].get('pbo'), 4)}` | "
        f"**CSCV PBO (OOS)**: `{_fmt_num(report['pbo_oos'].get('pbo'), 4)}`"
    )
    lines.append(
        f"- **Suite SHA-256**: `{report['suite_sha256']}` | "
        f"**Deterministic Replay Match**: `{report.get('deterministic_replay_match')}`"
    )
    lines.append("")
    lines.append(
        "| Scenario | OOS Trades | WinRate | Payoff | IS Exp(R) | OOS Exp(R) | Decay | "
        "OOS Gross | OOS Net 1x | OOS Net 2x | Fees/Slip/Fund (1x) | Sharpe 1x | Sortino 1x | "
        "MDD 1x | Liq | StepRej | DSR(OOS) | Verdict |"
    )
    lines.append(
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---|"
    )
    for row in report["scenarios"]:
        is1 = row["is_1x"]
        o1 = row["oos_1x"]
        dsr_val = row["dsr_oos"].get("deflated_sharpe_ratio")
        decay_str = _fmt_pct(row["expectancy_decay_is_to_oos"])
        if row["expectancy_decay_warning"]:
            decay_str += " (!)"
        cost_str = (
            f"{o1['total_fees_1x']:.1f} / {o1['total_slippage_1x']:.1f} / {o1['total_funding_1x']:.1f}"
        )
        step_str = f"{o1['step_min_notional_rejections']} ({_fmt_pct(o1['step_min_notional_rejection_rate'])})"
        lines.append(
            f"| `{row['label']}` | {o1['trades']} | {_fmt_pct(o1['win_rate'])} | "
            f"{_fmt_num(o1['payoff_ratio'], 2)} | {_fmt_num(is1['expectancy_r'], 3)} | "
            f"{_fmt_num(o1['expectancy_r'], 3)} | {decay_str} | {_fmt_pct(o1['gross_return'])} | "
            f"{_fmt_pct(o1['net_return_1x'])} | {_fmt_pct(o1['net_return_2x'])} | {cost_str} | "
            f"{_fmt_num(o1['sharpe_1x'], 2)} | {_fmt_num(o1['sortino_1x'], 2)} | "
            f"{_fmt_pct(o1['mdd_1x'])} | {o1['liquidations']} | {step_str} | "
            f"{_fmt_num(dsr_val, 3)} | **{row['verdict']}** |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Gianluca Wave Expectancy ablation suite.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/research/gianluca_wave_expectancy.yaml"),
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
        help="Optional output path for markdown comparison table.",
    )
    parser.add_argument(
        "--verify-replay",
        action="store_true",
        help="Execute a second deterministic replay pass and assert exact hash equality.",
    )
    args = parser.parse_args(argv)

    cfg, constraints, study = load_config_yaml(args.config)
    is_start = str(study.get("is_start") or "2021-01-01")
    is_end = str(study.get("is_end") or "2024-12-31")
    oos_start = str(study.get("oos_start") or "2025-01-01")
    oos_end = str(study.get("oos_end") or "2026-12-06")
    pbo_blocks = int(study.get("pbo_n_blocks") or 16)
    wf_folds = tuple(tuple(str(x) for x in f) for f in (study.get("walk_forward_folds") or ()))

    # Warmup buffer of 20 days before IS start so ATR(14)/ATR_pct(200) & prev-day VA are ready at IS day 1
    load_start_ms = iso_day_to_utc_ms(is_start) - 20 * 86_400_000
    load_end_ms = iso_day_to_utc_ms(oos_end, end_of_day=True)

    t0 = time.perf_counter()
    print(f"[ablation] Loading local read-only dataset for {cfg.symbols} ({cfg.timeframe_minutes}m)...", file=sys.stderr, flush=True)
    dataset = load_local_perpetual_dataset(
        args.data_dir,
        cfg.symbols,
        timeframe_minutes=cfg.timeframe_minutes,
        start_ts_ms=load_start_ms,
        end_ts_ms=load_end_ms,
    )
    from sigforge.layer7_evolution.research.gianluca_wave_expectancy.simulator import _file_sha256

    store_hashes: dict[str, str] = {}
    for lbl, pth in sorted(dataset.store_paths.items()):
        dig = _file_sha256(pth)
        if dig is not None:
            store_hashes[str(lbl)] = dig
    print(f"[ablation] Loaded dataset & hashed stores in {time.perf_counter() - t0:.1f}s. Running pass 1...", file=sys.stderr, flush=True)

    t1 = time.perf_counter()
    suite = run_expectancy_ablation_suite(
        dataset,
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
    print(f"[ablation] Pass 1 finished in {time.perf_counter() - t1:.1f}s (sha256={suite['suite_sha256'][:12]}).", file=sys.stderr, flush=True)

    envelope = adapt_exploratory_result(suite["primary_full_result"])
    replay_match: bool | None = None
    replay_envelope = None
    if args.verify_replay:
        t2 = time.perf_counter()
        print("[ablation] Running independent pass 2 for deterministic replay verification...", file=sys.stderr, flush=True)
        suite_replay = run_expectancy_ablation_suite(
            dataset,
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
        print(f"[ablation] Pass 2 finished in {time.perf_counter() - t2:.1f}s (replay_match={replay_match}).", file=sys.stderr, flush=True)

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
