"""A model experiment, computed once: several factors combined into one score (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-071). Exploration evidence only.

The protocol is the one of the machine-learning factor evidence (S5, ``ml_factor``) and is fixed: features
ranked cross-sectionally per Monday, the label is the rank of next week's return, an expanding window from
``FIRST_TRAINING_WEEK`` retrained every ``RETRAIN_EVERY_WEEKS`` weeks, out-of-sample from ``OOS_START``, and a
book of ``per_leg`` names a side (``weekly_backtest`` rule ``count_long_short``). A spec chooses the features, one
model of a small whitelist and the seed; with the S5 features and the S5 settings the run returns the S5 weekly
series (``scripts/research/weekly_backtest_anchors.py``).

Features are panel factors, the funding factor, two close features and, since CHG-2026-11-072, whole formula
feature sets (``layer2_factor.feature_sets``): a set counts as inputs of the one model, never as factors of its
own, and the spec records the set's hash so that a set changed since the approval refuses to run.

Only two model families are offered: ridge regression and gradient boosting of depth 3 at most. On about thirty
thousand member-weeks the deeper trees of S5 did worse than the shallow ones; sequence networks are not built.

``check_spec`` reads no return. ``run_spec`` returns the result, the one exploration-ledger record the model
configuration counts as, and the out-of-sample scores (kept so that a strategy spec can use them as its signal).
A trained model is a research artifact: nothing here reaches the trader.
"""
from __future__ import annotations

import statistics
from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import summarize_book_funding_coverage
from sigforge.layer2_factor import feature_sets as fsets
from sigforge.layer2_factor.research_panels import derivative_factors
from sigforge.layer7_evolution.research import funding_carry as fc
from sigforge.layer7_evolution.research import ml_factor as ml
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
    trial_count_from_ledger,
)

PROTOCOL = "ml_factor_walk_forward/1"
FIRST_TRAINING_WEEK = date(2021, 1, 4)
OOS_START = date(2023, 1, 2)
RETRAIN_EVERY_WEEKS = 13
MIN_OOS_WEEKS = 52
FUNDING_FEATURES = ("funding_7d",)  # over the whole funding history, as the S5 evidence computed it
CLOSE_FEATURES = ml.CLOSE_FEATURES
MIN_FEATURES, MAX_FEATURES = 2, 20  # of the features picked one by one; a feature set adds its own
MODEL_FAMILIES = ("ridge", "gbm")
RIDGE_ALPHAS = (0.1, 1.0, 10.0)
GBM_CHOICES = {"n_estimators": (100, 300), "learning_rate": (0.03, 0.1), "max_depth": (2, 3),
               "min_child_samples": (100, 200, 400)}
