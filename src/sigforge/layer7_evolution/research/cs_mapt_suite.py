"""Integrated CS-MAPT-EVT research suite connecting CS, INTRA, Regime/BOCPD,
Probability, EWMA-EVT-GPD, Dual-Alpha Joint Risk Budget, Netting, Partial Fill,
and Dual-Ledger Funding Attribution.

All advanced modules (eight-factor full fusion, regime switching, probability
gating, EVT sizing, Kelly, serial loss filter, dual-alpha fusion) remain
DISABLED by default until supported by governed OOS evidence (02/03 specs).
Research-only: never authorizes orders, qualification, or production runs.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import numpy as np
from scipy.special import gammaln

from sigforge.layer2_factor.multiscale import (
    DailyClose,
    FactorFrame,
    SectorMembership,
    compute_factor_frame,
)
from sigforge.layer7_evolution.research.cross_sectional_momentum import (
    Holding,
    MomentumTargets,
    generate_targets,
)
from sigforge.layer7_evolution.research.dual_alpha_netting import (
    BOOKS,
    NetInstruction,
    allocate_external_fill,
    allocate_settled_funding,
    joint_virtual_budget,
    plan_net_instruction,
    split_fill_cost,
)
from sigforge.layer7_evolution.research.intraday_momentum import (
    IntradaySelection,
    select_intraday,
    update_structure,
)
from sigforge.layer7_evolution.research.intraday_structure_timing import (
    FirstExit,
    StructureTiming,
    TimingResult,
)
from sigforge.layer7_evolution.research.market_context import (
    ClosedBars,
    Context,
    market_breadth,
    market_context,
)
from sigforge.layer7_evolution.research.market_snapshot import (
    ContractState,
    MarketHistory,
    UniverseSnapshot,
)
from sigforge.layer7_evolution.research.net_expectancy import (
    Forecaster,
    NetForecast,
    SignalFeatures,
)
from sigforge.layer7_evolution.research.planned_risk import Exposure, RiskBudget
from sigforge.layer7_evolution.research.tail_risk import (
    RiskEstimate,
    TailRiskConfig,
    TailRiskEngine,
    TailStatus,
    evt_notional_cap,
)
from sigforge.layer7_evolution.research.tail_scenarios import (
    HistoricalScenarios,
    historical_scenarios,
)
from sigforge.layer7_evolution.research.volume_profile import VolumeProfile

SUITE_VERSION = "cs_mapt_evt_suite/1"


@dataclass(frozen=True)
class SuiteFeatureFlags:
    """Explicit fail-closed activation flags. Advanced modules default OFF."""

    enable_eight_factors: bool = False
    enable_regime_switch: bool = False
    enable_probability_gate: bool = False
    enable_evt_sizing: bool = False
    enable_kelly: bool = False
    enable_serial_loss_filter: bool = False
    enable_dual_alpha_fusion: bool = False
    robust_kappa: float = 1.0
    single_symbol_es_budget: float = 0.01
    max_leverage_cap: float = 1.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.robust_kappa) or self.robust_kappa < 0:
            raise ValueError("INVALID_ROBUST_KAPPA")
        if not math.isfinite(self.single_symbol_es_budget) or not 0 < self.single_symbol_es_budget <= 0.25:
            raise ValueError("INVALID_ES_BUDGET")
        if not math.isfinite(self.max_leverage_cap) or not 0 < self.max_leverage_cap <= 5.0:
            raise ValueError("INVALID_LEVERAGE_CAP")


# ---------------------------------------------------------------------------
# Causal online Bayesian Online Changepoint Detection (Adams & MacKay 2007)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BOCPDState:
    p_changepoint: float
    expected_run_length: float
    map_run_length: int
    n_obs: int
    status: str  # OK | WARMUP | RESET_ON_INVALID


class CausalBOCPD:
    """Strictly causal online Normal-Inverse-Gamma BOCPD filter (no smoothing)."""

    def __init__(
        self,
        *,
        hazard: float = 0.01,
        mu0: float = 0.0,
        kappa0: float = 1.0,
        alpha0: float = 1.0,
        beta0: float = 1e-4,
        max_run_length: int = 250,
        changepoint_k: int = 5,
    ) -> None:
        if not 0.0 < hazard < 1.0 or max_run_length < 10 or changepoint_k < 1:
            raise ValueError("INVALID_BOCPD_CONFIG")
        self.hazard = float(hazard)
        self.mu0 = float(mu0)
        self.kappa0 = float(kappa0)
        self.alpha0 = float(alpha0)
        self.beta0 = float(beta0)
        self.max_run_length = int(max_run_length)
        self.changepoint_k = int(changepoint_k)
        self.reset()

    def reset(self) -> None:
        self._r = np.array([1.0], dtype=np.float64)
        self._mu = np.array([self.mu0], dtype=np.float64)
        self._kappa = np.array([self.kappa0], dtype=np.float64)
        self._alpha = np.array([self.alpha0], dtype=np.float64)
        self._beta = np.array([self.beta0], dtype=np.float64)
        self._n = 0

    def _student_t_pdf(self, x: float) -> np.ndarray:
        df = 2.0 * self._alpha
        scale_sq = self._beta * (self._kappa + 1.0) / (self._alpha * self._kappa)
        scale_sq = np.maximum(scale_sq, 1e-18)
        z_sq = ((x - self._mu) ** 2) / (df * scale_sq)
        log_p = (
            gammaln((df + 1.0) / 2.0)
            - gammaln(df / 2.0)
            - 0.5 * np.log(df * math.pi * scale_sq)
            - ((df + 1.0) / 2.0) * np.log1p(z_sq)
        )
        return np.exp(np.clip(log_p, -700.0, 50.0))

    def update(self, x: float) -> BOCPDState:
        if isinstance(x, bool) or not math.isfinite(x):
            self.reset()
            return BOCPDState(1.0, 0.0, 0, 0, "RESET_ON_INVALID")
        pred = self._student_t_pdf(float(x))
        growth = self._r * pred * (1.0 - self.hazard)
        cp = float(np.sum(self._r * pred * self.hazard))
        joint = np.empty(len(growth) + 1, dtype=np.float64)
        joint[0] = cp
        joint[1:] = growth
        total = float(joint.sum())
        if not math.isfinite(total) or total <= 0.0:
            self.reset()
            return BOCPDState(1.0, 0.0, 0, 0, "RESET_ON_INVALID")
        r_new = joint / total
        # Conjugate NIG parameter update
        kappa_n = self._kappa + 1.0
        mu_n = (self._kappa * self._mu + x) / kappa_n
        alpha_n = self._alpha + 0.5
        beta_n = self._beta + (self._kappa * (x - self._mu) ** 2) / (2.0 * kappa_n)

        cap = self.max_run_length
        self._r = r_new[:cap]
        self._r /= float(self._r.sum())
        self._mu = np.concatenate(([self.mu0], mu_n))[:cap]
        self._kappa = np.concatenate(([self.kappa0], kappa_n))[:cap]
        self._alpha = np.concatenate(([self.alpha0], alpha_n))[:cap]
        self._beta = np.concatenate(([self.beta0], beta_n))[:cap]
        self._n += 1
        lengths = np.arange(len(self._r), dtype=np.float64)
        p_cp = float(self._r[: min(self.changepoint_k + 1, len(self._r))].sum())
        exp_rl = float(np.dot(lengths, self._r))
        map_rl = int(np.argmax(self._r))
        return BOCPDState(p_cp, exp_rl, map_rl, self._n, "OK" if self._n >= 5 else "WARMUP")


# ---------------------------------------------------------------------------
# CS-MAPT-CS + Eight-Factor Fusion + Regime + Probability + EVT Overlay
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProbabilityOverlay:
    status: str
    enabled: bool
    robust_net_expectancy: float | None
    admitted: bool
    forecast: NetForecast | None = None


def evaluate_probability_overlay(
    forecaster: Forecaster | None,
    features: SignalFeatures | None,
    *,
    flags: SuiteFeatureFlags,
) -> ProbabilityOverlay:
    """Evaluate causal probabilistic forecast without enabling gating by default."""
    if not flags.enable_probability_gate:
        return ProbabilityOverlay("DISABLED_DEFAULT", False, None, True, None)
    if forecaster is None or features is None or forecaster.status != "OK":
        return ProbabilityOverlay("BLOCKED_NO_CALIBRATED_MODEL", True, None, False, None)
    fc = forecaster.predict(features)
    if fc.status != "OK" or fc.expected_net_return is None or fc.uncertainty is None:
        return ProbabilityOverlay(f"BLOCKED_{fc.status}", True, None, False, fc)
    e_robust = float(fc.expected_net_return - flags.robust_kappa * fc.uncertainty)
    return ProbabilityOverlay("OK", True, e_robust, e_robust > 0.0, fc)


@dataclass(frozen=True)
class TailRiskOverlay:
    status: str
    enabled: bool
    caps_by_symbol: Mapping[str, float | None]
    estimates_by_symbol: Mapping[str, RiskEstimate | None]
    portfolio_es: float | None = None


def evaluate_tail_risk_overlay(
    *,
    engine: TailRiskEngine | None,
    returns_by_symbol: Mapping[str, np.ndarray],
    sides_by_symbol: Mapping[str, int],
    weights_by_symbol: Mapping[str, float],
    equity: float,
    as_of_ms: int,
    horizon_ms: int,
    data_version: str,
    cost_version: str,
    event_time_ms: Sequence[int] | None = None,
    available_at_ms: Sequence[int] | None = None,
    flags: SuiteFeatureFlags,
) -> TailRiskOverlay:
    """Compute directional EWMA-EVT-GPD caps and joint historical scenario portfolio ES.

    Fail-closed when ``enable_evt_sizing=True`` and any active symbol lacks a
    valid risk estimate. When disabled (default), reports diagnostic status only.
    """
    if not flags.enable_evt_sizing:
        return TailRiskOverlay("DISABLED_DEFAULT", False, {}, {}, None)
    if engine is None:
        engine = TailRiskEngine(TailRiskConfig())
    caps: dict[str, float | None] = {}
    estimates: dict[str, RiskEstimate | None] = {}
    all_ok = True
    for sym, side in sorted(sides_by_symbol.items()):
        rets = returns_by_symbol.get(sym)
        if rets is None or len(rets) == 0 or event_time_ms is None or available_at_ms is None:
            estimates[sym] = None
            caps[sym] = None
            all_ok = False
            continue
        est = engine.estimate(
            symbol=sym,
            returns=rets,
            side=side,
            event_time_ms=event_time_ms,
            available_at_ms=available_at_ms,
            as_of_ms=as_of_ms,
            data_version=data_version,
        )
        estimates[sym] = est
        if est.status != TailStatus.OK:
            caps[sym] = None
            all_ok = False
        else:
            caps[sym] = evt_notional_cap(
                est,
                equity=equity,
                es_budget=flags.single_symbol_es_budget,
                leverage_cap=flags.max_leverage_cap,
                side=side,
                symbol=sym,
                horizon_ms=horizon_ms,
                as_of_ms=as_of_ms,
            )
    port_es = None
    if (event_time_ms is not None and available_at_ms is not None
            and weights_by_symbol and all(s in returns_by_symbol for s in weights_by_symbol)):
        try:
            scen: HistoricalScenarios = historical_scenarios(
                {s: returns_by_symbol[s].tolist() for s in sorted(weights_by_symbol)},
                weights=weights_by_symbol,
                costs=[0.0] * len(event_time_ms),
                event_time_ms=event_time_ms,
                available_at_ms=available_at_ms,
                as_of_ms=as_of_ms,
                horizon_ms=horizon_ms,
                alpha=engine.config.alpha,
                data_version=data_version,
                cost_version=cost_version,
            )
            port_es = scen.es if scen.status == "OK" else None
        except ValueError:
            port_es = None
    return TailRiskOverlay(
        status="OK" if all_ok else "FAIL_CLOSED_INCOMPLETE_EVT",
        enabled=True,
        caps_by_symbol=caps,
        estimates_by_symbol=estimates,
        portfolio_es=port_es,
    )


def evaluate_cs_sleeve(
    *,
    series_by_symbol: Mapping[str, Any],
    as_of_ms: int,
    model: str = "A07",
    variant: str = "LS",
    holdings: Mapping[str, Holding] | None = None,
    risk_exits: Sequence[str] = (),
    weighting: str = "equal",
    absolute_filter: bool = False,
    benchmark: str = "BTCUSDT",
    sectors: Sequence[SectorMembership] = (),
    daily_closes: Sequence[DailyClose] | None = None,
    snapshot_sha256: str | None = None,
    universe_snapshot: UniverseSnapshot | None = None,
    benchmark_bars: ClosedBars | None = None,
    bocpd: CausalBOCPD | None = None,
    flags: SuiteFeatureFlags = SuiteFeatureFlags(),
) -> dict[str, Any]:
    """Run one causal CS-MAPT-CS decision step with optional regime diagnostics."""
    if model in ("A05", "A06", "A07_GROUPS") and not flags.enable_eight_factors:
        return {
            "status": "DISABLED_EIGHT_FACTORS_DEFAULT",
            "model": model,
            "variant": variant,
            "targets": None,
            "authorizes_orders": False,
        }
    frame: FactorFrame = compute_factor_frame(
        series_by_symbol,
        as_of_ms,
        benchmark=benchmark,
        sectors=sectors,
        snapshot_sha256=snapshot_sha256,
        daily_closes=daily_closes,
    )
    eff_variant = variant
    if variant == "REGIME" and not flags.enable_regime_switch:
        eff_variant = "REGIME"  # cross_sectional_momentum returns BLOCKED_REGIME_EVIDENCE
    targets: MomentumTargets = generate_targets(
        frame,
        model=model,
        variant=eff_variant,
        holdings=holdings,
        risk_exits=risk_exits,
        weighting=weighting,
        absolute_filter=absolute_filter,
    )
    breadth_diag = market_breadth(universe_snapshot) if universe_snapshot is not None else frame.breadth
    ctx: Context | None = (
        market_context(benchmark_bars, as_of_ms=as_of_ms) if benchmark_bars is not None else None
    )
    bocpd_state = None
    if bocpd is not None and benchmark in frame.details and "log_return_24h" in frame.details[benchmark]:
        bocpd_state = bocpd.update(float(frame.details[benchmark]["log_return_24h"]))
    return {
        "suite_version": SUITE_VERSION,
        "status": targets.status,
        "frame_sha256": frame.data_sha256,
        "targets": targets,
        "regime_diagnostics": {
            "breadth": dict(breadth_diag) if isinstance(breadth_diag, Mapping) else breadth_diag,
            "benchmark_context": ctx,
            "bocpd": bocpd_state,
            "regime_switch_enabled": flags.enable_regime_switch,
        },
        "authorizes_orders": False,
    }


def evaluate_intra_sleeve(
    *,
    histories: Mapping[str, MarketHistory],
    states: Sequence[ContractState],
    decision_ms: int,
    min_quote_24h: float,
    model: str = "INTRA_CSMOM",
    benchmark: str = "BTCUSDT",
    held: Mapping[str, int] | None = None,
    trackers: Mapping[str, StructureTiming] | None = None,
    previous_profiles: Mapping[str, VolumeProfile] | None = None,
    risk_valid: bool = True,
    cost_per_unit: float = 0.0007,
    first_exits: Mapping[str, FirstExit | None] | None = None,
    flags: SuiteFeatureFlags = SuiteFeatureFlags(),
) -> dict[str, Any]:
    """Run one causal CS-MAPT-INTRA selection and optional 15m structure timing step."""
    selection: IntradaySelection = select_intraday(
        histories,
        states,
        decision_ms=decision_ms,
        min_quote_24h=min_quote_24h,
        model=model,
        benchmark=benchmark,
        held=held,
    )
    timing_results: dict[str, TimingResult] = {}
    if trackers and previous_profiles:
        for sym, tracker in sorted(trackers.items()):
            if sym in histories and sym in previous_profiles:
                timing_results[sym] = update_structure(
                    selection,
                    histories[sym],
                    tracker,
                    previous=previous_profiles[sym],
                    risk_valid=risk_valid,
                    cost_per_unit=cost_per_unit,
                    first_exit=(first_exits or {}).get(sym),
                )
    return {
        "suite_version": SUITE_VERSION,
        "selection": selection,
        "timing": timing_results,
        "serial_loss_filter_enabled": flags.enable_serial_loss_filter,
        "authorizes_orders": False,
    }


# ---------------------------------------------------------------------------
# Dual-Alpha Joint Risk Budget, Netting, Partial Fill & Dual-Ledger Attribution
# ---------------------------------------------------------------------------

@dataclass
class DualLedgerBookState:
    virtual_steps: dict[str, int] = field(default_factory=lambda: {"CS": 0, "INTRA": 0})
    outstanding_steps: dict[str, int] = field(default_factory=lambda: {"CS": 0, "INTRA": 0})
    actual_steps: int = 0
    realized_pnl: dict[str, Decimal] = field(default_factory=lambda: {"CS": Decimal(0), "INTRA": Decimal(0)})
    fees: dict[str, Decimal] = field(default_factory=lambda: {"CS": Decimal(0), "INTRA": Decimal(0)})
    slippage: dict[str, Decimal] = field(default_factory=lambda: {"CS": Decimal(0), "INTRA": Decimal(0)})
    funding: dict[str, Decimal] = field(default_factory=lambda: {"CS": Decimal(0), "INTRA": Decimal(0)})
    internal_transfers: dict[str, Decimal] = field(default_factory=lambda: {"CS": Decimal(0), "INTRA": Decimal(0)})
    external_fees: Decimal = Decimal(0)
    external_slippage: Decimal = Decimal(0)
    external_funding: Decimal = Decimal(0)


class DualAlphaCoordinator:
    """Stateful dual-sleeve (CS + INTRA) risk, netting, partial-fill, and funding ledger.

    Maintains exact step-level reconciliation between CS virtual positions,
    INTRA virtual positions, and the single external net account.
    """

    def __init__(self, budget: RiskBudget, *, step_size_by_symbol: Mapping[str, Decimal]) -> None:
        if not budget.split_sleeves:
            raise ValueError("DUAL_ALPHA_REQUIRES_SPLIT_SLEEVES_BUDGET")
        self.budget = budget
        self.step_size = {s: Decimal(str(v)) for s, v in step_size_by_symbol.items()}
        self.books: dict[str, DualLedgerBookState] = {s: DualLedgerBookState() for s in self.step_size}
        self._active_plans: dict[str, tuple[NetInstruction, int]] = {}
        self.audit_log: list[dict[str, Any]] = []

    def _account_quantities(self) -> dict[str, Decimal]:
        return {
            s: Decimal(st.actual_steps) * self.step_size[s]
            for s, st in self.books.items()
            if st.actual_steps != 0
        }

    def check_joint_risk(
        self,
        *,
        current_exposures: Sequence[Exposure],
        pending_exposures: Sequence[Exposure],
        equity: float,
        free_cash: float,
    ) -> str | None:
        """Check virtual gross risk, sleeve limits, and account reconciliation."""
        return joint_virtual_budget(
            current_exposures,
            pending_exposures,
            account_quantities=self._account_quantities(),
            budget=self.budget,
            equity=equity,
            free_cash=free_cash,
        )

    def submit_targets(
        self,
        symbol: str,
        *,
        targets: Mapping[str, int],
        mark_price: Decimal,
        point_value: Decimal = Decimal(1),
        event_ms: int,
    ) -> NetInstruction:
        """Plan net external steps and immediately book zero-fee internal crossing at mark."""
        st = self.books[symbol]
        plan = plan_net_instruction(
            targets=targets,
            virtual=st.virtual_steps,
            outstanding=st.outstanding_steps,
            actual_steps=st.actual_steps,
            outstanding_steps=sum(st.outstanding_steps.values()),
        )
        # Internal crossing transfers steps between INTRA and CS at mark without external fee/funding.
        if plan.internal_to_cs != 0:
            st.virtual_steps["CS"] += plan.internal_to_cs
            st.virtual_steps["INTRA"] -= plan.internal_to_cs
            transfer_val = Decimal(plan.internal_to_cs) * self.step_size[symbol] * point_value * mark_price
            st.internal_transfers["CS"] -= transfer_val
            st.internal_transfers["INTRA"] += transfer_val
        if plan.external_steps != 0:
            st.outstanding_steps["CS"] += plan.external_cs
            st.outstanding_steps["INTRA"] += plan.external_intra
            self._active_plans[symbol] = (plan, 0)
        self.audit_log.append({
            "event": "PLAN",
            "event_ms": event_ms,
            "symbol": symbol,
            "internal_to_cs": plan.internal_to_cs,
            "external_cs": plan.external_cs,
            "external_intra": plan.external_intra,
        })
        return plan

    def record_partial_fill(
        self,
        symbol: str,
        *,
        filled_steps: int,
        fee: Decimal,
        slippage: Decimal,
        event_ms: int,
        cancel_remainder: bool = False,
    ) -> dict[str, Any]:
        """Allocate an external partial or full fill and its verified fee/slippage."""
        if symbol not in self._active_plans:
            raise ValueError("NO_ACTIVE_EXTERNAL_PLAN")
        plan, prev = self._active_plans[symbol]
        alloc = allocate_external_fill(plan, filled_steps=filled_steps, previous_steps=prev)
        fee_split = split_fill_cost(fee, alloc)
        slip_split = split_fill_cost(slippage, alloc)
        st = self.books[symbol]
        for book in BOOKS:
            st.virtual_steps[book] += alloc[book]
            st.outstanding_steps[book] -= alloc[book]
            st.fees[book] += fee_split[book]
            st.slippage[book] += slip_split[book]
        st.actual_steps += filled_steps
        st.external_fees += fee
        st.external_slippage += slippage
        new_cum = prev + filled_steps
        if cancel_remainder or new_cum == plan.external_steps:
            st.outstanding_steps["CS"] = 0
            st.outstanding_steps["INTRA"] = 0
            del self._active_plans[symbol]
        else:
            self._active_plans[symbol] = (plan, new_cum)
        if sum(st.virtual_steps.values()) != st.actual_steps:
            raise ValueError("DUAL_LEDGER_STEP_RECONCILIATION_ERROR")
        entry = {
            "event": "FILL",
            "event_ms": event_ms,
            "symbol": symbol,
            "filled_steps": filled_steps,
            "allocation": alloc,
            "fees": {k: str(v) for k, v in fee_split.items()},
            "slippage": {k: str(v) for k, v in slip_split.items()},
            "cancel_remainder": cancel_remainder,
        }
        self.audit_log.append(entry)
        return entry

    def record_funding_settlement(
        self,
        symbol: str,
        *,
        cashflow: Decimal,
        event_ms: int,
    ) -> dict[str, Decimal]:
        """Allocate verified external funding cashflow on the pre-settlement net position."""
        st = self.books[symbol]
        split = allocate_settled_funding(
            cashflow,
            virtual_steps=st.virtual_steps,
            actual_steps=st.actual_steps,
        )
        for book in BOOKS:
            st.funding[book] += split[book]
        st.external_funding += cashflow
        self.audit_log.append({
            "event": "FUNDING",
            "event_ms": event_ms,
            "symbol": symbol,
            "cashflow": str(cashflow),
            "split": {k: str(v) for k, v in split.items()},
        })
        return split

    def reconciliation_report(self) -> dict[str, Any]:
        """Verify exact conservation across virtual sleeves and the single external account."""
        per_symbol = {}
        all_ok = True
        for sym, st in sorted(self.books.items()):
            step_ok = sum(st.virtual_steps.values()) == st.actual_steps
            fee_ok = st.fees["CS"] + st.fees["INTRA"] == st.external_fees
            slip_ok = st.slippage["CS"] + st.slippage["INTRA"] == st.external_slippage
            fund_ok = st.funding["CS"] + st.funding["INTRA"] == st.external_funding
            xfer_ok = st.internal_transfers["CS"] + st.internal_transfers["INTRA"] == Decimal(0)
            ok = step_ok and fee_ok and slip_ok and fund_ok and xfer_ok
            all_ok &= ok
            per_symbol[sym] = {
                "reconciled": ok,
                "virtual_steps": dict(st.virtual_steps),
                "actual_steps": st.actual_steps,
                "fees": {k: str(v) for k, v in st.fees.items()},
                "external_fees": str(st.external_fees),
                "slippage": {k: str(v) for k, v in st.slippage.items()},
                "external_slippage": str(st.external_slippage),
                "funding": {k: str(v) for k, v in st.funding.items()},
                "external_funding": str(st.external_funding),
                "internal_transfers_net_zero": xfer_ok,
            }
        return {
            "suite_version": SUITE_VERSION,
            "reconciled": all_ok,
            "symbols": per_symbol,
            "events": len(self.audit_log),
            "authorizes_orders": False,
        }
