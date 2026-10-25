"""Replay stored alpha validations under per-period vs annualized Sharpe (HG-AUDIT-1025-05).

Input for the Human Gate that sets the annualized thresholds: for every
``alpha_validation`` row in the evaluation ledgers it recomputes

- the gate's current input: per-period Sharpe and Calmar of ``window_returns``
  (what ``ValidationPolicy.sharpe_min = 1.0`` / ``calmar_min = 0.5`` judge today);
- annualized Sharpe / Calmar on non-overlapping samples
  (``scorecard.annualized_metrics``), when the return horizon and the sample
  spacing are known; otherwise UNKNOWN, never guessed;

and reports which validations pass under the current rule and under each
candidate annualized threshold. Read-only: ledgers are opened read-only and
nothing is written except ``--out``.

Usage:
    python scripts/research/sharpe_unit_replay.py --out data/research/sharpe_unit_replay.json
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer2_forecast.risk_metrics import calmar, max_drawdown, sharpe
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import annualized_metrics

CANDIDATE_ANNUALIZED_SHARPE = (0.5, 1.0, 1.5, 2.0)
_HOURS = re.compile(r"^(\d+(?:\.\d+)?)\s*([hd])$")


def _horizon_hours(horizon: str) -> float | None:
    """'4h' / '1d' only; a bare number has no unit (bars? hours?) and stays unknown."""
    match = _HOURS.match(str(horizon or "").strip().lower())
    if not match:
        return None
    value, unit = float(match.group(1)), match.group(2)
    return value * (24 if unit == "d" else 1)


def _rows(db: str) -> list[dict]:
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='evaluation_entries'").fetchone():
            return []
        return [json.loads(p) for (p,) in conn.execute(
            "SELECT payload FROM evaluation_entries WHERE kind = 'alpha_validation' ORDER BY id")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", action="append", default=None,
                    help="evaluation ledger db (repeatable); default: data/**/evaluation*.db")
    ap.add_argument("--panel-spacing-hours", type=float, default=4.0,
                    help="sample spacing of factor-panel validations (equal_weight_cross_sectional window "
                         "returns, one per panel timestamp; the universe contract timeframe is 4h)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    ledgers = args.ledger or sorted(set(glob.glob("data/**/*evaluation*.db", recursive=True)))
    policy = ValidationPolicy()
    rows = []
    returns_seen: list[list[float]] = []
    for db in ledgers:
        for ev in _rows(db):
            returns = [float(r) for r in (ev.get("window_returns") or [])]
            if len(returns) < 2:
                continue
            panel = str(ev.get("window_returns_source", "")).startswith("equal_weight_cross_sectional")
            spacing = args.panel_spacing_hours if panel else None
            mdd = max_drawdown(returns)
            per_period_sharpe = sharpe(returns)
            per_period_calmar = calmar(annualized_return=sum(returns) / len(returns), max_dd=mdd) if mdd else None
            ann = annualized_metrics(returns, horizon_hours=_horizon_hours(ev.get("horizon", "")),
                                     spacing_hours=spacing)
            returns_seen.append(returns)
            rows.append({
                "ledger": db,
                "hypothesis_id": ev.get("hypothesis_id"),
                "factor_id": ev.get("factor_id"),
                "horizon": ev.get("horizon"),
                "window_returns_source": ev.get("window_returns_source"),
                "samples": len(returns),
                "recorded_verdict": ev.get("verdict_status"),
                "per_period": {"sharpe": per_period_sharpe, "calmar": per_period_calmar, "max_dd": mdd},
                "current_rule_risk_pass": (
                    per_period_sharpe is not None and per_period_sharpe >= policy.sharpe_min
                    and mdd <= policy.max_dd_max
                    and per_period_calmar is not None and per_period_calmar >= policy.calmar_min
                ),
                "annualized": ann,
                "candidate_sharpe_pass": {
                    str(t): (None if ann["sharpe_annualized"] is None else ann["sharpe_annualized"] >= t)
                    for t in CANDIDATE_ANNUALIZED_SHARPE
                },
            })

    known = [r for r in rows if r["annualized"]["basis"] != "UNKNOWN"]
    # Different hypotheses with byte-identical window returns: the risk metrics then
    # cannot depend on the hypothesis (equal-weight cross-sectional mean = market).
    by_returns: dict[str, set[str]] = {}
    for r, ev_returns in zip(rows, returns_seen):
        by_returns.setdefault(json.dumps(ev_returns), set()).add(f"{r['hypothesis_id']}:{r['factor_id']}")
    identical = [sorted(g) for g in by_returns.values() if len(g) > 1]
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "decision": "HG-AUDIT-1025-05",
        "current_policy": {"sharpe_min_per_period": policy.sharpe_min, "max_dd_max": policy.max_dd_max,
                           "calmar_min_per_period": policy.calmar_min},
        "ledgers": ledgers,
        "validations": len(rows),
        "with_known_frequency": len(known),
        "current_rule_risk_pass": sum(r["current_rule_risk_pass"] for r in rows),
        "candidate_sharpe_pass": {
            str(t): sum(1 for r in known if r["candidate_sharpe_pass"][str(t)]) for t in CANDIDATE_ANNUALIZED_SHARPE
        },
        "hypotheses_with_identical_window_returns": identical,
        "rows": rows,
        "note": ("Replay input for the threshold Human Gate; ValidationPolicy is unchanged. "
                 "Too few stored validations make any threshold choice weakly supported. "
                 "Factor-panel window returns are the equal-weight cross-sectional mean forward "
                 "return (validation_runner.factor_window_returns), i.e. the market, not the factor: "
                 "identical returns across hypotheses show the risk gate cannot tell factors apart."),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        ann = r["annualized"]["sharpe_annualized"]
        print(f"{r['hypothesis_id']:6s} h={r['horizon']!s:4s} n={r['samples']:4d} "
              f"per-period sharpe={r['per_period']['sharpe']:+.4f} current-rule-pass={r['current_rule_risk_pass']} "
              f"annualized={'UNKNOWN' if ann is None else f'{ann:+.3f}'}")
    for group in identical:
        print(f"IDENTICAL window_returns across hypotheses: {group}")
    print(f"validations={len(rows)} known-frequency={len(known)} wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
