from __future__ import annotations

from datetime import datetime
from statistics import median

from sigforge.core.config.settings import AnalysisProfileSettings
from sigforge.layer2_factor.ic_profile import horizon_hours
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.schema import PortfolioBacktestPeriod, PortfolioBacktestResult
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_forecast.risk_metrics import sharpe as sharpe_ratio

# Crypto trades every calendar day, so a year is 365 x 24 hours (not 252 sessions).
_HOURS_PER_YEAR = 365.0 * 24.0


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


def _ts_hours(ts: str) -> float | None:
    try:
        return datetime.fromisoformat(ts).timestamp() / 3600.0
    except ValueError:
        return None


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
    try:
        hold_hours = horizon_hours(horizon)
    except ValueError:
        return PortfolioBacktestResult(
            profile=profile_name,
            horizon=horizon,
            window_days=window_days,
            top_k=top_k,
            turnover_cost_bps=turnover_cost_bps,
            message=f"invalid horizon: {horizon!r}",
        )
    timestamps = store.list_recent_timestamps(exchange=exchange, limit=window_days)
    periods: list[PortfolioBacktestPeriod] = []
    prev_holdings: set[str] = set()
    equity = 1.0
    equity_curve: list[dict[str, float | str]] = []
    gross_returns: list[float] = []
    net_returns: list[float] = []
    turnovers: list[float] = []
    rebalance_hours: list[float] = []

    for ts in timestamps:
        at = _ts_hours(ts)
        if at is not None and rebalance_hours and at - rebalance_hours[-1] < hold_hours:
            # The previous holding period has not ended; compounding this ts's
            # forward return as well would count the overlapping hours twice.
            continue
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
        if at is not None:
            rebalance_hours.append(at)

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
    # Annualize by the observed rebalance spacing (one return per holding period).
    spacing = [b - a for a, b in zip(rebalance_hours, rebalance_hours[1:])]
    period_hours = median(spacing) if spacing else hold_hours
    periods_per_year = _HOURS_PER_YEAR / period_hours if period_hours > 0 else None
    sharpe = sharpe_ratio(net_returns, periods_per_year=periods_per_year) if periods_per_year else None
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
        periods_per_year=periods_per_year,
        max_drawdown=_max_drawdown(eq_vals),
        mean_turnover=sum(turnovers) / n,
        equity_curve=equity_curve,
        period_details=periods[-20:],
    )
