"""Time-varying rules/fees/margin adapter, multi-segment fold replay, and pair primary statistics.

Extends the canonical strict event account without altering any SHA-locked
component in ``config/research/cs_mapt_first_pair.json``. Research-only;
never authorizes orders or certification.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import FundingIndex
from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import PerpetualVenueConstraint
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.margin import compute_isolated_liquidation_price
from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory
from sigforge.layer7_evolution.research.paired_diagnostics import exploratory_fdr
from sigforge.layer7_evolution.research.paired_momentum import CASES
from sigforge.layer7_evolution.research.shared_capital_portfolio import AssetBarPanel, SharedPortfolioSpec
from sigforge.layer7_evolution.research.shared_events import SharedExecution, _EventAccount, _Position

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class RuleInterval:
    from_ms: int
    until_ms: int
    available_ms: int
    source_sha256: str
    tick_size: float
    qty_step: float
    min_qty: float
    min_notional: float
    point_value: float

    def __post_init__(self) -> None:
        if (any(type(t) is not int for t in (self.from_ms, self.until_ms, self.available_ms))
                or self.from_ms >= self.until_ms or self.available_ms > self.from_ms
                or not _SHA_RE.match(self.source_sha256)):
            raise ValueError("PAIR_RULE_INTERVAL_INVALID")
        if (not all(math.isfinite(v) for v in (self.tick_size, self.qty_step, self.min_qty,
                                               self.min_notional, self.point_value))
                or any(v <= 0 for v in (self.tick_size, self.qty_step, self.min_qty, self.point_value))
                or self.min_notional < 0):
            raise ValueError("PAIR_RULE_VALUES_INVALID")


@dataclass(frozen=True)
class FeeInterval:
    from_ms: int
    until_ms: int
    available_ms: int
    source_sha256: str
    taker_bps: float

    def __post_init__(self) -> None:
        if (any(type(t) is not int for t in (self.from_ms, self.until_ms, self.available_ms))
                or self.from_ms >= self.until_ms or self.available_ms > self.from_ms
                or not _SHA_RE.match(self.source_sha256)
                or not math.isfinite(self.taker_bps) or not 0 <= self.taker_bps < 10_000):
            raise ValueError("PAIR_FEE_INTERVAL_INVALID")


@dataclass(frozen=True)
class MarginTier:
    notional_cap: float  # upper bound in quote USDT (float('inf') allowed for top tier)
    initial_margin_rate: float
    maintenance_margin_rate: float
    maintenance_amount: float = 0.0
    liquidation_bps: float = 0.0

    def __post_init__(self) -> None:
        if (isinstance(self.notional_cap, bool) or self.notional_cap <= 0 or math.isnan(self.notional_cap)
                or not math.isfinite(self.initial_margin_rate) or not 0 < self.initial_margin_rate <= 1.0
                or not math.isfinite(self.maintenance_margin_rate) or not 0 < self.maintenance_margin_rate < 0.5
                or self.maintenance_margin_rate >= self.initial_margin_rate
                or not math.isfinite(self.maintenance_amount) or self.maintenance_amount < 0
                or not math.isfinite(self.liquidation_bps) or not 0 <= self.liquidation_bps < 10_000):
            raise ValueError("PAIR_MARGIN_TIER_INVALID")


@dataclass(frozen=True)
class MarginInterval:
    from_ms: int
    until_ms: int
    available_ms: int
    source_sha256: str
    margin_mode: str
    leverage: int
    tiers: tuple[MarginTier, ...]

    def __post_init__(self) -> None:
        if (any(type(t) is not int for t in (self.from_ms, self.until_ms, self.available_ms))
                or self.from_ms >= self.until_ms or self.available_ms > self.from_ms
                or not _SHA_RE.match(self.source_sha256)
                or self.margin_mode != "ISOLATED" or type(self.leverage) is not int or self.leverage < 1
                or not self.tiers):
            raise ValueError("PAIR_MARGIN_INTERVAL_INVALID")
        caps = [t.notional_cap for t in self.tiers]
        if any(b <= a for a, b in zip(caps, caps[1:])):
            raise ValueError("PAIR_MARGIN_TIERS_NOT_STRICTLY_INCREASING")

    def tier_for_notional(self, notional: float) -> MarginTier:
        if not math.isfinite(notional) or notional < 0:
            raise ValueError("PAIR_INVALID_NOTIONAL")
        for tier in self.tiers:
            if notional <= tier.notional_cap:
                return tier
        raise ValueError("PAIR_NOTIONAL_EXCEEDS_MARGIN_TIERS")


def validate_contiguous_intervals(
    rows: Sequence[Any], start_ms: int, end_ms: int
) -> tuple[Any, ...]:
    """Verify exact contiguous half-open coverage of ``[start_ms, end_ms)`` without gaps or overlaps."""
    ordered = sorted(rows, key=lambda r: r.from_ms)
    cursor = start_ms
    active: list[Any] = []
    for row in ordered:
        if row.until_ms <= start_ms or row.from_ms >= end_ms:
            continue
        if max(start_ms, row.from_ms) != cursor or row.until_ms <= cursor or row.available_ms > cursor:
            raise ValueError("PAIR_RULE_GAP_OR_OVERLAP")
        active.append(row)
        cursor = min(end_ms, row.until_ms)
    if cursor != end_ms or not active:
        raise ValueError("PAIR_RULE_GAP")
    return tuple(active)


def parse_rule_schedule(raw_rows: Sequence[Mapping[str, Any]], start_ms: int, end_ms: int) -> tuple[RuleInterval, ...]:
    intervals = [
        RuleInterval(
            from_ms=int(r["from_ms"]),
            until_ms=int(r["until_ms"]),
            available_ms=int(r["available_ms"]),
            source_sha256=str(r["source_sha256"]),
            tick_size=float(r["tick_size"]),
            qty_step=float(r["qty_step"]),
            min_qty=float(r["min_qty"]),
            min_notional=float(r["min_notional"]),
            point_value=float(r["point_value"]),
        )
        for r in raw_rows
    ]
    return validate_contiguous_intervals(intervals, start_ms, end_ms)


def parse_fee_schedule(raw_rows: Sequence[Mapping[str, Any]], start_ms: int, end_ms: int) -> tuple[FeeInterval, ...]:
    intervals = [
        FeeInterval(
            from_ms=int(r["from_ms"]),
            until_ms=int(r["until_ms"]),
            available_ms=int(r["available_ms"]),
            source_sha256=str(r["source_sha256"]),
            taker_bps=float(r["taker_bps"]),
        )
        for r in raw_rows
    ]
    return validate_contiguous_intervals(intervals, start_ms, end_ms)


def parse_margin_schedule(
    raw_rows: Sequence[Mapping[str, Any]], start_ms: int, end_ms: int
) -> tuple[MarginInterval, ...]:
    intervals: list[MarginInterval] = []
    for r in raw_rows:
        if "tiers" in r and r["tiers"]:
            tiers = tuple(
                MarginTier(
                    notional_cap=float("inf") if t.get("notional_cap") is None else float(t["notional_cap"]),
                    initial_margin_rate=float(t.get("initial_margin_rate", 1.0 / int(r["leverage"]))),
                    maintenance_margin_rate=float(t["maintenance_margin_rate"]),
                    maintenance_amount=float(t.get("maintenance_amount", 0.0)),
                    liquidation_bps=float(t.get("liquidation_bps", r.get("liquidation_bps", 0.0))),
                )
                for t in r["tiers"]
            )
        else:
            if r.get("tier_covers_all_orders") is not True:
                raise ValueError("PAIR_MARGIN_TIERS_REQUIRED")
            tiers = (
                MarginTier(
                    notional_cap=float("inf"),
                    initial_margin_rate=1.0 / int(r["leverage"]),
                    maintenance_margin_rate=float(r["maintenance_fraction"]),
                    maintenance_amount=0.0,
                    liquidation_bps=float(r["liquidation_bps"]),
                ),
            )
        intervals.append(
            MarginInterval(
                from_ms=int(r["from_ms"]),
                until_ms=int(r["until_ms"]),
                available_ms=int(r["available_ms"]),
                source_sha256=str(r["source_sha256"]),
                margin_mode=str(r["margin_mode"]),
                leverage=int(r["leverage"]),
                tiers=tiers,
            )
        )
    return validate_contiguous_intervals(intervals, start_ms, end_ms)


def _lookup_interval(schedule: Sequence[Any], ts_ms: int) -> Any:
    for item in schedule:
        if item.from_ms <= ts_ms < item.until_ms:
            return item
    raise ValueError("PAIR_OUTSIDE_SCHEDULE_INTERVAL")


class TimeVaryingEventAccount(_EventAccount):
    """Strict event account extended with per-symbol time-varying rules, fees, and tiered margin."""

    def __init__(
        self,
        execution: SharedExecution,
        spec: Any,
        ts: np.ndarray,
        bar_ms: int,
        panels: Mapping[str, Any],
        signals: Mapping[str, np.ndarray],
        precision: Mapping[str, Any],
        rates: Mapping[str, FundingIndex],
        calendar: Mapping[str, Sequence[int]],
        *,
        rule_schedules: Mapping[str, Sequence[RuleInterval]] | None = None,
        fee_schedules: Mapping[str, Sequence[FeeInterval]] | None = None,
        margin_schedules: Mapping[str, Sequence[MarginInterval]] | None = None,
    ) -> None:
        super().__init__(execution, spec, ts, bar_ms, panels, signals, precision, rates, calendar)
        self.rule_schedules = dict(rule_schedules or {})
        self.fee_schedules = dict(fee_schedules or {})
        self.margin_schedules = dict(margin_schedules or {})
        self._active_fee_by_symbol: dict[str, float] = {s: self.fee for s in self.symbols}
        self._active_liq_bps_by_symbol: dict[str, float] = {s: self.x.liquidation_fee_bps for s in self.symbols}
        self._active_margin_interval: dict[str, MarginInterval] = {}

    def _sync_symbol_terms(self, ts_ms: int) -> None:
        for s in self.symbols:
            if s in self.margin_schedules:
                m_int = _lookup_interval(self.margin_schedules[s], ts_ms)
                self._active_margin_interval[s] = m_int
                base_tier = m_int.tiers[0]
                mmr = base_tier.maintenance_margin_rate
                self._active_liq_bps_by_symbol[s] = base_tier.liquidation_bps
            else:
                mmr = self.venue[s].maintenance_margin_rate
            if s in self.rule_schedules:
                r_int = _lookup_interval(self.rule_schedules[s], ts_ms)
                self.venue[s] = PerpetualVenueConstraint(
                    s,
                    r_int.tick_size,
                    r_int.qty_step,
                    r_int.min_qty,
                    r_int.min_notional,
                    maintenance_margin_rate=mmr,
                )
                self.k[s] = r_int.point_value
            if s in self.fee_schedules:
                f_int = _lookup_interval(self.fee_schedules[s], ts_ms)
                self._active_fee_by_symbol[s] = f_int.taker_bps / 10_000.0

    def _tier_for(self, s: str, notional: float) -> MarginTier | None:
        m_int = self._active_margin_interval.get(s)
        if m_int is None:
            return None
        return m_int.tier_for_notional(notional)

    def _liquidatable(self, s: str, pos: _Position, mark: float) -> bool:
        notional = abs(pos.qty) * self.k[s] * mark
        tier = self._tier_for(s, notional)
        if tier is None:
            return super()._liquidatable(s, pos, mark)
        wallet = self._wallet(s, pos)
        unrealized = pos.qty * self.k[s] * (mark - pos.entry)
        maint_req = notional * tier.maintenance_margin_rate - tier.maintenance_amount
        if wallet + unrealized <= maint_req:
            return True
        tiered_venue = replace(self.venue[s], maintenance_margin_rate=tier.maintenance_margin_rate)
        liq_price = compute_isolated_liquidation_price(
            "long" if pos.qty > 0 else "short",
            entry_price=pos.entry,
            qty=abs(pos.qty) * self.k[s],
            isolated_wallet_balance=wallet + tier.maintenance_amount,
            constraint=tiered_venue,
        )
        return mark <= liq_price if pos.qty > 0 else mark >= liq_price

    def _exposure(self, s: str, p: _Position, mark: float):
        saved_fee = self.fee
        self.fee = self._active_fee_by_symbol.get(s, saved_fee)
        try:
            return super()._exposure(s, p, mark)
        finally:
            self.fee = saved_fee

    def _fill(self, s: str, qty: float, raw: float, reason: str, *, terms=None, decision=None) -> float:
        saved_fee = self.fee
        self.fee = self._active_fee_by_symbol.get(s, saved_fee)
        saved_liq = self.x.liquidation_fee_bps
        notional_est = abs(qty) * self.k[s] * raw
        tier = self._tier_for(s, notional_est)
        liq_bps = tier.liquidation_bps if tier is not None else self._active_liq_bps_by_symbol.get(s, saved_liq)
        if liq_bps != saved_liq:
            object.__setattr__(self.x, "liquidation_fee_bps", liq_bps)
        try:
            return super()._fill(s, qty, raw, reason, terms=terms, decision=decision)
        finally:
            self.fee = saved_fee
            if liq_bps != saved_liq:
                object.__setattr__(self.x, "liquidation_fee_bps", saved_liq)

    def step(self, i: int) -> dict:
        self._sync_symbol_terms(int(self.ts[i]))
        return super().step(i)


# ---------------------------------------------------------------------------
# Primary statistics (theta1, theta2, theta3), G3/G4 checks & ledger stress
# ---------------------------------------------------------------------------

def _extract_arm_paths(arm: Mapping[str, Any], start_ms: int, n_days: int) -> list[dict[str, Any]]:
    """Group an arm's fills and funding events into closed opening-to-zero paths."""
    fills = sorted(arm["fills"], key=lambda f: (f["fill_ts_ms"], f["symbol"]))
    funding = sorted(arm["funding_events"], key=lambda f: (f["settlement_ts_ms"], f["symbol"]))
    active: dict[str, dict[str, Any]] = {}
    paths: list[dict[str, Any]] = []
    for fill in fills:
        sym = fill["symbol"]
        if sym not in active:
            if fill["decision_ts_ms"] is None:
                raise ValueError("PAIR_PATH_OPEN_WITHOUT_DECISION")
            active[sym] = {
                "symbol": sym,
                "decision_ms": int(fill["decision_ts_ms"]),
                "entry_ms": int(fill["fill_ts_ms"]),
                "side": 1 if fill["filled_qty"] > 0 else -1,
                "fills": [],
                "funding": [],
            }
        cur = active[sym]
        cur["fills"].append(fill)
        if abs(float(fill["post_position_qty"])) <= 1e-12:
            cur["exit_ms"] = int(fill["fill_ts_ms"])
            cur["available_at_ms"] = int(fill["available_at_ms"])
            # Attach funding strictly in (entry_ms, exit_ms]
            for ev in funding:
                if ev["symbol"] == sym and cur["entry_ms"] < int(ev["settlement_ts_ms"]) <= cur["exit_ms"]:
                    cur["funding"].append(ev)
            opening_notional = math.fsum(
                abs(f["filled_qty"]) * f["point_value"] * f["fill_price"]
                for f in cur["fills"]
                if f["reason"] == "OPEN_OR_INCREASE"
            )
            gross = -math.fsum(f["filled_qty"] * f["point_value"] * f["fill_price"] for f in cur["fills"])
            fees = math.fsum(f["fee_usdt"] for f in cur["fills"])
            slip = math.fsum(f["slippage_usdt"] for f in cur["fills"])
            fund = math.fsum(ev["cashflow_usdt"] for ev in cur["funding"])
            net = gross - fees + fund
            day_idx = (cur["decision_ms"] - start_ms) // DAY_MS
            cur.update({
                "day_idx": int(day_idx),
                "entry_notional": opening_notional,
                "gross_pnl": gross,
                "fees": fees,
                "slippage": slip,
                "variable_cost": fees + slip,
                "funding": fund,
                "net_pnl": net,
                "net_pnl_2x": net - fees - slip,
                "path_sha256": hashlib.sha256(canonical_json({
                    "symbol": sym,
                    "decision_ms": cur["decision_ms"],
                    "entry_ms": cur["entry_ms"],
                    "exit_ms": cur["exit_ms"],
                    "net": round(net, 10),
                }).encode("utf-8")).hexdigest(),
            })
            if not 0 <= day_idx < n_days:
                raise ValueError("PAIR_PATH_DECISION_OUTSIDE_SEGMENT")
            paths.append(cur)
            del active[sym]
    if active:
        raise ValueError("PAIR_UNCLOSED_PATH_REMAINING")
    return paths


