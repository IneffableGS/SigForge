"""Layered certification standard (分层认证标准, rules ``cert-v2``; CHG-2026-11-012).

Owner-approved redesign of "net CI-low >= 22 bps per period"
(``docs/governance/2026-11-04-certification-standard-redesign-proposal.md`` §5 and §9).
Each criterion answers one question about the bound economic samples (one sample = one
position lifecycle) and none depends on the holding period:

statistical reality
- ``n_ge_50``                            at least 50 COMPLETE samples (protected floor);
- ``dsr_ge_0_95``                        Deflated Sharpe of the per-sample net returns >= 0.95,
                                         with the number of trials = the project's
                                         confirmatory test count (``confirmatory_registry``);
economic significance
- ``sharpe_annualized_gt_1_5``           per-sample Sharpe x sqrt(samples per year), the year
                                         count spanning first entry to last exit, above
                                         ``ValidationPolicy.sharpe_annualized_min``;
- ``capacity_within_validated_notional`` the planned order notional is within
                                         ``PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT``
                                         (where the conservative cost is measured to hold);
cost realism
- ``net_mean_gt_0_at_2x_cost``           mean net stays positive with trading cost
                                         ((fee + slippage) / notional) doubled;
- ``cost_source_single``                 all samples share one provenance; ``cost_source`` is
                                         ``real`` / ``paper`` / ``modeled`` and travels with the
                                         decision (live grading uses it later).

Any UNKNOWN criterion makes the verdict UNKNOWN; it never becomes PASS. Live grading
(layer D) is not part of this module (approved to follow the first candidate).
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.research.deflated_sharpe import DeflatedSharpeError, evaluate_deflated_sharpe

RULES_VERSION = "cert-v2"
MIN_SAMPLES = 50
DSR_MIN = 0.95
COST_STRESS_MULTIPLIER = 2.0
SHARPE_ANNUALIZED_MIN = ValidationPolicy().sharpe_annualized_min
DAYS_PER_YEAR = 365.25
CRITERIA = (
    "n_ge_50",
    "dsr_ge_0_95",
    "sharpe_annualized_gt_1_5",
    "capacity_within_validated_notional",
    "net_mean_gt_0_at_2x_cost",
    "cost_source_single",
)
PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
_COST_SOURCE = {"REAL_EXCHANGE_FILL": "real", "PAPER_SIMULATION": "paper", "HISTORICAL_OOS_RECONSTRUCTED": "modeled"}


@dataclass(frozen=True)
class LayeredEconomics:
    criteria: dict[str, str]
    cost_source: str
    statistics: dict[str, Any] = field(default_factory=dict)
    verdict: str = UNKNOWN
    rules_version: str = RULES_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {"rules_version": self.rules_version, "verdict": self.verdict, "cost_source": self.cost_source,
                "criteria": dict(self.criteria), "statistics": dict(self.statistics)}


def _check(value: Any, ok: bool) -> str:
    return UNKNOWN if value is None else (PASS if ok else FAIL)


def _ts(event: Any) -> datetime | None:
    text = getattr(event, "event_ts", None) if event is not None else None
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")) if text else None
    except ValueError:
        return None


def _cost_bps(sample: Any) -> float | None:
    notional = getattr(sample, "entry_notional", None)
    fee, slip = getattr(sample, "fee", None), getattr(sample, "slippage", None)
    if notional is None or fee is None or slip is None or Decimal(notional) <= 0:
        return None
    return float((Decimal(fee) + Decimal(slip)) / Decimal(notional) * Decimal(10_000))


def _annualized_sharpe(samples: Sequence[Any], nets: Sequence[float]) -> float | None:
    entries = [_ts(s.entry_event) for s in samples]
    exits = [_ts(getattr(s, "exit_event", None)) for s in samples]
    if len(nets) < 2 or any(t is None for t in entries + exits):
        return None
    years = (max(exits) - min(entries)).total_seconds() / 86_400 / DAYS_PER_YEAR
    mean = sum(nets) / len(nets)
    sd = math.sqrt(sum((v - mean) ** 2 for v in nets) / (len(nets) - 1))
    if years <= 0 or sd <= 0:
        return None
    return mean / sd * math.sqrt(len(nets) / years)


FIRST_LIVE_RUNG_PROFILE = "config/small_live/sigforge.yaml"
_ROOT = Path(__file__).resolve().parents[3]


def planned_order_notional_usdt(profile: str = FIRST_LIVE_RUNG_PROFILE, *, root: Path = _ROOT) -> Decimal | None:
    """Per-order notional cap of the first live rung (read-only; None when unreadable).

    A certified candidate trades there first, so the capacity criterion asks whether that
    order size is inside the measured validity of the conservative cost.
    """
    try:
        cfg = yaml.safe_load((root / profile).read_text(encoding="utf-8"))
        return Decimal(str(cfg["capital_thin_limits"]["max_position_notional_usdt"]))
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, ArithmeticError):
        return None


def evaluate_layered_economics(
    samples: Sequence[Any],
    *,
    confirmatory_tests: int | None,
    planned_notional_usdt: Decimal | None,
) -> LayeredEconomics:
    """Layered verdict over the COMPLETE samples of a bound canonical sequence."""
    complete = [s for s in samples if getattr(s, "state", None) == "COMPLETE"]
    nets = [float(s.net_bps) for s in complete if getattr(s, "net_bps", None) is not None]
    n = len(complete)
    stats: dict[str, Any] = {"n": n, "confirmatory_tests": confirmatory_tests}

    dsr = None
    if confirmatory_tests is not None and len(nets) == n and n >= 2:
        try:
            dsr = evaluate_deflated_sharpe(nets, number_of_trials=int(confirmatory_tests)).deflated_sharpe_ratio
        except DeflatedSharpeError:
            dsr = None
    annual = _annualized_sharpe(complete, nets) if len(nets) == n else None
    costs = [_cost_bps(s) for s in complete]
    stressed = None
    if nets and len(nets) == n and all(c is not None for c in costs):
        stressed = sum(nets) / n - (COST_STRESS_MULTIPLIER - 1) * sum(costs) / n
    sources = {_COST_SOURCE.get(str(getattr(s, "provenance", "")), "unknown") for s in complete}
    cost_source = sources.pop() if len(sources) == 1 else ("mixed" if sources else "unknown")
    capacity = None
    if planned_notional_usdt is not None and Decimal(planned_notional_usdt) > 0 and Decimal(planned_notional_usdt) <= \
            Decimal(str(PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT)):
        capacity = True

    stats.update(net_mean_bps=(sum(nets) / n if nets and len(nets) == n else None), dsr=dsr,
                 sharpe_annualized=annual, stressed_net_mean_bps=stressed,
                 planned_notional_usdt=None if planned_notional_usdt is None else str(planned_notional_usdt),
                 validated_notional_usdt=PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT)
    criteria = {
        "n_ge_50": PASS if n >= MIN_SAMPLES else FAIL,
        "dsr_ge_0_95": _check(dsr, (dsr or 0.0) >= DSR_MIN),
        "sharpe_annualized_gt_1_5": _check(annual, (annual or 0.0) > SHARPE_ANNUALIZED_MIN),
        "capacity_within_validated_notional": PASS if capacity else UNKNOWN,
        "net_mean_gt_0_at_2x_cost": _check(stressed, (stressed or 0.0) > 0),
        "cost_source_single": UNKNOWN if cost_source == "unknown" else (FAIL if cost_source == "mixed" else PASS),
    }
    if UNKNOWN in criteria.values():
        verdict = UNKNOWN
    elif all(v == PASS for v in criteria.values()):
        verdict = PASS
    else:
        verdict = FAIL
    return LayeredEconomics(criteria=criteria, cost_source=cost_source, statistics=stats, verdict=verdict)
