"""Sprint 2B: Monte Carlo / stress risk evidence (read-only research layer).

Consumes a PnL pct series (e.g. EvaluationLedger live_alpha / paper_alpha)
and produces deterministic Monte Carlo max-drawdown / VaR / CVaR plus fixed
shock stress scenarios. Never touches risk execution (RiskStateService /
KillSwitch / limits) — evidence only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[idx]


def _path_max_drawdown(returns: np.ndarray) -> float:
    equity = np.cumprod(1.0 + returns)
    peak = np.maximum.accumulate(equity)
    dd = equity / peak - 1.0
    return float(dd.min())


def run_monte_carlo(
    pnl_pcts: list[float],
    *,
    n_paths: int = 2000,
    seed: int = 42,
    confidence: float = 0.95,
) -> dict[str, float | int]:
    """Bootstrap MC over the observed PnL series -> drawdown/VaR/CVaR."""
    if not pnl_pcts:
        return {
            "n_samples": 0,
            "n_paths": 0,
            "mc_max_drawdown_p95": 0.0,
            "mc_var_95": 0.0,
            "mc_cvar_95": 0.0,
        }
    rng = np.random.default_rng(seed)
    arr = np.asarray(pnl_pcts, dtype=float)
    paths = rng.choice(arr, size=(n_paths, len(arr)), replace=True)
    drawdowns = [_path_max_drawdown(p) for p in paths]
    terminal = np.prod(1.0 + paths, axis=1) - 1.0
    var = float(np.percentile(terminal, (1.0 - confidence) * 100.0))
    tail = terminal[terminal <= var]
    cvar = float(tail.mean()) if tail.size else var
    return {
        "n_samples": len(arr),
        "n_paths": n_paths,
        "mc_max_drawdown_p95": float(_percentile(drawdowns, confidence)),
        "mc_var_95": var,
        "mc_cvar_95": cvar,
    }


def stress_scenarios(
    pnl_pcts: list[float],
    shocks: tuple[float, ...] = (-0.05, -0.10, -0.20, -0.30),
) -> dict[str, float]:
    """Deterministic shock scenarios: expected drawdown under each shock."""
    if not pnl_pcts:
        return {f"{s:.2f}": 0.0 for s in shocks}
    base = float(np.mean(pnl_pcts))
    out: dict[str, float] = {}
    for shock in shocks:
        exposed = max(0.0, base + shock)
        out[f"{shock:.2f}"] = min(0.0, -exposed)
    return out


def build_risk_evidence(
    pnl_pcts: list[float],
    *,
    n_paths: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Combined risk evidence report (MC + stress)."""
    mc = run_monte_carlo(pnl_pcts, n_paths=n_paths, seed=seed)
    stress = stress_scenarios(pnl_pcts)
    expected_dd = float(
        np.mean(pnl_pcts) if pnl_pcts else 0.0
    )
    return {
        **mc,
        "expected_drawdown": min(0.0, expected_dd),
        "stress": stress,
        "evidence_only": True,
    }


def pnls_from_ledger(ledger: Any, *, kinds: tuple[str, ...] = ("live_alpha", "paper_alpha")) -> list[float]:
    """Extract pnl_pct series from evaluation ledger records (read-only)."""
    out: list[float] = []
    for kind in kinds:
        for rec in ledger.by_kind(kind) or []:
            payload = rec.get("payload") or {}
            value = payload.get("pnl_pct")
            if isinstance(value, (int, float)):
                out.append(float(value))
    return out