def _daily_return_metrics(equity_rows: Sequence[Mapping[str, Any]], key: str = "equity") -> dict[str, Any]:
    curve = np.asarray([float(r[key]) for r in equity_rows], dtype=np.float64)
    if len(curve) < 2 or np.any(curve <= 0) or not np.isfinite(curve).all():
        return {"sharpe_365": None, "sortino_365": None, "calmar": None, "max_drawdown": None, "total_return": None}
    rets = np.diff(curve) / curve[:-1]
    mean = float(rets.mean())
    sd = float(rets.std(ddof=1)) if len(rets) >= 2 else 0.0
    sharpe = (mean / sd * math.sqrt(365.0)) if sd > 1e-12 else None
    neg = np.minimum(rets, 0.0)
    downside = math.sqrt(float(np.mean(neg * neg)))
    sortino = (mean / downside * math.sqrt(365.0)) if downside > 1e-12 else None
    peaks = np.maximum.accumulate(curve)
    dd = float(np.min(curve / peaks - 1.0))
    total_ret = float(curve[-1] / curve[0] - 1.0)
    ann_ret = float((curve[-1] / curve[0]) ** (365.0 / len(rets)) - 1.0) if curve[-1] > 0 else None
    calmar = (ann_ret / abs(dd)) if (ann_ret is not None and abs(dd) > 1e-12) else None
    return {
        "sharpe_365": sharpe,
        "sortino_365": sortino,
        "calmar": calmar,
        "max_drawdown": dd,
        "total_return": total_ret,
    }


