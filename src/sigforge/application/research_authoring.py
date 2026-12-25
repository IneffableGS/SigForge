"""Run-once objects of the research workbench: strategy specs, model experiments and factor mining runs
(HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071).

One lifecycle for everything that reads returns: **propose** (anyone holding the API key, an AI session
included) -> **checks that read no return** -> **the owner approves** (the record id typed again and a name) ->
**one run in a child process** (``research_runs``) -> **exploration ledger** -> **a result bound to the spec's
hash**. The same spec cannot be proposed twice; changing anything makes a new record and a new trial.

Everything started here is exploration evidence. It writes no registry under ``docs/registries``, makes nothing
pass, and never reaches the trader: from exploration to confirmation the only roads are a preregistered forward
unit and incubation inside the owner-signed scope.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import cs_mapt_l1_job as l1j
from sigforge.application import cs_mapt_pair_job as mapj
from sigforge.application import cs_mapt_workbench_service as wbsvc
from sigforge.application import research_runs as runs
from sigforge.application.factor_catalog import exploration_ledger_view, noise_benchmark_sharpe
from sigforge.application.research_hypotheses import require_open
from sigforge.application.research_records import (
    CS_MAPT_CS,
    CS_MAPT_EVT,
    CS_MAPT_INTRA,
    CS_MAPT_L1,
    CS_MAPT_PAIRS,
    DEEP_SEQUENCE_MODELS,
    HOLDOUT_TESTS,
    INTRADAY_SPECS,
    MAX_NAME_CHARS,
    MINING_RUNS,
    MODEL_EXPERIMENTS,
    STAT_ARB_PORTFOLIOS,
    STRATEGY_SPECS,
    RecordError,
    RecordStore,
    confirmed,
    spec_sha256 as spec_sha256,
    text,
)
from sigforge.layer2_factor import feature_sets as fsets
from sigforge.layer2_factor.expression_sets import v2 as operator_set_v2
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research import factor_mining as fm
from sigforge.layer7_evolution.research import holdout_test_job as htj
from sigforge.layer7_evolution.research import intraday_backtest as ib
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research import intraday_param_catalog as ipc
from sigforge.layer7_evolution.research import intraday_strategies as istrat
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import stat_arb_portfolio_job as sapj
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research import weekly_research_data as wrd

REPO_ROOT = Path(__file__).resolve().parents[3]
PROPOSED, APPROVED, DECLINED, WITHDRAWN = "PROPOSED", "APPROVED", "DECLINED", "WITHDRAWN"
CLOSED = (DECLINED, WITHDRAWN)


def _root(root: Path | str | None) -> Path:
    return Path(root) if root is not None else REPO_ROOT


# What one kind adds to the common lifecycle: ``check`` turns a payload into (canonical spec, report of the checks
# that read no return); ``form`` is what its page offers.
Check = Callable[[Path, Mapping[str, Any], Path, date], tuple[dict[str, Any], dict[str, Any]]]
Form = Callable[[Path, Path, date], dict[str, Any]]


@dataclass(frozen=True)
class Kind:
    name: str
    store: RecordStore
    check: Check
    form: Form
    quarter_limit: int
    hard_limit: bool  # True: an approval beyond the limit is refused; False: it is a warning
    # the exploration trials one run of a spec counts as, at most (what the cost shown before approval uses)
    trials: Callable[[Mapping[str, Any]], int] = field(default=lambda spec: 1)


def _library_entries(root: Path) -> list[dict[str, Any]]:
    try:
        return list(wd.load_factor_library(root=root)["entries"])
    except (OSError, ValueError):
        return []


def done_model_experiments(data_dir: Path) -> dict[str, str]:
    """Finished model experiments with stored scores: record id -> the first out-of-sample Monday."""
    found: dict[str, str] = {}
    for record in MODEL_EXPERIMENTS.records(data_dir) or []:
        state = runs.status(data_dir, record["record_id"])
        if state and state.get("state") == runs.DONE and (runs.run_dir(data_dir, record["record_id"]) / "scores.json").is_file():
            found[record["record_id"]] = str(record["spec"]["walk_forward"]["oos_start"])
    return found


def done_sequence_models(data_dir: Path) -> list[dict[str, Any]]:
    """Finished deep sequence models whose OOS ``signals.json`` can drive ``ml_signal``."""
    out: list[dict[str, Any]] = []
    for record in reversed(DEEP_SEQUENCE_MODELS.records(data_dir) or []):
        rid = str(record.get("record_id") or "")
        state = runs.status(data_dir, rid)
        if not (state and state.get("state") == runs.DONE and (runs.run_dir(data_dir, rid) / "signals.json").is_file()):
            continue
        res = runs.result(data_dir, rid) or {}
        spec = record.get("spec") or {}
        summ = res.get("summary") or {}
        out.append(
            {
                "record_id": rid,
                "name": record.get("name"),
                "symbol": spec.get("symbol"),
                "timeframe_minutes": spec.get("timeframe_minutes"),
                "architecture": spec.get("architecture"),
                "rank_ic": summ.get("rank_ic"),
                "sharpe_annualized": summ.get("sharpe_annualized"),
            }
        )
    return out


def _universe_symbols(data_dir: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for uni in wrd.UNIVERSES:
        try:
            out[uni] = wrd.available_symbols(data_dir, uni)
        except (OSError, ValueError):
            out[uni] = []
    return out


def _strategy_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    try:
        spec = wbj.check_spec(payload, panel_factors=wrd.panel_factor_ids(data_dir),
                              done_experiments=done_model_experiments(data_dir), today=today,
                              library_entries=_library_entries(root),
                              universe_symbols=_universe_symbols(data_dir))
    except wbj.SpecError as exc:
        raise RecordError(422, exc.code, str(exc)) from exc
    coverage = wbj.signal_coverage(data_dir, spec)
    return spec, {"coverage": coverage,
                  "note": "the checks read the spec and the signal's coverage only; no return is read before the run"}


def _strategy_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    entries = _library_entries(root)
    return {
        "universes": list(wrd.UNIVERSES), "panel_universe": wbj.PANEL_UNIVERSE,
        "symbols_by_universe": _universe_symbols(data_dir),
        "rules": {"kinds": list(wb.RULE_KINDS), "directions": list(wb.DIRECTIONS), "quantiles": list(wb.QUANTILES),
                  "per_leg": list(wb.PER_LEG), "lookbacks_days": list(wb.LOOKBACKS_DAYS),
                  "max_lookbacks": wb.MAX_LOOKBACKS},
        "panel_factors": [{"factor": f, "family": wbj.factor_family(f, entries)} for f in wrd.panel_factor_ids(data_dir)],
        "model_experiments": [{"record_id": rid, "oos_start": start}
                              for rid, start in sorted(done_model_experiments(data_dir).items())],
        "window": {"family_start": {f: d.isoformat() for f, d in wd.FAMILY_START.items()},
                   "last_complete_monday": wbj.last_complete_monday(today).isoformat(), "min_weeks": wbj.MIN_WEEKS},
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE, "statistics": dict(wb.STATISTICS), "engine": wbj.ENGINE,
        "anchors": ["S2-TSMOM-1W (trend_sign)", "S3-FUNDCARRY-1W (quantile_long_short)",
                    "S5-ML-GBM-1W (count_long_short)"],
    }


S5_EVIDENCE_RELPATH = Path("research") / "incubation" / "s5-ml-gbm-1w_evidence.json"


def prior_looks(data_dir: Path) -> dict[str, Any]:
    """How many model configurations have already looked at the shared out-of-sample window."""
    try:
        earlier = len(json.loads((data_dir / S5_EVIDENCE_RELPATH).read_text(encoding="utf-8"))["trials"])
    except (OSError, ValueError, KeyError):
        earlier = None  # the S5 evidence is not on this machine: unknown, not zero
    here = sum(1 for r in MODEL_EXPERIMENTS.records(data_dir) or [] if r.get("status") == APPROVED)
    return {"s5_configurations": earlier, "approved_here": here,
            "total": earlier + here if earlier is not None else None, "oos_start": mxj.OOS_START.isoformat()}


def bar_store_status(data_dir: Path) -> dict[str, Any]:
    """Whether the daily bar store the ``v2`` bar fields read exists, and what its last download reported."""
    path = data_dir / wrd.STORE / operator_set_v2.OHLC_DB
    try:
        status = json.loads((data_dir / wrd.STORE / "ohlc_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        status = {}
    return {"available": path.is_file(), "coverage": status.get("coverage"), "finished_utc": status.get("finished_utc"),
            "rows_left_out_as_differing": status.get("rows_left_out_as_differing")}


def _model_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    try:
        spec = mxj.check_spec(payload, panel_factors=wrd.panel_factor_ids(data_dir), today=today)
    except mxj.SpecError as exc:
        raise RecordError(422, exc.code, str(exc)) from exc
    bars = bar_store_status(data_dir)
    if spec["features"]["feature_sets"] and not bars["available"]:
        raise RecordError(422, "FEATURES", "a feature set reads the daily bar store, which is not there yet: run "
                                           "scripts/research/download_daily_ohlc.py first")
    names = mxj.feature_names(spec)
    return spec, {"features": names[:30],  # the first thirty in the stored order; feature_count says how many there are
                  "feature_count": len(names), "prior_looks": prior_looks(data_dir), "bar_store": bars,
                  "note": "the checks read the spec only; no return is read before the run"}


def _model_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    return {
        "features": {"panel": mxj.panel_feature_ids(wrd.panel_factor_ids(data_dir)),
                     "funding": list(mxj.FUNDING_FEATURES), "from_closes": list(mxj.CLOSE_FEATURES),
                     "min": mxj.MIN_FEATURES, "max": mxj.MAX_FEATURES,
                     "feature_sets": [fsets.describe(fs) for fs in fsets.FEATURE_SETS.values()],
                     "bar_store": bar_store_status(data_dir)},
        "models": {"families": list(mxj.MODEL_FAMILIES), "ridge_alphas": list(mxj.RIDGE_ALPHAS),
                   "gbm": {k: list(v) for k, v in mxj.GBM_CHOICES.items()}, "gbm_fixed": dict(mxj.GBM_FIXED),
                   "max_seed": mxj.MAX_SEED},
        "walk_forward": {"first_training_week": mxj.FIRST_TRAINING_WEEK.isoformat(),
                         "oos_start": mxj.OOS_START.isoformat(),
                         "oos_end": wbj.last_complete_monday(today).isoformat(),
                         "retrain_every_weeks": mxj.RETRAIN_EVERY_WEEKS},
        "per_leg": list(wb.PER_LEG), "cost_bps_per_side": wb.COST_BPS_PER_SIDE, "protocol": mxj.PROTOCOL,
        "universe": wbj.PANEL_UNIVERSE, "prior_looks": prior_looks(data_dir),
        "anchors": ["S5-ML-GBM-1W (S5-RIDGE, S5-GBM-D3)"],
    }


def _mining_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    try:
        spec = fm.check_spec(payload, today=today, data_dir=data_dir)
    except fm.SpecError as exc:
        raise RecordError(422, exc.code, str(exc)) from exc
    panel = wrd.panel_factor_ids(data_dir)
    return spec, {"controls_available": [c for c in spec["controls"] if c in panel],
                  "trials_at_most": spec["budget"] + fm.MAX_SURVIVORS,
                  "note": "the checks read the protocol only; no return is read before the run"}


def _llm_is_configured() -> bool:
    try:
        from sigforge.intelligence.llm_client import llm_configured

        return bool(llm_configured())
    except Exception:  # noqa: BLE001
        return False


def _mining_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    space = fm.search_space()
    return {
        "protocol": fm.PROTOCOL, "searchers": list(fm.SEARCHERS), "budgets": list(fm.BUDGETS),
        "generations": list(fm.GENERATIONS_CHOICES), "llm_configured": _llm_is_configured(),
        "placebo_repeats": list(fm.PLACEBO_REPEATS), "max_seed": fm.MAX_SEED, "expression_set": fm.EXPRESSION_SET,
        "fields": list(fm.FIELDS), "v2_fields": list(fm.available_v2_fields(data_dir)),
        "windows": list(fm.WINDOWS), "space_size": len(space),
        "space_sha256": fm.space_sha256(space), "examples": space[:: max(1, len(space) // 6)][:6],
        "controls": list(fm.LIBRARY_CONTROLS),
        "window": {"start": wd.PRICE_START.isoformat(), "end": wbj.last_complete_monday(today).isoformat(),
                   "direction_share": fm.DIRECTION_SHARE, "min_evaluation_weeks": fm.MIN_EVALUATION_WEEKS},
        "survivors": {"max": fm.MAX_SURVIVORS, "p": fm.SURVIVOR_P, "correlation_cap": fm.CORRELATION_CAP,
                      "quantile": fm.SURVIVOR_QUANTILE},
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE, "universe": wbj.PANEL_UNIVERSE,
    }


def _intraday_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    symbols_meta = ibj.available_symbol_coverages(data_dir)
    try:
        spec = ibj.check_spec(payload, symbols_meta=symbols_meta, today=today)
        seq_id = str((spec.get("params") or {}).get("sequence_model_id") or "").strip()
        if seq_id:
            ibj._load_sequence_signals(data_dir, seq_id)
    except ibj.SpecError as exc:
        report = {"validation_issues": exc.issues} if exc.issues else None
        raise RecordError(422, exc.code, str(exc), report=report) from exc
    coverage = ibj.coverage_check(data_dir, spec)
    conf_snap = payload.get("confirmation") if isinstance(payload.get("confirmation"), Mapping) else None
    return spec, {
        "coverage": coverage,
        "validation_passed": True,
        "strict_confirm": bool(payload.get("strict_confirm")),
        "strategy_version": spec.get("strategy_version"),
        "data_version": spec.get("data_version"),
        "confirmation_snapshot": dict(conf_snap) if conf_snap is not None else None,
        "note": "the checks read the spec and bar coverage only; no return is read before the run",
    }


def _intraday_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    from sigforge.indicators import catalog as ind_cat

    symbols_meta = ibj.available_symbol_coverages(data_dir)
    cat = ind_cat.catalog_view()["indicators"]
    catalog_symbols = [
        {
            "symbol": sym,
            "base_asset": sym[:-4] if sym.endswith("USDT") else sym,
            "quote_asset": "USDT" if sym.endswith("USDT") else "",
            **prof,
            "hydrated": sym in symbols_meta,
            "has_taker_buy_volume": bool((symbols_meta.get(sym) or {}).get("capabilities", {}).get("has_taker_buy_volume")),
            "local_start": (symbols_meta.get(sym) or {}).get("start"),
            "local_end": (symbols_meta.get(sym) or {}).get("end"),
            "local_sources": list((symbols_meta.get(sym) or {}).get("sources") or []),
        }
        for sym, prof in sorted(ipc.BINANCE_USDT_PERP_CATALOG.items())
    ]
    return {
        "engine": ibj.ENGINE,
        "param_catalog_version": ipc.PARAM_CATALOG_VERSION,
        "wizard_steps": list(ipc.WIZARD_STEPS),
        "spec_core_schema": list(ipc.SPEC_CORE_SCHEMA),
        "instrument_schema": list(ipc.INSTRUMENT_SCHEMA),
        "risk_schema": list(ipc.RISK_SCHEMA),
        "teaching_examples": ipc.build_teaching_examples(),
        "form_generated_at": datetime.now(timezone.utc).isoformat(),
        "symbols": list(symbols_meta.values()),
        "catalog_symbols": catalog_symbols,
        "strategies": list(istrat.STRATEGY_METADATA.values()),
        "sequence_models": done_sequence_models(data_dir),
        "indicator_catalog": [
            {
                "id": item["id"],
                "display_name": item["display_name"],
                "category": item["category"],
                "params": item["params"],
                "outputs": item["outputs"],
            }
            for item in cat
        ],
        "exec_timeframes": list(ibj.ALLOWED_EXEC_TIMEFRAMES),
        "default_instrument": dict(ibj.DEFAULT_INSTRUMENT),
        "default_risk": dict(ibj.DEFAULT_RISK),
    }


def _deep_sequence_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    symbols_meta = ibj.available_symbol_coverages(data_dir)
    try:
        spec = dsj.check_spec(payload, symbols_meta=symbols_meta, today=today)
    except dsj.SpecError as exc:
        raise RecordError(422, exc.code, str(exc)) from exc
    coverage = dsj.coverage_check(data_dir, spec)
    return spec, {
        "coverage": coverage,
        "features": list(dsj.FEATURE_NAMES),
        "note": "checks sequence spec and bar availability only; training runs in isolated CPU subprocess",
    }


def _deep_sequence_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    symbols_meta = ibj.available_symbol_coverages(data_dir)
    return {
        "engine": dsj.ENGINE,
        "protocol": dsj.PROTOCOL,
        "symbols": list(symbols_meta.values()),
        "architectures": list(dsj.ARCHITECTURES),
        "timeframes": list(dsj.ALLOWED_TIMEFRAMES),
        "seq_lengths": list(dsj.SEQ_LENGTHS),
        "horizons": list(dsj.HORIZONS),
        "hidden_dims": list(dsj.HIDDEN_DIMS),
        "num_layers": list(dsj.NUM_LAYERS_CHOICES),
        "n_folds": list(dsj.FOLDS_CHOICES),
        "epochs": list(dsj.EPOCHS_CHOICES),
        "dropouts": list(dsj.DROPOUTS),
        "learning_rates": list(dsj.LEARNING_RATES),
        "max_seed": dsj.MAX_SEED,
        "features": list(dsj.FEATURE_NAMES),
        "cost_bps_per_side": dsj.COST_BPS_PER_SIDE,
    }


def _done_holdout_targets(data_dir: Path, today: date) -> list[dict[str, Any]]:
    """Finished exploratory specs eligible for one-shot holdout verification."""
    yesterday = (today - timedelta(days=1)).isoformat()
    last_mon = wbj.last_complete_monday(today).isoformat()
    targets: list[dict[str, Any]] = []
    for kind_name, store in (("intraday_spec", INTRADAY_SPECS), ("strategy_spec", STRATEGY_SPECS)):
        for rec in reversed(store.records(data_dir) or []):
            if rec.get("status") != APPROVED:
                continue
            rid = str(rec.get("record_id") or "")
            run = runs.status(data_dir, rid)
            if not (run and run.get("state") == runs.DONE and run.get("has_result")):
                continue
            res = runs.result(data_dir, rid) or {}
            spec = rec.get("spec") or {}
            end_day = str(spec.get("end") or "")
            try:
                next_day = (date.fromisoformat(end_day) + timedelta(days=1)).isoformat()
            except ValueError:
                next_day = ""
            if kind_name == "intraday_spec":
                suggested_end = yesterday if next_day and next_day < yesterday else ""
                targets.append({
                    "target_kind": kind_name,
                    "record_id": rid,
                    "name": rec.get("name"),
                    "strategy_id": spec.get("strategy_id"),
                    "symbol": spec.get("symbol"),
                    "start": spec.get("start"),
                    "end": end_day,
                    "spec_sha256": rec.get("spec_sha256"),
                    "hypothesis_id": rec.get("hypothesis_id"),
                    "summary": res.get("summary"),
                    "suggested_clean_start": next_day if suggested_end else "",
                    "suggested_clean_end": suggested_end,
                })
            else:
                suggested_end = last_mon if next_day and next_day < last_mon else ""
                targets.append({
                    "target_kind": kind_name,
                    "record_id": rid,
                    "name": rec.get("name"),
                    "strategy_id": (spec.get("rule") or {}).get("kind"),
                    "universe": spec.get("universe"),
                    "start": spec.get("start"),
                    "end": end_day,
                    "spec_sha256": rec.get("spec_sha256"),
                    "hypothesis_id": rec.get("hypothesis_id"),
                    "summary": res.get("summary"),
                    "suggested_clean_start": next_day if suggested_end else "",
                    "suggested_clean_end": suggested_end,
                })
    return targets


def _holdout_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    scores = None
    target_kind = str(payload.get("target_kind") or "")
    target_id = str(payload.get("target_record_id") or "")
    if target_kind == "strategy_spec" and target_id:
        for rec in STRATEGY_SPECS.records(data_dir) or []:
            if rec.get("record_id") == target_id:
                sig = (rec.get("spec") or {}).get("signal") or {}
                if sig.get("source") == "model_experiment" and sig.get("record_id"):
                    scores_path = runs.run_dir(data_dir, str(sig["record_id"])) / "scores.json"
                    try:
                        body = json.loads(scores_path.read_text(encoding="utf-8"))
                        scores = {
                            date.fromisoformat(day): {s: float(v) for s, v in row.items()}
                            for day, row in (body.get("scores") or {}).items()
                        }
                    except (OSError, ValueError):
                        scores = None
                break
    try:
        spec, report = htj.check_spec(data_dir, payload, root=root, today=today, scores=scores)
    except htj.HoldoutSpecError as exc:
        raise RecordError(422, exc.code, str(exc), report=exc.conflicts) from exc
    return spec, report


def _holdout_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    symbols_meta = ibj.available_symbol_coverages(data_dir)
    return {
        "engine": htj.ENGINE,
        "target_kinds": list(htj.ALLOWED_TARGET_KINDS),
        "isolation_modes": list(htj.ALLOWED_ISOLATION_MODES),
        "targets": _done_holdout_targets(data_dir, today),
        "available_symbols": list(symbols_meta.values()),
        "yesterday": (today - timedelta(days=1)).isoformat(),
        "last_complete_monday": wbj.last_complete_monday(today).isoformat(),
    }


def _stat_arb_portfolio_check(data_dir: Path, payload: Mapping[str, Any], root: Path, today: date) -> tuple[dict, dict]:
    del root
    try:
        spec = sapj.check_spec(payload, today=today)
    except sapj.SpecError as exc:
        raise RecordError(422, exc.code, str(exc)) from exc
    coverage = sapj.coverage_check(data_dir, spec)
    return spec, {
        "coverage": coverage,
        "estimated_candidate_trials": sapj.estimated_trials(spec),
        "note": "checks stat-arb spec and tradable bar coverage only; no return is read before the run",
    }


def _stat_arb_portfolio_form(data_dir: Path, root: Path, today: date) -> dict[str, Any]:
    del root
    return {
        "engine": sapj.ENGINE,
        "modes": list(sapj.MODES),
        "allocation_methods": list(sapj.ALLOWED_ALLOCATIONS),
        "min_symbols": sapj.MIN_SYMBOLS,
        "max_symbols": sapj.MAX_SYMBOLS,
        "available_u100_symbols": _universe_symbols(data_dir).get("u100", []),
        "yesterday": (today - timedelta(days=1)).isoformat(),
        "cost_bps_per_side": 8.5,
    }


WORKBENCH_KINDS = ("cs_mapt_cs", "cs_mapt_intra", "cs_mapt_evt")

KINDS: dict[str, Kind] = {
    mapj.KIND: Kind(mapj.KIND, CS_MAPT_PAIRS, mapj.check, mapj.form, 1, True, trials=lambda spec: 5),
    l1j.KIND: Kind(l1j.KIND, CS_MAPT_L1, l1j.check, l1j.form, 4, True,
                   trials=lambda spec: int((spec.get("budget") or {}).get("trial_units", 8))),
    "cs_mapt_cs": Kind("cs_mapt_cs", CS_MAPT_CS, wbsvc.make_kind_check("CS-MAPT-CS"),
                       wbsvc.make_kind_form("CS-MAPT-CS"), 30, True, trials=wbsvc.trials_for_spec),
    "cs_mapt_intra": Kind("cs_mapt_intra", CS_MAPT_INTRA, wbsvc.make_kind_check("CS-MAPT-INTRA"),
                          wbsvc.make_kind_form("CS-MAPT-INTRA"), 30, True, trials=wbsvc.trials_for_spec),
    "cs_mapt_evt": Kind("cs_mapt_evt", CS_MAPT_EVT, wbsvc.make_kind_check("CS-MAPT-EVT"),
                        wbsvc.make_kind_form("CS-MAPT-EVT"), 30, True, trials=wbsvc.trials_for_spec),
    "strategy_spec": Kind("strategy_spec", STRATEGY_SPECS, _strategy_check, _strategy_form, 12, False),
    "intraday_spec": Kind("intraday_spec", INTRADAY_SPECS, _intraday_check, _intraday_form, 24, False),
    "model_experiment": Kind("model_experiment", MODEL_EXPERIMENTS, _model_check, _model_form, 6, False),
    "deep_sequence": Kind("deep_sequence", DEEP_SEQUENCE_MODELS, _deep_sequence_check, _deep_sequence_form, 24, False),
    # one mining run a quarter, refused beyond that: searching the same history again is adaptive reuse
    "mining_run": Kind("mining_run", MINING_RUNS, _mining_check, _mining_form, 1, True,
                       trials=lambda spec: int(spec["budget"]) + fm.MAX_SURVIVORS),
    "holdout_test": Kind("holdout_test", HOLDOUT_TESTS, _holdout_check, _holdout_form, 12, False,
                         trials=lambda spec: 0),
    "stat_arb_portfolio": Kind("stat_arb_portfolio", STAT_ARB_PORTFOLIOS, _stat_arb_portfolio_check,
                               _stat_arb_portfolio_form, 12, False, trials=sapj.estimated_trials),
}


def _kind(name: str) -> Kind:
    if name not in KINDS:
        raise RecordError(404, "UNKNOWN_KIND", f"no run-once kind {name!r}")
    return KINDS[name]


# --- budget and cost -------------------------------------------------------------------------------------------------

def budget(kind: Kind, records: list[Mapping[str, Any]], today: date) -> dict[str, Any]:
    """Approvals of this kind in the current data quarter against the quarterly limit."""
    quarter = wd.quarter_of(today)
    used = sum(1 for r in records if r.get("status") == APPROVED and r.get("decided_at")
               and wd.quarter_of(date.fromisoformat(str(r["decided_at"])[:10])) == quarter)
    return {"quarter": quarter, "used": used, "limit": kind.quarter_limit, "hard": kind.hard_limit,
            "exceeded": used >= kind.quarter_limit}


def trial_cost(data_dir: Path, trials: int = 1, *, now: datetime | None = None) -> dict[str, Any]:
    """What ``trials`` more exploration trials do to the cumulative count and the noise benchmark."""
    ledger = exploration_ledger_view(data_dir, now=now)
    total, sample = int(ledger["total"]), ledger["noise_benchmark"]["sample_periods"]
    return {"trials_now": total, "trials_after": total + trials, "sample_periods": sample,
            "noise_benchmark_now": noise_benchmark_sharpe(total, sample),
            "noise_benchmark_after": noise_benchmark_sharpe(total + trials, sample)}


# --- propose ---------------------------------------------------------------------------------------------------------

def _draft(kind: Kind, data_dir: Path, payload: Mapping[str, Any], root: Path, now: datetime) -> tuple[dict, dict, str]:
    name = text(payload.get("name"), 120)
    if not name:
        raise RecordError(422, "NAME", "a name is required")
    spec, report = kind.check(data_dir, payload, root, now.date())
    sha = spec_sha256(spec)
    records = kind.store.read(data_dir)[kind.store.key]
    if kind.name in WORKBENCH_KINDS:
        cur_bundle = report.get("code_bundle_sha256")
        cur_grant = report.get("grant_sha256")
        same = next(
            (
                r
                for r in records
                if r.get("spec_sha256") == sha
                and r.get("status") not in CLOSED
                and (
                    (cur_bundle and (r.get("checks") or {}).get("code_bundle_sha256") == cur_bundle)
                    or (cur_grant and (r.get("checks") or {}).get("grant_sha256") == cur_grant)
                    or (not cur_bundle and not cur_grant)
                )
            ),
            None,
        )
    else:
        same = next((r for r in records if r.get("spec_sha256") == sha and r.get("status") not in CLOSED), None)
    if same is not None:
        raise RecordError(409, "DUPLICATE_SPEC", f"{same['record_id']} already has this exact spec; a spec runs once, "
                                                 "and a changed spec is a new record and a new trial")
    report = {**report, "spec": spec, "spec_sha256": sha, "budget": budget(kind, records, now.date()),
              "cost": trial_cost(data_dir, kind.trials(spec), now=now)}
    return spec, report, name


def check(kind_name: str, data_dir: Path | str, payload: Mapping[str, Any], *, now: datetime | None = None,
          root: Path | str | None = None) -> dict[str, Any]:
    """The report of a proposal that is not saved (the form's "check" button)."""
    kind = _kind(kind_name)
    _, report, _ = _draft(kind, Path(data_dir), payload, _root(root), now or datetime.now(timezone.utc))
    return report


def submit(kind_name: str, data_dir: Path | str, payload: Mapping[str, Any], *, now: datetime | None = None,
           root: Path | str | None = None) -> dict[str, Any]:
    """Check and save a proposal (status PROPOSED). Nothing runs until the owner approves it."""
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    submitted_by = text(payload.get("submitted_by"), MAX_NAME_CHARS)
    if not submitted_by:
        if kind_name == "intraday_spec":
            submitted_by = "owner"
        else:
            raise RecordError(422, "SUBMITTED_BY", "the submitter's name is required")
    hypothesis_id = require_open(data_dir, payload.get("hypothesis_id"))
    with kind.store.lock:
        spec, report, name = _draft(kind, data_dir, payload, _root(root), now)
        store = kind.store.read(data_dir)
        record = {"record_id": kind.store.next_id(store, now), "kind": kind.name, "status": PROPOSED, "name": name,
                  "spec": spec, "spec_sha256": report["spec_sha256"], "checks": report, "hypothesis_id": hypothesis_id,
                  "submitted_by": submitted_by, "submitted_at": now.isoformat(), "decided_by": None,
                  "decided_at": None, "decision_note": None,
                  "history": [{"at": now.isoformat(), "by": submitted_by, "action": PROPOSED, "note": ""}]}
        store[kind.store.key].append(record)
        kind.store.write(data_dir, store, now)
    return record


# --- decide ----------------------------------------------------------------------------------------------------------

def _decide(record: dict[str, Any], status: str, who: str, note: Any, now: datetime) -> None:
    record.update(status=status, decided_by=who, decided_at=now.isoformat(), decision_note=text(note))
    record["history"] = [*record.get("history", []), {"at": now.isoformat(), "by": who, "action": status,
                                                      "note": text(note)}]


def _pending(kind: Kind, store: Mapping[str, Any], record_id: str) -> dict[str, Any]:
    record = kind.store.find(store, record_id)
    if record.get("status") != PROPOSED:
        raise RecordError(409, "NOT_PROPOSED", f"{record_id} is {record.get('status')}, not {PROPOSED}")
    return record


def approve(kind_name: str, data_dir: Path | str, record_id: str, *, confirm: str, approved_by: str, note: str = "",
            now: datetime | None = None, root: Path | str | None = None,
            start: Callable[..., dict[str, Any]] | None = None,
            spec_confirmation: str | None = None) -> dict[str, Any]:
    """The owner's approval: the record becomes APPROVED and its one run starts in a child process."""
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = _pending(kind, store, record_id)
        who = confirmed(record_id, confirm, approved_by)
        if spec_sha256(record["spec"]) != record["spec_sha256"]:
            raise RecordError(409, "SPEC_CHANGED", f"the stored spec of {record_id} no longer matches its hash")
        used = budget(kind, store[kind.store.key], now.date())
        if used["exceeded"] and kind.hard_limit:
            raise RecordError(409, "BUDGET", f"{used['used']} of {used['limit']} runs of this kind are already "
                                             f"approved in {used['quarter']}")
        if runs.active(data_dir) is not None:
            raise RecordError(409, "RUN_BUSY", "another research run is queued or running; one run at a time")
        if kind.name == mapj.KIND:
            mapj.confirm_spec(data_dir, _root(root), record, who, spec_confirmation)
            mapj.reserve(data_dir, record, now)
            record["confirmed_pair_sha256"] = spec_confirmation
        elif kind.name == l1j.KIND:
            l1j.confirm_spec(data_dir, _root(root), record, who, spec_confirmation)
            l1j.reserve(data_dir, record, now)
            record["confirmed_l1_sha256"] = spec_confirmation
        elif kind.name in WORKBENCH_KINDS:
            wbsvc.confirm_and_reserve_workbench(kind.name, data_dir, _root(root), record, who, spec_confirmation, now)
            record["confirmed_workbench_sha256"] = spec_confirmation
        _decide(record, APPROVED, who, note, now)
        kind.store.write(data_dir, store, now)
        try:
            run = (start or runs.start)(data_dir, kind.name, record_id, root=_root(root))
        except RecordError:
            # the approval stands (it is the owner's decision); the run can be started again with ``retry``
            raise
    return {"ok": True, "record_id": record_id, "status": APPROVED, "run": run}


def decline(kind_name: str, data_dir: Path | str, record_id: str, *, confirm: str, approved_by: str, note: str = "",
            now: datetime | None = None) -> dict[str, Any]:
    kind, now = _kind(kind_name), now or datetime.now(timezone.utc)
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = _pending(kind, store, record_id)
        _decide(record, DECLINED, confirmed(record_id, confirm, approved_by), note, now)
        kind.store.write(data_dir, store, now)
    return {"ok": True, "record_id": record_id, "status": DECLINED}


def withdraw(kind_name: str, data_dir: Path | str, record_id: str, *, by: str, note: str = "",
             now: datetime | None = None) -> dict[str, Any]:
    kind, now = _kind(kind_name), now or datetime.now(timezone.utc)
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = _pending(kind, store, record_id)
        _decide(record, WITHDRAWN, confirmed(record_id, record_id, by), note, now)
        kind.store.write(data_dir, store, now)
    return {"ok": True, "record_id": record_id, "status": WITHDRAWN}


def retry(kind_name: str, data_dir: Path | str, record_id: str, *, confirm: str, approved_by: str,
          now: datetime | None = None, root: Path | str | None = None,
          start: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Start the run of an approved record again after it failed without a result (it looked at nothing).

    A run that wrote a result is never started again."""
    if kind_name == mapj.KIND:
        raise RecordError(409, "PAIR_NO_RETRY", "the joint pair attempt cannot be retried")
    if kind_name == l1j.KIND:
        raise RecordError(409, "L1_NO_RETRY", "the L1 factor statistics attempt cannot be retried")
    if kind_name in WORKBENCH_KINDS:
        raise RecordError(409, "WORKBENCH_NO_RETRY", "CS-MAPT workbench attempts cannot be retried (retries=0)")
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = kind.store.find(store, record_id)
        who = confirmed(record_id, confirm, approved_by)
        state = runs.status(data_dir, record_id)
        if record.get("status") != APPROVED or (state is not None and state.get("state") != runs.FAILED):
            raise RecordError(409, "NOT_RETRIABLE", f"{record_id} is not an approved record whose run failed")
        if state is not None and state.get("has_result"):
            raise RecordError(409, "ALREADY_RUN", f"{record_id} already has a result; it never runs twice")
        record["history"] = [*record.get("history", []), {"at": now.isoformat(), "by": who, "action": "RETRY", "note": ""}]
        kind.store.write(data_dir, store, now)
        run = (start or runs.start)(data_dir, kind.name, record_id, root=_root(root))
    return {"ok": True, "record_id": record_id, "status": APPROVED, "run": run}


def archive(
    kind_name: str,
    data_dir: Path | str,
    record_id: str,
    *,
    archived: bool = True,
    by: str = "",
    note: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Toggle soft-archive visibility on a finished/closed record without altering ledger trials or hashes."""
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    actor = text(by, MAX_NAME_CHARS) or "operator"
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = kind.store.find(store, record_id)
        run = runs.status(data_dir, record_id) if record.get("status") == APPROVED else None
        if effective_state(record, run) in (runs.QUEUED, runs.RUNNING):
            raise RecordError(409, "ACTIVE_RUN", f"{record_id} is currently queued or running and cannot be archived")
        record["archived"] = bool(archived)
        record["archived_at"] = now.isoformat() if archived else None
        record["archived_by"] = actor if archived else None
        record["history"] = [
            *record.get("history", []),
            {"at": now.isoformat(), "by": actor, "action": "ARCHIVE" if archived else "UNARCHIVE", "note": text(note)},
        ]
        kind.store.write(data_dir, store, now)
    return {"ok": True, "record_id": record_id, "archived": bool(archived)}


def delete_record(
    kind_name: str,
    data_dir: Path | str,
    record_id: str,
    *,
    by: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Delete a non-running record from its JSON store."""
    del by
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    with kind.store.lock:
        store = kind.store.read(data_dir)
        record = kind.store.find(store, record_id)
        run = runs.status(data_dir, record_id) if record.get("status") == APPROVED else None
        if effective_state(record, run) in (runs.QUEUED, runs.RUNNING):
            raise RecordError(409, "ACTIVE_RUN", f"{record_id} is currently queued or running and cannot be deleted")
        store[kind.store.key] = [r for r in store.get(kind.store.key, []) if r.get("record_id") != record_id]
        kind.store.write(data_dir, store, now)
    return {"ok": True, "record_id": record_id, "deleted": True}


# --- the read model --------------------------------------------------------------------------------------------------

def effective_state(record: Mapping[str, Any], run: Mapping[str, Any] | None) -> str:
    """PROPOSED / DECLINED / WITHDRAWN from the record; QUEUED / RUNNING / DONE / FAILED from its run."""
    if record.get("status") != APPROVED:
        return str(record.get("status"))
    return str(run.get("state")) if run else runs.FAILED


def record_view(data_dir: Path, record: Mapping[str, Any], *, with_result: bool = False) -> dict[str, Any]:
    run = runs.status(data_dir, record["record_id"]) if record.get("status") == APPROVED else None
    out = {
        **record,
        "archived": bool(record.get("archived", False)),
        "state": effective_state(record, run),
        "run": run,
    }
    found = runs.result(data_dir, record["record_id"]) if run and run.get("has_result") else None
    if found is not None:
        out["summary"] = found.get("summary")
        if with_result:
            out["result"] = found
    if run and run.get("state") == runs.FAILED:
        out["log_tail"] = runs.log_tail(data_dir, record["record_id"], 15)
    return out


def view(kind_name: str, data_dir: Path | str, *, now: datetime | None = None,
         root: Path | str | None = None) -> dict[str, Any]:
    """Records (newest first) with their run state and summary, the form's choices, the budget and the cost."""
    kind, data_dir, now = _kind(kind_name), Path(data_dir), now or datetime.now(timezone.utc)
    detail = None
    try:
        records = list(reversed(kind.store.read(data_dir)[kind.store.key]))
    except RecordError as exc:
        records, detail = [], str(exc)
    return {
        "kind": kind.name, "records": [record_view(data_dir, r) for r in records],
        "pending": sum(r.get("status") == PROPOSED for r in records), "detail": detail,
        "form": kind.form(data_dir, _root(root), now.date()), "budget": budget(kind, records, now.date()),
        "cost": trial_cost(data_dir, now=now), "active_run": runs.active(data_dir), "stat_kind": "EXPLORATORY",
        "source": "run-once records / research runs / exploration ledger (read-only)",
    }


def detail(kind_name: str, data_dir: Path | str, record_id: str) -> dict[str, Any]:
    """One record with its full result (the weekly rows) and the tail of its log."""
    kind, data_dir = _kind(kind_name), Path(data_dir)
    record = kind.store.find(kind.store.read(data_dir), record_id)
    body = {**record_view(data_dir, record, with_result=True), "log_tail": runs.log_tail(data_dir, record_id, 40)}
    from sigforge.layer7_evolution.research.simulation_ledger import read_simulation_ledger

    ledger = read_simulation_ledger(runs.run_dir(data_dir, record_id))
    if ledger is not None:
        body["simulation_ledger"] = ledger
    return body


def evaluate_pbo_for_records(
    data_dir: Path | str,
    record_ids: Sequence[str],
    *,
    n_blocks: int = 16,
) -> dict[str, Any]:
    """Read-only CSCV PBO diagnostic across completed exploratory records."""
    import re

    from sigforge.application.research_comparison import comparison_series
    from sigforge.layer7_evolution.research.pbo import PBOError
    from sigforge.layer7_evolution.research.validation_diagnostics import (
        evaluate_multi_config_pbo,
        unavailable_pbo,
    )

    ids = [rid.strip() for rid in record_ids]
    if len(ids) < 2:
        return unavailable_pbo(ids, n_blocks, "FEWER_THAN_TWO_RECORDS")
    if len(ids) > 16:
        return unavailable_pbo(ids, n_blocks, "PBO_RECORD_BUDGET_EXCEEDED")
    if len(set(ids)) != len(ids) or any(not re.fullmatch(r"[a-zA-Z0-9_-]+", rid) for rid in ids):
        return unavailable_pbo(ids, n_blocks, "INVALID_OR_DUPLICATE_RECORD_ID")

    series: dict[str, dict[int, float]] = {}
    hashes: set[str] = set()
    contract = None
    for rid in ids:
        result = runs.result(data_dir, rid)
        if not result or result.get("record_id") != rid:
            return unavailable_pbo(ids, n_blocks, f"MISSING_OR_MISMATCHED_RESULT:{rid}")
        directory = runs.run_dir(data_dir, rid)
        if (directory / "status.json").exists():
            # runs.status() can persist a heartbeat timeout. Diagnostics must be read-only.
            try:
                state = json.loads((directory / "status.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = None
            if not isinstance(state, dict) or state.get("state") != runs.DONE:
                return unavailable_pbo(ids, n_blocks, f"INCOMPLETE_RUN:{rid}")
        try:
            key, values = comparison_series(result)
            digest = result["spec_sha256"]
            if not re.fullmatch("[a-f0-9]{64}", digest):
                raise PBOError("INVALID_SPEC_ID")
            if result["kind"] in ("strategy_spec", "model_experiment", "intraday_spec"):
                if spec_sha256(result["spec"]) != digest:
                    raise PBOError("SPEC_HASH_MISMATCH")
            elif result["kind"] == "stat_arb_pair":
                # PairBacktestSpec hashes its canonical parameters before the
                # run adds funding_modeled. Deduplicate both encodings by native identity.
                from sigforge.core.canonical_json import canonical_json

                native = {k: v for k, v in result["spec"].items() if k != "funding_modeled"}
                native_hash = hashlib.sha256(canonical_json(native).encode()).hexdigest()
                if digest not in (native_hash, spec_sha256(result["spec"])):
                    raise PBOError("SPEC_HASH_MISMATCH")
                digest = native_hash
            elif result["kind"] == "stat_arb_portfolio":
                # The job replaces the engine digest with the author's request digest.
                # Rebuild the effective parameters from the same source as run_spec.
                store = STAT_ARB_PORTFOLIOS
                request = store.find(store.read(data_dir), rid)
                if digest != request["spec_sha256"] or digest != spec_sha256(request["spec"]):
                    raise PBOError("SPEC_HASH_MISMATCH")
                if request["spec"]["mode"] != "rolling_walk_forward":
                    raise PBOError("UNSUPPORTED_PERIOD_CONTRACT")
                effective = sapj.rolling_spec(request["spec"]).to_dict()
                effective["funding_modeled"] = result["spec"]["funding_modeled"]
                digest = spec_sha256(effective)
                if digest != spec_sha256(result["spec"]):
                    raise PBOError("EFFECTIVE_SPEC_MISMATCH")
            if digest in hashes:
                raise PBOError("DUPLICATE_CONFIG")
            if contract is not None and key != contract:
                raise PBOError("INCOMPATIBLE_RETURN_CONTRACT")
        except PBOError as exc:
            return unavailable_pbo(ids, n_blocks, f"{exc}:{rid}")
        except (RecordError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
            return unavailable_pbo(ids, n_blocks, f"INVALID_COMPARISON_INPUT:{rid}")
        contract = key
        hashes.add(digest)
        series[rid] = values

    common = sorted(set.intersection(*(set(rows) for rows in series.values())))
    if not common:
        return unavailable_pbo(ids, n_blocks, "NO_COMMON_PERIODS")
    aligned = {rid: [rows[t] for t in common] for rid, rows in series.items()}
    return evaluate_multi_config_pbo(aligned, n_blocks=n_blocks)