GBM_FIXED = {"subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "n_jobs": 4, "verbose": -1}
MAX_SEED = 999
S5_PRIOR_CONFIGURATIONS = 3  # the configurations the S5 evidence already ran on this out-of-sample window


class SpecError(ValueError):
    """A model experiment spec that is not offered; ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


S5_PANEL_ORDER = ("ret_1d", "ret_7d", "ret_28d", "vol_28d", "size_qv90", "amihud_28d")


def panel_feature_ids(panel_factors: list[str]) -> list[str]:
    """Panel factors a spec may use as features, in the one order a spec keeps them: the S5 features in the S5
    order, then the others by name. The funding factor is left out: it has its own full-history form.

    The order matters (column sampling of the trees goes by position), so it is fixed here and never chosen."""
    offered = [f for f in panel_factors if f not in FUNDING_FEATURES]
    return [f for f in S5_PANEL_ORDER if f in offered] + sorted(f for f in offered if f not in S5_PANEL_ORDER)


def _subset(value: Any, allowed: tuple[str, ...] | list[str], what: str) -> list[str]:
    items = list(value) if isinstance(value, (list, tuple)) else None
    if items is None or len(set(items)) != len(items) or any(i not in allowed for i in items):
        raise SpecError("FEATURES", f"{what}: each once, from {', '.join(allowed) or 'nothing available'}")
    return [i for i in allowed if i in items]  # the order of the offer, so the same choice is the same spec


def check_model(model: Any) -> dict[str, Any]:
    if not isinstance(model, Mapping) or model.get("family") not in MODEL_FAMILIES:
        raise SpecError("MODEL", f"model family must be one of {', '.join(MODEL_FAMILIES)}")
    if model["family"] == "ridge":
        if model.get("alpha") not in RIDGE_ALPHAS:
            raise SpecError("MODEL", f"ridge alpha must be one of {RIDGE_ALPHAS}")
        return {"family": "ridge", "alpha": float(model["alpha"])}
    chosen = {}
    for key, allowed in GBM_CHOICES.items():
        if model.get(key) not in allowed:
            raise SpecError("MODEL", f"gbm {key} must be one of {allowed}")
        chosen[key] = model[key]
    return {"family": "gbm", **chosen, "num_leaves": 2 ** int(chosen["max_depth"]) - 1, **GBM_FIXED}


def check_spec(payload: Mapping[str, Any], *, panel_factors: list[str], today: date) -> dict[str, Any]:
    """The canonical spec of ``payload``; ``SpecError`` names the first thing that is not offered."""
    features_in = payload.get("features") if isinstance(payload.get("features"), Mapping) else {}
    features = {"panel": _subset(features_in.get("panel") or [], panel_feature_ids(panel_factors), "panel features"),
                "funding": _subset(features_in.get("funding") or [], FUNDING_FEATURES, "funding features"),
                "from_closes": _subset(features_in.get("from_closes") or [], CLOSE_FEATURES, "close features")}
    picked = sum(len(v) for v in features.values())
    sets = _subset(features_in.get("feature_sets") or [], tuple(fsets.FEATURE_SETS), "feature sets")
    features["feature_sets"] = [{"name": name, "sha256": fsets.feature_set_sha256(fsets.FEATURE_SETS[name]),
                                 "features": len(fsets.FEATURE_SETS[name].features)} for name in sets]
    if picked > MAX_FEATURES or picked + sum(s["features"] for s in features["feature_sets"]) < MIN_FEATURES:
        raise SpecError("FEATURES", f"choose at most {MAX_FEATURES} features one by one, and at least {MIN_FEATURES} "
                                    "features in all (a feature set counts with all its features)")
    model = check_model(payload.get("model"))
    seed = payload.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
        raise SpecError("MODEL", f"seed must be a whole number from 0 to {MAX_SEED}")
    ceiling = wbj.last_complete_monday(today)
    try:
        oos_end = date.fromisoformat(str(payload["oos_end"])) if payload.get("oos_end") else ceiling
    except ValueError as exc:
        raise SpecError("WALK_FORWARD", "oos_end must be a day, YYYY-MM-DD") from exc
    if oos_end > ceiling or (oos_end - OOS_START).days < 7 * MIN_OOS_WEEKS:
        raise SpecError("WALK_FORWARD", f"oos_end must lie between {MIN_OOS_WEEKS} weeks after "
                                        f"{OOS_START.isoformat()} and {ceiling.isoformat()}")
    for key in ("first_training_week", "oos_start", "retrain_every_weeks"):
        if payload.get(key) is not None:
            raise SpecError("WALK_FORWARD", f"{key} is fixed by the protocol and cannot be set")
    per_leg = payload.get("per_leg", 10)
    if per_leg not in wb.PER_LEG:
        raise SpecError("BOOK", f"per_leg must be one of {wb.PER_LEG}")
    return {"protocol": PROTOCOL, "universe": wbj.PANEL_UNIVERSE, "features": features, "model": model, "seed": seed,
            "label": "rank of next week's price return minus 0.5",
            "walk_forward": {"first_training_week": FIRST_TRAINING_WEEK.isoformat(), "oos_start": OOS_START.isoformat(),
                             "oos_end": oos_end.isoformat(), "retrain_every_weeks": RETRAIN_EVERY_WEEKS},
            "book": {"rule": {"kind": "count_long_short", "direction": "long", "per_leg": int(per_leg)},
                     "cost_bps_per_side": wb.COST_BPS_PER_SIDE},
            "statistics": dict(wb.STATISTICS)}


def feature_names(spec: Mapping[str, Any]) -> list[str]:
    f = spec["features"]
    names = [*f["panel"], *f["funding"], *f["from_closes"]]
    for used in f.get("feature_sets") or ():
        names += list(fsets.FEATURE_SETS[used["name"]].ids)
    return names


def make_model(spec: Mapping[str, Any]) -> Any:
    """The estimator of a spec, built as the S5 evidence built its own."""
    model, seed = spec["model"], int(spec["seed"])
    if model["family"] == "ridge":
        from sklearn.linear_model import Ridge

        return Ridge(alpha=float(model["alpha"]))
    import lightgbm

    params = {k: v for k, v in model.items() if k != "family"}
    return lightgbm.LGBMRegressor(**params, random_state=seed)


def _rank_ic(scores: Mapping[str, float], rets: Mapping[str, float | None]) -> float | None:
    common = [s for s in scores if rets.get(s) is not None]
    if len(common) < 10:
        return None
    a = ml.cross_sectional_ranks({s: scores[s] for s in common}, common)
    b = ml.cross_sectional_ranks({s: rets[s] for s in common}, common)
    return float(np.corrcoef([a[s] for s in common], [b[s] for s in common])[0, 1])


def run_spec(data_dir: Path | str, record_id: str, name: str, spec: Mapping[str, Any], spec_sha256: str, *,
             now: datetime | None = None) -> tuple[dict[str, Any], list[ExplorationRecord], dict[str, dict[str, float]]]:
    """Fit walk-forward and trade the book; the result, its exploration record and the out-of-sample scores."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    if spec.get("protocol") != PROTOCOL:
        raise SpecError("WALK_FORWARD", f"spec protocol {spec.get('protocol')!r} is not {PROTOCOL}")
    wf, features = spec["walk_forward"], feature_names(spec)
    first, oos_start, oos_end = (date.fromisoformat(wf[k]) for k in ("first_training_week", "oos_start", "oos_end"))
    mondays = tf._mondays(first, oos_end)
    members = wrd.load_members(data_dir, spec["universe"])
    closes, funding = wrd.load_closes(data_dir), wrd.load_funding(data_dir)
    values: dict[str, dict[date, dict[str, float]]] = {f: {} for f in features}
    values.update(wrd.load_panel_values(data_dir, spec["features"]["panel"]))
    for factor in spec["features"]["funding"]:
        for ts, by_sym in derivative_factors(members, funding, {}, days=mondays)[factor].items():
            values[factor][date.fromisoformat(ts[:10])] = by_sym
    for used in spec["features"].get("feature_sets") or ():
        fs = fsets.FEATURE_SETS.get(used["name"])
        if fs is None or fsets.feature_set_sha256(fs) != used["sha256"]:
            raise SpecError("FEATURES", f"the feature set {used['name']!r} changed since the spec was approved")
        values.update(fsets.weekly_feature_values(data_dir, members, fs, mondays))
    rows = ml.feature_rows(members, values, closes, days=mondays, features=features)
    built: list[Any] = []

    def make() -> Any:
        built.append(make_model(spec))
        return built[-1]

    scores, log = ml.walk_forward_scores(rows, make_model=make, first_training_week=first, oos_start=oos_start,
                                         oos_end=oos_end, retrain_every=int(wf["retrain_every_weeks"]))
    rule, cost = spec["book"]["rule"], float(spec["book"]["cost_bps_per_side"])
    periods, prev, ics = [], {}, []
    for day in sorted(scores):
        weights = wb.book_weights(rule, scores[day], rows[day]["vol"])
        periods.append(fc.book_period(weights, prev, closes, funding, day, cost_bps_per_side=cost))
        prev = periods[-1]["weights"]
        ic = _rank_ic(scores[day], rows[day]["ret"])
        if ic is not None:
            ics.append(ic)
    stats = spec["statistics"]
    summary = {**wb.summarize(periods, block_weeks=int(stats["block_weeks"]), n_boot=int(stats["n_boot"]),
                              seed=int(stats["seed"])),
               "rank_ic_mean": statistics.fmean(ics) if ics else None, "rank_ic_weeks": len(ics)}
    last = built[-1] if built else None
    if last is not None and hasattr(last, "booster_"):
        importance = {"kind": "gain", "values": dict(zip(features, (float(v) for v in last.booster_.feature_importance("gain")), strict=True))}
    else:
        importance = {"kind": "coefficient", "values": dict(zip(features, (float(v) for v in getattr(last, "coef_", [])), strict=True))}
    result = {"record_id": record_id, "kind": "model_experiment", "name": name, "spec": dict(spec),
              "spec_sha256": spec_sha256, "evaluated_at": now.isoformat(), "stat_kind": "EXPLORATORY",
              "features": features, "weeks_with_rows": len(rows), "summary": summary, "per_year": wb.per_year(periods),
              "weeks": wb.week_rows(periods), "last_model_importance": importance, "retrainings": log,
              "validation_diagnostics": single_run_validation_diagnostics(
                  [float(p["net"]) for p in periods],
                  number_of_trials=trial_count_from_ledger(data_dir, kind="model_experiment", record_id=record_id),
                  trial_count_source="LEDGER_KIND_PLUS_CURRENT:model_experiment",
                  purge_gap=7,
                  post_test_embargo="NOT_APPLICABLE",
              ),
              "funding_diagnostics": summarize_book_funding_coverage(periods, funding)}
    keys = ("weeks", "mean_weekly", "std_weekly", "sharpe_annualized", "mean_weekly_2x_cost", "p_positive_2x_cost",
            "rank_ic_mean")
    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}", unit_id=record_id, utc_day=now.date().isoformat(),
        description=f"model experiment: {name}", outcome="RECORDED",
        parameters={"kind": "model_experiment", "record_id": record_id, "spec_sha256": spec_sha256,
                    "quarter": wd.quarter_of(now.date()), "model": dict(spec["model"]), "seed": spec["seed"],
                    "features": features, "oos_start": wf["oos_start"], "oos_end": wf["oos_end"]},
        exploratory_stat={"stat_kind": "EXPLORATORY", **{k: summary.get(k) for k in keys}})
    stored = {day.isoformat(): {s: float(v) for s, v in row.items()} for day, row in sorted(scores.items())}
    return result, [record], stored