def compute_pair_primary_statistics(
    receipt: Mapping[str, Any],
    *,
    start_ms: int,
    end_ms: int,
    block_lengths: Sequence[int] = (8, 12, 15),
    draws: int = 2000,
    seed: int = 20261218,
    fdr_alpha: float = 0.10,
    btc_120h_log_returns: Mapping[int, float] | None = None,
    train_expectancy: float | None = None,
) -> dict[str, Any]:
    """Compute primary estimators (theta1/theta2/theta3), moving-block CI, BY-FDR, G3/G4 & stress."""
    n_days = (end_ms - start_ms) // DAY_MS
    if n_days <= 0 or (end_ms - start_ms) % DAY_MS != 0:
        raise ValueError("PAIR_STATS_INVALID_WINDOW")
    arms = receipt["arms"]
    by_delay: dict[str, Any] = {}
    for delay in (1, 2):
        mom_key, eq_key = f"A02-LS-D{delay}", f"A00-LO-D{delay}"
        mom_arm, eq_arm = arms[mom_key], arms[eq_key]
        mom_paths = _extract_arm_paths(mom_arm, start_ms, n_days)
        eq_paths = _extract_arm_paths(eq_arm, start_ms, n_days)

        # Build daily matrices: [opening_notional, net_pnl, net_pnl_2x, daily_ret, daily_ret_2x]
        def _matrix(arm: Mapping[str, Any], paths: list[dict[str, Any]]) -> np.ndarray:
            mat = np.zeros((n_days, 5), dtype=np.float64)
            eq_rows = arm["daily_equity"]
            if len(eq_rows) != n_days + 1:
                raise ValueError("PAIR_STATS_DAILY_EQUITY_LEN")
            c1 = np.asarray([float(r["equity"]) for r in eq_rows], dtype=np.float64)
            c2 = np.asarray([float(r["equity_2x"]) for r in eq_rows], dtype=np.float64)
            mat[:, 3] = np.diff(c1) / c1[:-1]
            mat[:, 4] = np.diff(c2) / c2[:-1]
            for p in paths:
                d = p["day_idx"]
                mat[d, 0] += p["entry_notional"]
                mat[d, 1] += p["net_pnl"]
                mat[d, 2] += p["net_pnl_2x"]
            return mat

        m_mom = _matrix(mom_arm, mom_paths)
        m_eq = _matrix(eq_arm, eq_paths)
        mom_n, eq_n = float(m_mom[:, 0].sum()), float(m_eq[:, 0].sum())
        theta1 = float(m_mom[:, 1].sum() / mom_n) if mom_n > 0 else None
        eq_rate = float(m_eq[:, 1].sum() / eq_n) if eq_n > 0 else None
        theta2 = (theta1 - eq_rate) if (theta1 is not None and eq_rate is not None) else None
        daily_diff = m_mom[:, 3] - m_eq[:, 3]
        theta3 = float(daily_diff.mean())

        theta1_2x = float(m_mom[:, 2].sum() / mom_n) if mom_n > 0 else None
        eq_rate_2x = float(m_eq[:, 2].sum() / eq_n) if eq_n > 0 else None
        theta2_2x = (theta1_2x - eq_rate_2x) if (theta1_2x is not None and eq_rate_2x is not None) else None
        theta3_2x = float((m_mom[:, 4] - m_eq[:, 4]).mean())

        # Check path maturity lag <= 8 days
        max_lag_ms = max(
            (p["available_at_ms"] - p["decision_ms"] for p in (*mom_paths, *eq_paths)),
            default=0,
        )
        lag_exceeded = max_lag_ms > 8 * DAY_MS

        # Three 30-day window splits when n_days == 90
        fold_windows: list[dict[str, Any]] = []
        if n_days == 90:
            for idx, lo in enumerate((0, 30, 60), start=1):
                hi = lo + 30
                mn, en = float(m_mom[lo:hi, 0].sum()), float(m_eq[lo:hi, 0].sum())
                t1 = float(m_mom[lo:hi, 1].sum() / mn) if mn > 0 else None
                er = float(m_eq[lo:hi, 1].sum() / en) if en > 0 else None
                t2 = (t1 - er) if (t1 is not None and er is not None) else None
                t3 = float(daily_diff[lo:hi].mean())
                fold_windows.append({
                    "window": idx,
                    "theta1": t1,
                    "theta2": t2,
                    "theta3": t3,
                    "all_positive": bool(t1 is not None and t2 is not None and t1 > 0 and t2 > 0 and t3 > 0),
                })

        # Moving-block bootstrap across requested block lengths (same indices across arms & metrics)
        boot_by_block: dict[str, Any] = {}
        can_bootstrap = (
            not lag_exceeded
            and mom_n > 0
            and eq_n > 0
            and (n_days != 90 or all(w["theta1"] is not None and w["theta2"] is not None for w in fold_windows))
        )
        for b in block_lengths:
            if not can_bootstrap or n_days < 2 * b:
                boot_by_block[str(b)] = {"status": "INCONCLUSIVE", "reason": "INSUFFICIENT_OR_SPARSE_BLOCKS"}
                continue
            rng = np.random.default_rng(seed)
            n_blocks = (n_days + b - 1) // b
            starts = rng.integers(0, n_days - b + 1, size=(draws, n_blocks))
            idx = (starts[:, :, None] + np.arange(b)).reshape(draws, -1)[:, :n_days]
            dm = m_mom[idx, 0].sum(axis=1)
            de = m_eq[idx, 0].sum(axis=1)
            if np.any(dm <= 0) or np.any(de <= 0):
                boot_by_block[str(b)] = {"status": "INCONCLUSIVE", "reason": "EMPTY_BOOTSTRAP_ARM"}
                continue
            s_t1 = m_mom[idx, 1].sum(axis=1) / dm
            s_eq = m_eq[idx, 1].sum(axis=1) / de
            s_t2 = s_t1 - s_eq
            s_t3 = daily_diff[idx].mean(axis=1)
            tests = {"theta1": (theta1, s_t1), "theta2": (theta2, s_t2), "theta3": (theta3, s_t3)}
            ci95 = {k: [float(x) for x in np.quantile(samp, [0.025, 0.975])] for k, (_, samp) in tests.items()}
            p_raw = {
                k: float((1 + np.count_nonzero((samp - obs) >= obs)) / (draws + 1))
                for k, (obs, samp) in tests.items()
            }
            p_by = exploratory_fdr(p_raw, registered=("theta1", "theta2", "theta3"))
            if any(hi < 0 for _, hi in ci95.values()):
                verdict = "NOT_SUPPORTED"
            elif (all(obs > 0 for obs, _ in tests.values())
                  and all(lo > 0 for lo, _ in ci95.values())
                  and all(p <= fdr_alpha for p in p_by.values())):
                verdict = "SUPPORTED_DIAGNOSTIC"
            else:
                verdict = "INCONCLUSIVE"
            boot_by_block[str(b)] = {
                "status": verdict,
                "ci95": ci95,
                "p_raw": p_raw,
                "p_by_fdr": p_by,
            }

        # G4 checks: exposure parity, symbol dominance, BTC regime split, ledger stress
        exp_diff = float(np.mean([
            abs(float(a["gross_exposure"]) - float(b["gross_exposure"]))
            for a, b in zip(mom_arm["daily_equity"][1:], eq_arm["daily_equity"][1:], strict=True)
        ]))
        mom_attr = mom_arm["attribution"]
        abs_total = math.fsum(abs(v["net_pnl"]) for v in mom_attr.values())
        max_sym_share = (
            max(abs(v["net_pnl"]) / abs_total for v in mom_attr.values()) if abs_total > 1e-12 else None
        )
        # Adverse funding stress (-2 * |cashflow|) and adverse 10%+2% resonance check on frozen ledger
        funding_stress_mom = math.fsum(-2.0 * abs(ev["cashflow_usdt"]) for ev in mom_arm["funding_events"])
        max_gross_mom = max((float(r["gross_exposure"]) for r in mom_arm["daily_equity"]), default=0.0)
        resonance_loss_frac = max_gross_mom * 0.12  # 10% adverse + 2% gap at corr=1

        regime_split = None
        if btc_120h_log_returns is not None:
            pos_days = {d for d, r in btc_120h_log_returns.items() if r > 0}
            nonpos_days = {d for d, r in btc_120h_log_returns.items() if r <= 0}
            split_out = {}
            for label, day_set in (("btc_pos", pos_days), ("btc_nonpos", nonpos_days)):
                mp = [p for p in mom_paths if p["decision_ms"] in day_set]
                ep = [p for p in eq_paths if p["decision_ms"] in day_set]
                mn = math.fsum(p["entry_notional"] for p in mp)
                en = math.fsum(p["entry_notional"] for p in ep)
                t1 = math.fsum(p["net_pnl"] for p in mp) / mn if mn > 0 else None
                er = math.fsum(p["net_pnl"] for p in ep) / en if en > 0 else None
                t2 = (t1 - er) if (t1 is not None and er is not None) else None
                split_out[label] = {
                    "decision_days": len(day_set),
                    "mom_notional": mn,
                    "eq_notional": en,
                    "theta1": t1,
                    "theta2": t2,
                }
            regime_split = split_out

        # Secondary trade & return metrics
        wins = [p["net_pnl"] for p in mom_paths if p["net_pnl"] > 0]
        losses = [-p["net_pnl"] for p in mom_paths if p["net_pnl"] < 0]
        oos_decay = None
        if train_expectancy is not None and train_expectancy > 0 and theta1 is not None:
            oos_decay = (train_expectancy - theta1) / train_expectancy

        by_delay[str(delay)] = {
            "primary": {"theta1": theta1, "theta2": theta2, "theta3": theta3},
            "double_cost_primary": {"theta1": theta1_2x, "theta2": theta2_2x, "theta3": theta3_2x},
            "bootstrap": boot_by_block,
            "windows_30d": fold_windows,
            "max_receipt_lag_days": max_lag_ms / DAY_MS,
            "lag_over_8d_blocked": lag_exceeded,
            "g4_checks": {
                "mean_abs_gross_exposure_diff": exp_diff,
                "exposure_parity_ok": exp_diff <= 0.02,
                "max_symbol_abs_contribution_share": max_sym_share,
                "symbol_dominance_ok": (max_sym_share is not None and max_sym_share <= 0.40),
                "windows_all_positive_count": sum(1 for w in fold_windows if w["all_positive"]),
                "btc_regime_split": regime_split,
            },
            "stress": {
                "adverse_double_funding_usdt": funding_stress_mom,
                "corr1_12pct_resonance_loss_fraction": resonance_loss_frac,
                "double_cost_all_positive": bool(
                    theta1_2x is not None and theta2_2x is not None
                    and theta1_2x > 0 and theta2_2x > 0 and theta3_2x > 0
                ),
            },
            "secondary": {
                "mom_paths": len(mom_paths),
                "eq_paths": len(eq_paths),
                "mom_win_rate": len(wins) / len(mom_paths) if mom_paths else None,
                "mom_profit_factor": (math.fsum(wins) / math.fsum(losses)) if losses else None,
                "mom_returns": _daily_return_metrics(mom_arm["daily_equity"], "equity"),
                "eq_returns": _daily_return_metrics(eq_arm["daily_equity"], "equity"),
                "oos_expectancy_decay": oos_decay,
                "oos_decay_over_50pct": (oos_decay > 0.50) if oos_decay is not None else None,
            },
        }

    return {
        "schema": "cs_mapt_pair_primary_stats/1",
        "diagnostic_only": True,
        "formal_gate": "EXPLORATORY_ONLY_NOT_CERTIFIED",
        "authorizes_orders": False,
        "by_delay": by_delay,
    }


