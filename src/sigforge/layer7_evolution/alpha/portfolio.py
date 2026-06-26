from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

from sigforge.layer5_execution.bridge.whitelist import WhitelistSnapshot
from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class SymbolAlphaRow:
    symbol: str
    weight: float
    mean_alpha_bps: float | None
    mean_excess_bps: float | None
    trade_count: int


@dataclass
class FactorAttributionRow:
    factor_id: str
    weight: float
    mean_value: float | None


@dataclass
class PortfolioAlphaSummary:
    symbol_count: int
    weighting: str
    mean_alpha_bps: float | None
    benchmark_return_bps: float | None
    excess_alpha_bps: float | None
    per_symbol: list[SymbolAlphaRow] = field(default_factory=list)
    factor_attribution: list[FactorAttributionRow] = field(default_factory=list)
    message: str = ""


def _live_alpha_by_symbol(ledger: EvaluationLedger, *, limit: int = 2000) -> dict[str, list[dict]]:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT symbol, payload FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    grouped: dict[str, list[dict]] = {}
    for symbol, payload_json in rows:
        payload = json.loads(payload_json)
        grouped.setdefault(symbol, []).append(payload)
    return grouped


def _weights_from_whitelist(snapshot: WhitelistSnapshot | None, symbols: list[str]) -> dict[str, float]:
    if snapshot and snapshot.entries:
        scores: dict[str, float] = {}
        for entry in snapshot.entries:
            if entry.symbol not in symbols:
                continue
            score = abs(entry.composite_score) if entry.composite_score is not None else 1.0
            scores[entry.symbol] = max(score, 1e-6)
        if scores:
            total = sum(scores.values())
            return {sym: val / total for sym, val in scores.items()}
    if not symbols:
        return {}
    w = 1.0 / len(symbols)
    return {sym: w for sym in symbols}


def build_portfolio_alpha_summary(
    ledger: EvaluationLedger,
    *,
    whitelist: WhitelistSnapshot | None = None,
    benchmark_return_bps: float | None = None,
    factor_panel: dict[str, dict[str, float]] | None = None,
    profile_weights: dict[str, float] | None = None,
) -> PortfolioAlphaSummary:
    grouped = _live_alpha_by_symbol(ledger)
    if whitelist and whitelist.entries:
        symbols = [e.symbol for e in whitelist.entries if e.symbol in grouped]
        if not symbols:
            symbols = [e.symbol for e in whitelist.entries]
    else:
        symbols = list(grouped.keys())

    if not symbols:
        return PortfolioAlphaSummary(
            symbol_count=0,
            weighting="score" if whitelist and whitelist.entries else "equal",
            mean_alpha_bps=None,
            benchmark_return_bps=benchmark_return_bps,
            excess_alpha_bps=None,
            message="no live_alpha samples for portfolio",
        )

    weights = _weights_from_whitelist(whitelist, symbols)
    weighting = "score" if whitelist and whitelist.entries else "equal"

    per_symbol: list[SymbolAlphaRow] = []
    weighted_alpha = 0.0
    weighted_excess = 0.0
    alpha_mass = 0.0
    excess_mass = 0.0

    for symbol in symbols:
        rows = grouped.get(symbol, [])
        alphas = [float(r["alpha_bps"]) for r in rows if "alpha_bps" in r]
        excesses = [float(r["excess_alpha_bps"]) for r in rows if r.get("excess_alpha_bps") is not None]
        mean_alpha = sum(alphas) / len(alphas) if alphas else None
        mean_excess = sum(excesses) / len(excesses) if excesses else None
        weight = weights.get(symbol, 0.0)
        per_symbol.append(
            SymbolAlphaRow(
                symbol=symbol,
                weight=weight,
                mean_alpha_bps=mean_alpha,
                mean_excess_bps=mean_excess,
                trade_count=len(rows),
            )
        )
        if mean_alpha is not None and weight > 0:
            weighted_alpha += weight * mean_alpha
            alpha_mass += weight
        if mean_excess is not None and weight > 0:
            weighted_excess += weight * mean_excess
            excess_mass += weight

    portfolio_alpha = weighted_alpha / alpha_mass if alpha_mass else None
    portfolio_excess = weighted_excess / excess_mass if excess_mass else None
    if portfolio_excess is None and portfolio_alpha is not None and benchmark_return_bps is not None:
        portfolio_excess = portfolio_alpha - benchmark_return_bps

    factor_attribution: list[FactorAttributionRow] = []
    if factor_panel and profile_weights:
        totals: dict[str, list[float]] = {}
        for symbol, weight in weights.items():
            fac = factor_panel.get(symbol, {})
            for fid, w in profile_weights.items():
                if fid not in fac:
                    continue
                totals.setdefault(fid, []).append(weight * fac[fid])
        for fid, w in profile_weights.items():
            vals = totals.get(fid, [])
            factor_attribution.append(
                FactorAttributionRow(
                    factor_id=fid,
                    weight=w,
                    mean_value=sum(vals) / len(vals) if vals else None,
                )
            )
        factor_attribution.sort(key=lambda r: abs(r.weight * (r.mean_value or 0.0)), reverse=True)

    return PortfolioAlphaSummary(
        symbol_count=len(per_symbol),
        weighting=weighting,
        mean_alpha_bps=portfolio_alpha,
        benchmark_return_bps=benchmark_return_bps,
        excess_alpha_bps=portfolio_excess,
        per_symbol=per_symbol,
        factor_attribution=factor_attribution,
    )


def portfolio_alpha_to_dict(summary: PortfolioAlphaSummary) -> dict:
    return {
        "symbol_count": summary.symbol_count,
        "weighting": summary.weighting,
        "mean_alpha_bps": summary.mean_alpha_bps,
        "benchmark_return_bps": summary.benchmark_return_bps,
        "excess_alpha_bps": summary.excess_alpha_bps,
        "message": summary.message,
        "per_symbol": [
            {
                "symbol": row.symbol,
                "weight": row.weight,
                "mean_alpha_bps": row.mean_alpha_bps,
                "mean_excess_bps": row.mean_excess_bps,
                "trade_count": row.trade_count,
            }
            for row in summary.per_symbol
        ],
        "factor_attribution": [
            {
                "factor_id": row.factor_id,
                "weight": row.weight,
                "mean_value": row.mean_value,
            }
            for row in summary.factor_attribution
        ],
    }
