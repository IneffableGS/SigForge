"""EP1 P0 — pre-migration baseline capture (current validation path).

Runs the CURRENT validation path (build_factor_report / OrderbookAlphaEvaluator /
evaluate_gate) on a deterministic seeded factor panel and records verdicts,
raw IC series and window returns for the baseline hypothesis set.

The artifact (docs/audit/parity_baseline/baseline_v0.json) is the "before"
side of the EP1 parity comparison; the same inputs must produce identical
verdicts after the generic hypothesis validation migration, with any flip
explained in validation_migration_parity_report.md.

Deterministic: seed fixed (random.Random(42)); reruns produce identical JSON.
The seed DB (baseline_seed.db) is kept as a reproducible artifact for the
post-migration replay.

Usage:
    .venv/Scripts/python.exe scripts/ep1_capture_baseline.py
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.governance import evaluate_gate
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.orderbook_alpha import (
    ORDERBOOK_HYPOTHESIS_ID,
    OrderbookAlphaEvaluator,
)
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard

SEED = 42
N_TS = 220          # >= WINDOW_DAYS, so list_timestamps returns >= 210 points
N_SYMS = 10
HORIZON = "4h"
WINDOW_DAYS = 210   # >= gate default min_sample_n (200) so verdicts are not all "backlog"
WINDOW_RETURNS = [0.01, 0.012, -0.003, 0.015, 0.01] * (WINDOW_DAYS // 5)  # fixed series with drawdowns; factor path has no canonical window_returns yet
EXCHANGE = "binance"
IS_OOS = "OOS"

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "docs" / "audit" / "parity_baseline"


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def seed_panel(store: FactorPanelStore) -> list[float]:
    """Seed a deterministic factor panel (mirrors tests/test_factor_research.py)."""
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(N_SYMS)]
    # NOTE: window_returns come from the fixed WINDOW_RETURNS constant, not from seed
    for t in range(N_TS):
        ts = _make_ts(t)
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {
                "return_7d": factor_val,
                "funding_rate": factor_val * 0.5,
                "volatility_20d": float(i),
                "noise_factor": rng.gauss(0.0, 1.0),
            }
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})
    return None


def capture_factor_path(
    *,
    hypothesis_id: str,
    name: str,
    expected_direction: str,
    source: str,
    factor_id: str,
    store: FactorPanelStore,
    window_returns: list[float],
    ic_transform=None,
    note: str = "",
) -> dict:
    """Current factor path: build_factor_report -> scorecard -> evaluate_gate."""
    report = build_factor_report(
        store,
        exchange=EXCHANGE,
        factor_id=factor_id,
        horizon=HORIZON,
        window_days=WINDOW_DAYS,
        include_ic_series=True,
    )
    ics = [p.ic for p in report.ic_series]
    if ic_transform is not None:
        ics = [ic_transform(x) for x in ics]
    card = build_scorecard(
        hypothesis_id=hypothesis_id,
        ics=ics,
        window_returns=window_returns[: len(ics)],
        is_oos=IS_OOS,
    )
    verdict = evaluate_gate(card)
    return {
        "hypothesis_id": hypothesis_id,
        "name": name,
        "expected_direction": expected_direction,
        "source": source,
        "path": "factor_panel",
        "factor_id": factor_id,
        "ic_series": [{"ts": p.ts, "ic": p.ic} for p in report.ic_series],
        "ic_series_derived": "negation of factor IC" if ic_transform else "as computed",
        "window_returns": window_returns[: len(ics)],
        "scorecard": {
            "ic_mean": card.ic_mean,
            "ic_ir": card.ic_ir,
            "sharpe": card.sharpe,
            "max_dd": card.max_dd,
            "calmar": card.calmar,
            "stability": card.stability,
            "decay": card.decay,
            "execution_quality": card.execution_quality,
            "sample_n": card.sample_n,
            "is_oos": card.is_oos,
        },
        "gate_verdict": {
            "status": verdict.status,
            "failed_checks": verdict.failed_checks,
            "missing_metrics": verdict.missing_metrics,
        },
        "report_message": report.message,
        "note": note,
    }


def capture_orderbook_path(hyp: dict, window_returns: list[float]) -> dict:
    """Current orderbook path (test-mode only per migration report): OrderbookAlphaEvaluator."""
    evaluator = OrderbookAlphaEvaluator()
    ics = [0.05, 0.04, 0.06, 0.03, 0.05] * 50   # 250 samples, positive; monotone returns -> max_dd=0 -> calmar=None -> backlog (current behavior)
    returns = [0.01, 0.02, 0.015, 0.01, 0.02] * 50
    card, verdict = evaluator.evaluate(ics=ics, window_returns=returns, is_oos=IS_OOS)
    return {
        "hypothesis_id": hyp["hypothesis_id"],
        "name": hyp["name"],
        "expected_direction": hyp["expected_direction"],
        "source": hyp["source"],
        "path": "orderbook_evaluator (test-mode only)",
        "factor_id": "ob_imbalance",
        "ic_series": [{"ts": f"seed-{i}", "ic": v} for i, v in enumerate(ics)],
        "ic_series_derived": "deterministic synthetic (matches test_orderbook_alpha)",
        "window_returns": returns,
        "scorecard": {
            "ic_mean": card.ic_mean,
            "ic_ir": card.ic_ir,
            "sharpe": card.sharpe,
            "max_dd": card.max_dd,
            "calmar": card.calmar,
            "stability": card.stability,
            "decay": card.decay,
            "execution_quality": card.execution_quality,
            "sample_n": card.sample_n,
            "is_oos": card.is_oos,
        },
        "gate_verdict": {
            "status": verdict.status,
            "failed_checks": verdict.failed_checks,
            "missing_metrics": verdict.missing_metrics,
        },
        "report_message": "",
        "note": "current orderbook evaluator is production-unwired; IC input is hand-built per test path; backlog is current-path behavior (calmar undefined at zero drawdown)",
        "window_returns_note": "not derived from panel (orderbook path has no panel)",
    }


def _hyp_to_dict(hyp) -> dict:
    return {
        "hypothesis_id": hyp.hypothesis_id,
        "name": hyp.name,
        "source": hyp.source,
        "expected_direction": hyp.expected_direction,
        "effective_regime": hyp.effective_regime,
        "falsifiable_ic_range": list(hyp.falsifiable_ic_range),
        "invalidation_condition": hyp.invalidation_condition,
        "status": hyp.status,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    store = FactorPanelStore(out / "baseline_seed.db")
    seed_panel(store)
    window_returns = list(WINDOW_RETURNS)

    registry = HypothesisRegistry()
    h01 = registry.get("H01")
    h02 = registry.get("H02")

    entries = [
        capture_factor_path(
            hypothesis_id="H01",
            name=h01.name if h01 else "Funding Extreme Mean Reversion",
            expected_direction=h01.expected_direction if h01 else "long",
            source=h01.source if h01 else "funding_zscore",
            factor_id="funding_rate",  # panel proxy; registry source=funding_zscore
            store=store,
            window_returns=window_returns,
            note="registry source funding_zscore mapped to panel factor funding_rate (source_alias)",
        ),
        capture_factor_path(
            hypothesis_id="R1",
            name="Momentum continuation (representative factor)",
            expected_direction="long",
            source="return_7d",
            factor_id="return_7d",
            store=store,
            window_returns=window_returns,
            note="representative positive-IC factor baseline",
        ),
        capture_factor_path(
            hypothesis_id="R2",
            name="Noise factor (IC-threshold kill path)",
            expected_direction="long",
            source="noise_factor",
            factor_id="noise_factor",
            store=store,
            window_returns=window_returns,
            note="factor uncorrelated with forward returns; IC~0 -> expected killed via ic_mean threshold",
        ),
        capture_factor_path(
            hypothesis_id="S1",
            name="Short-bias probe (direction-blind probe)",
            expected_direction="short",
            source="funding_rate_neg",
            factor_id="funding_rate",
            store=store,
            window_returns=window_returns,
            ic_transform=lambda x: -x,
            note="PROBE: current gate is direction-blind positive-threshold; "
                 "strong negative IC on a SHORT hypothesis is expected to be killed "
                 "(documents pre-migration behavior for parity report)",
        ),
        capture_orderbook_path(
            _hyp_to_dict(h02) if h02 else {
                "hypothesis_id": ORDERBOOK_HYPOTHESIS_ID,
                "name": "Orderbook Imbalance Momentum",
                "expected_direction": "long",
                "source": "ob_imbalance",
            },
            window_returns,
        ),
    ]

    baseline = {
        "meta": {
            "freeze": "A2 v0.1",
            "adr": "ADR-EP1 v0.2",
            "purpose": "EP1 P0 pre-migration baseline (current validation path)",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "script": "scripts/ep1_capture_baseline.py",
            "seed": {"rng": "random.Random(42)", "n_ts": N_TS, "n_syms": N_SYMS},
            "params": {"exchange": EXCHANGE, "horizon": HORIZON, "window_days": WINDOW_DAYS, "is_oos": IS_OOS},
            "gate_defaults": {"min_sample_n": 200, "ic_mean_min": 0.02, "ic_ir_min": 0.3},
        },
        "registry": {
            "H01": _hyp_to_dict(h01) if h01 else None,
            "H02": _hyp_to_dict(h02) if h02 else None,
        },
        "hypotheses": entries,
    }

    json_path = out / "baseline_v0.json"
    json_path.write_text(json.dumps(baseline, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_summary(out, baseline)
    print(f"baseline written: {json_path}")
    for e in entries:
        v = e["gate_verdict"]["status"]
        print(f"  {e['hypothesis_id']:4} {e['path'][:34]:34} n={e['scorecard']['sample_n']:3} "
              f"ic_mean={e['scorecard']['ic_mean']}  -> {v}")
    return 0


def _write_summary(out: Path, baseline: dict) -> None:
    lines = [
        "# EP1 P0 — Pre-Migration Baseline (current validation path)",
        "",
        "> Freeze: A2 v0.1 · ADR-EP1 v0.2 · Generated by `scripts/ep1_capture_baseline.py`",
        "",
        "确定性种子 panel（`random.Random(42)`，220 timestamps × 10 symbols）。",
        "Gate 默认参数：`min_sample_n=200`、`ic_mean_min=0.02`、`ic_ir_min=0.3`。",
        "",
        "| ID | Name | Direction | Path | n | IC mean | IR | Verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in baseline["hypotheses"]:
        s = e["scorecard"]
        ic = "n/a" if s["ic_mean"] is None else f"{s['ic_mean']:.4f}"
        ir = "n/a" if s["ic_ir"] is None else f"{s['ic_ir']:.4f}"
        lines.append(
            f"| {e['hypothesis_id']} | {e['name']} | {e['expected_direction']} | "
            f"{e['path']} | {s['sample_n']} | {ic} | {ir} | {e['gate_verdict']['status']} |"
        )
    lines.append("")
    for e in baseline["hypotheses"]:
        if e.get("note"):
            lines.append(f"- **{e['hypothesis_id']}** note: {e['note']}")
    lines.append("")
    lines.append("完整数据（含原始 IC 序列、window returns）：`baseline_v0.json`。")
    (out / "baseline_v0_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())


