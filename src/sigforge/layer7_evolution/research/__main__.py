"""Reproducible PHASE 10B evaluation command.

Run: ``python -m sigforge.layer7_evolution.research``

Evaluates the pre-registered hypothesis catalog on the deterministic SOL/USDT
1h dataset at horizons 6/12/24 with the canonical cost model, purged
non-overlapping walk-forward windows, bootstrap CIs, and anti-overfitting
splits. Writes ``data/phase10b_research/results.json``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sigforge.layer7_evolution.research.hypotheses import builtin_hypotheses_for_horizon
from sigforge.layer7_evolution.research.validation import (
    HypothesisEvidence,
    load_funding_aligned,
    load_sol_bars,
    run_catalog_validation,
)



def _flag(name: str, legacy: str) -> bool:
    """Semantic CLI switch; ``legacy`` is the old stage-named alias (still accepted)."""
    return name in sys.argv or legacy in sys.argv

def _serialize(evidence: HypothesisEvidence) -> dict:
    e = evidence
    return {
        "hypothesis_id": e.hypothesis_id,
        "symbol": e.symbol,
        "horizon": e.horizon,
        "cost_bps": e.cost_bps,
        "certified": e.certified,
        "certification_reasons": list(e.certification_reasons),
        "net_ci_low_bps": e.net_ci_low_bps,
        "in_sample": _result(e.is_result),
        "out_of_sample": _result(e.oos_result),
        "degraded_oos": _result(e.degraded_oos_result),
        "cost_stressed_oos": _result(e.cost_stressed_oos),
    }


def _result(r) -> dict:
    return {
        "sample_count": r.sample_count,
        "signal_count": r.signal_count,
        "gross_edge_bps": r.gross_edge_bps,
        "net_edge_bps": r.net_edge_bps,
        "ci_low_bps": r.ci_low_bps,
        "ci_high_bps": r.ci_high_bps,
        "win_rate": r.win_rate,
        "profit_factor": r.profit_factor,
        "max_drawdown_bps": r.max_drawdown_bps,
        "per_trade_sharpe": r.per_trade_sharpe,
        "tail_loss_bps": r.tail_loss_bps,
        "turnover": r.turnover,
        "long_count": r.long_count,
        "short_count": r.short_count,
        "long_net_bps": r.long_net_bps,
        "short_net_bps": r.short_net_bps,
        "regime_breakdown": r.regime_breakdown,
    }


def main() -> None:
    snapshot_dir = None
    snapshot_manifest_id = None
    if "--snapshot" in sys.argv:
        idx = sys.argv.index("--snapshot")
        if idx + 1 >= len(sys.argv):
            raise SystemExit("--snapshot requires a directory")
        snapshot_dir = sys.argv[idx + 1]
        from sigforge.layer7_evolution.research.snapshot import (
            ensure_snapshot_required,
            load_snapshot_manifest,
        )

        snapshot_dir = ensure_snapshot_required(snapshot_dir)
        snapshot_manifest_id = load_snapshot_manifest(snapshot_dir)["fingerprint"]
    else:
        from sigforge.layer7_evolution.research.snapshot import ensure_snapshot_required

        ensure_snapshot_required(None)
    if _flag("--threshold-calibration", "--wave2d"):
        from sigforge.layer7_evolution.research.regime_threshold_calibration import run_threshold_calibration_evaluation

        results = run_threshold_calibration_evaluation(
            snapshot_dir=snapshot_dir,
            snapshot_manifest_id=snapshot_manifest_id,
        )
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    if _flag("--funding-rank-carry", "--wave2c"):
        from sigforge.layer7_evolution.research.funding_rank_carry import run_funding_rank_carry_evaluation

        results = run_funding_rank_carry_evaluation(
            snapshot_dir=snapshot_dir,
            snapshot_manifest_id=snapshot_manifest_id,
        )
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    if _flag("--cost-sensitivity", "--wave2b"):
        from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import run_cost_sensitivity_evaluation

        results = run_cost_sensitivity_evaluation(
            snapshot_dir=snapshot_dir,
            snapshot_manifest_id=snapshot_manifest_id,
        )
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    if _flag("--regime-mean-reversion", "--wave2a"):
        from sigforge.layer7_evolution.research.regime_mean_reversion import run_regime_mean_reversion_evaluation

        results = run_regime_mean_reversion_evaluation(
            snapshot_dir=snapshot_dir,
            snapshot_manifest_id=snapshot_manifest_id,
        )
        print(json.dumps(results, indent=2, sort_keys=True))
        return
    bars = load_sol_bars()
    funding = load_funding_aligned(bars)
    out: dict = {
        "dataset": {
            "symbol": "SOL/USDT",
            "timeframe": "1h",
            "bars": len(bars),
            "window": "2020-09-14/2026-08-16",
            "cost_model": "canonical-v1",
            "oos_frac": 0.6,
            "purge": "horizon",
            "embargo": "max(horizon, 1% of bars)",
        },
        "hypotheses": {},
    }
    for horizon in (6, 12, 24):
        evidence = run_catalog_validation(
            builtin_hypotheses_for_horizon(horizon),
            bars=bars,
            funding=funding,
        )
        out["hypotheses"][str(horizon)] = [_serialize(e) for e in evidence]

    target = Path("data/phase10b_research/results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