def replay_full_pair_folds(
    *,
    ts_full: np.ndarray,
    panels_full: Mapping[str, AssetBarPanel],
    marks_full: Mapping[str, AssetBarPanel],
    statuses_full: Mapping[str, np.ndarray],
    histories: Mapping[str, MarketHistory],
    states: Sequence[ContractState],
    rosters: Mapping[int, Sequence[str]],
    spec: SharedPortfolioSpec,
    execution_template: SharedExecution,
    precision_audit: Mapping[str, Any],
    rates: Mapping[str, FundingIndex],
    calendar: Mapping[str, Sequence[int]],
    segments: Sequence[Mapping[str, Any]],
    rule_schedules: Mapping[str, Sequence[RuleInterval]] | None = None,
    fee_schedules: Mapping[str, Sequence[FeeInterval]] | None = None,
    margin_schedules: Mapping[str, Sequence[MarginInterval]] | None = None,
) -> dict[str, Any]:
    """Replay independent Train, Validation, and Evaluation cash ledgers plus primary statistics."""
    from sigforge.layer7_evolution.research.paired_replay import replay_segment

    segment_results: dict[str, Any] = {}
    for seg in segments:
        name = str(seg["name"])
        seg_start = int(seg["start_ms"])
        seg_end = int(seg["end_ms"])
        final_open = int(seg["final_open_ms"])
        lo = seg_start - 3 * MINUTE_MS
        i0 = int(np.searchsorted(ts_full, lo))
        i1 = int(np.searchsorted(ts_full, seg_end))
        ts_seg = ts_full[i0:i1]
        if not np.array_equal(ts_seg, np.arange(lo, seg_end, MINUTE_MS, dtype=np.int64)):
            raise ValueError(f"PAIR_SEGMENT_CLOCK_MISMATCH:{name}")

        def _slice_panel(panel: AssetBarPanel) -> AssetBarPanel:
            return AssetBarPanel(
                panel.symbol,
                open=panel.open[i0:i1],
                high=panel.high[i0:i1],
                low=panel.low[i0:i1],
                close=panel.close[i0:i1],
                volume=panel.volume[i0:i1],
            )

        p_seg = {s: _slice_panel(p) for s, p in panels_full.items()}
        m_seg = {s: _slice_panel(m) for s, m in marks_full.items()}
        st_seg = {s: st[i0:i1] for s, st in statuses_full.items()}
        r_seg = {k: v for k, v in rosters.items() if seg_start < k < seg_end}
        exec_seg = replace(execution_template, marks=m_seg, status=st_seg)
        receipt = replay_segment(
            ts_seg,
            p_seg,
            histories,
            states,
            r_seg,
            spec,
            exec_seg,
            precision_audit,
            rates,
            calendar,
            start=seg_start,
            end=seg_end,
            final_open=final_open,
            rule_schedules=rule_schedules,
            fee_schedules=fee_schedules,
            margin_schedules=margin_schedules,
        )
        segment_results[name] = receipt

    # Compute primary statistics on the evaluation segment if present
    eval_receipt = segment_results.get("evaluation")
    train_exp = None
    if "train" in segment_results:
        tr = segment_results["train"]
        tr_seg = next(s for s in segments if s["name"] == "train")
        tr_stats = compute_pair_primary_statistics(
            tr, start_ms=int(tr_seg["start_ms"]), end_ms=int(tr_seg["end_ms"])
        )
        train_exp = tr_stats["by_delay"]["1"]["primary"]["theta1"]
    primary_stats = None
    if eval_receipt is not None:
        ev_seg = next(s for s in segments if s["name"] == "evaluation")
        primary_stats = compute_pair_primary_statistics(
            eval_receipt,
            start_ms=int(ev_seg["start_ms"]),
            end_ms=int(ev_seg["end_ms"]),
            train_expectancy=train_exp,
        )
    return {
        "segments": segment_results,
        "primary_statistics": primary_stats,
        "authorizes_orders": False,
    }
