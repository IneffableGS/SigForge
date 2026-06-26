from __future__ import annotations

import math

from sigforge.core.config.settings import AnalysisProfileSettings
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.schema import PortfolioBacktestPeriod, PortfolioBacktestResult
from sigforge.layer2_factor.store import FactorPanelStore


def _max_drawdown(equity: list[float]) -> float:
    if len(equity) < 2:
        return 0.0
    peak = equity[0]
    max_dd = 0.0
    for val in equity:
        peak = max(peak, val)
        if peak > 0:
            dd = (peak - val) / peak
            max_dd = max(max_dd, dd)
    return max_dd


def _turnover(prev: set[str], curr: set[str]) -> float:
    if not prev and not curr:
        return 0.0
    union = prev | curr
    if not union:
        return 0.0
    changed = len(prev.symmetric_difference(curr))
    return changed / len(union)


def run_portfolio_backtest(
    store: FactorPanelStore,
    *,
    exchange: str,
    profile: AnalysisProfileSettings,
    profile_name: str,
    horizon: str,
    window_days: int,
    top_k: int,
    turnover_cost_bps: float = 5.0,
    timeframe: str = "1h",
) -> PortfolioBacktestResult:
    timestamps = store.list_timestamps(exchange=exchange, limit=window_days, ascending=True)
    periods: list[PortfolioBacktestPeriod] = []
    prev_holdings: set[str] = set()
    equity = 1.0
    equity_curve: list[dict[str, float | str]] = []
    gross_returns: list[float] = []
    net_returns: list[float] = []
    turnovers: list[float] = []

    for ts in timestamps:
        panel = store.load_panel(ts=ts, exchange=exchange)
        forward = store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        if len(panel) < top_k or len(forward) < top_k:
            continue

        ranked = rank_panel(
            panel,
            weights=profile.factor_weights,
            profile=profile_name,
            ts=ts,
            timeframe=timeframe,
            top=top_k,
        )
        holdings = [row.symbol for row in ranked.rows if row.symbol in forward]
        if not holdings:
            continue

        gross = sum(forward[sym] for sym in holdings) / len(holdings)
        turn = _turnover(prev_holdings, set(holdings))
        cost = turn * (turnover_cost_bps / 10_000.0)
        net = gross - cost

        equity *= 1.0 + net
        gross_returns.append(gross)
        net_returns.append(net)
        turnovers.append(turn)
        equity_curve.append({"ts": ts, "equity": equity})
        periods.append(
            PortfolioBacktestPeriod(
                ts=ts,
                holdings=holdings,
                gross_return=gross,
                net_return=net,
                turnover=turn,
                equity=equity,
            )
        )
        prev_holdings = set(holdings)

    n = len(net_returns)
    if n == 0:
        return PortfolioBacktestResult(
            profile=profile_name,
            horizon=horizon,
            window_days=window_days,
            top_k=top_k,
            turnover_cost_bps=turnover_cost_bps,
            periods=0,
            message="insufficient factor panel history; run factor compute repeatedly",
        )

    mean_net = sum(net_returns) / n
    std_net = math.sqrt(sum((r - mean_net) ** 2 for r in net_returns) / max(n - 1, 1)) if n > 1 else 0.0
    sharpe = (mean_net / std_net * math.sqrt(252)) if std_net > 0 else None
    eq_vals = [p["equity"] for p in equity_curve]

    return PortfolioBacktestResult(
        profile=profile_name,
        horizon=horizon,
        window_days=window_days,
        top_k=top_k,
        turnover_cost_bps=turnover_cost_bps,
        periods=n,
        total_return=equity - 1.0,
        mean_period_return=mean_net,
        sharpe=sharpe,
        max_drawdown=_max_drawdown(eq_vals),
        mean_turnover=sum(turnovers) / n,
        equity_curve=equity_curve,
        period_details=periods[-20:],
    )
