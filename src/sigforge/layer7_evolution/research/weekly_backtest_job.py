"""An exploration backtest of a strategy spec, computed once (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071).

``check_spec`` is what a spec must be before it is stored: the fields of the weekly backtest engine, a window
inside the data family's discovery window, a signal that exists. It reads no return. ``run_spec`` loads the
research stores, runs the engine and returns the result with the one exploration-ledger record the run counts
as. The caller (``scripts/research/research_run.py``) appends the record and writes the result.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.funding_semantics import summarize_book_funding_coverage
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
    trial_count_from_ledger,
)

ENGINE = "weekly_backtest/1"
SIGNAL_SOURCES = ("panel_factor", "model_experiment")
MIN_WEEKS = 26
PANEL_UNIVERSE = "u100"  # the weekly factor panel and the model scores exist for the research universe only


class SpecError(ValueError):
    """A strategy spec the engine cannot run; ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise SpecError("WINDOW", f"{what} must be a day, YYYY-MM-DD") from exc


def last_complete_monday(today: date) -> date:
    """The latest Monday whose holding week (to the next Sunday close) has ended before ``today``."""
    monday = today - timedelta(days=today.weekday())
    return monday - timedelta(days=7)


def factor_family(factor: str, library_entries: list[Mapping[str, Any]] | None = None) -> str:
    """The data family of a panel factor: a panel-module factor's own, or an expression entry's declared family."""
    if factor in wd.FACTOR_FAMILY:
        return wd.FACTOR_FAMILY[factor]
    for entry in library_entries or []:
        if entry.get("factor") == factor and entry.get("family") in wd.FAMILY_START:
            return str(entry["family"])
    return "price"  # ret_1d and other price-panel factors that are not library entries


def check_spec(payload: Mapping[str, Any], *, panel_factors: list[str], done_experiments: Mapping[str, str],
               today: date, library_entries: list[Mapping[str, Any]] | None = None,
               universe_symbols: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The canonical spec of ``payload``; ``SpecError`` names the first thing that is not offered.

    ``done_experiments``: finished model experiments with stored scores, id -> the first out-of-sample Monday."""
    universe = payload.get("universe")
    if universe not in wrd.UNIVERSES:
        raise SpecError("UNIVERSE", f"universe must be one of {', '.join(wrd.UNIVERSES)}")
    try:
        rule = wb.check_rule(payload.get("rule") if isinstance(payload.get("rule"), Mapping) else {})
    except wb.RuleError as exc:
        raise SpecError("RULE", str(exc)) from exc
    signal_in = payload.get("signal") if isinstance(payload.get("signal"), Mapping) else None
    family = "price"
    if rule["kind"] == "trend_sign":
        if signal_in:
            raise SpecError("SIGNAL", "trend_sign reads the closes only; it takes no signal")
        signal = None
    else:
        if universe != PANEL_UNIVERSE:
            raise SpecError("UNIVERSE", f"a cross-sectional rule needs the factor panel, which covers {PANEL_UNIVERSE} only")
        source = (signal_in or {}).get("source")
        if source == "panel_factor":
            factor = str((signal_in or {}).get("factor") or "")
            if factor not in panel_factors:
                raise SpecError("SIGNAL", f"{factor!r} is not in the weekly factor panel")
            signal, family = {"source": source, "factor": factor}, factor_family(factor, library_entries)
        elif source == "model_experiment":
            record_id = str((signal_in or {}).get("record_id") or "")
            if record_id not in done_experiments:
                raise SpecError("SIGNAL", f"{record_id!r} is not a finished model experiment with stored scores")
            signal = {"source": source, "record_id": record_id}
        else:
            raise SpecError("SIGNAL", f"signal source must be one of {', '.join(SIGNAL_SOURCES)}")
    start, end = _day(payload.get("start"), "start"), _day(payload.get("end"), "end")
    floor, ceiling = wd.FAMILY_START[family], last_complete_monday(today)
    if signal and signal["source"] == "model_experiment":
        scored_from = date.fromisoformat(done_experiments[signal["record_id"]])
        if start < scored_from:
            raise SpecError("WINDOW", f"start is before {scored_from.isoformat()}, the first out-of-sample week of "
                                      f"{signal['record_id']}")
    if start < floor:
        raise SpecError("WINDOW", f"start is before {floor.isoformat()}, where the {family} discovery window begins")
    if end > ceiling:
        raise SpecError("WINDOW", f"end is after {ceiling.isoformat()}, the last Monday whose week is complete")
    if (end - start).days < 7 * MIN_WEEKS:
        raise SpecError("WINDOW", f"the window must hold at least {MIN_WEEKS} weeks")
    raw_symbols = payload.get("symbols")
    clean_symbols: list[str] | None = None
    if raw_symbols is not None:
        if not isinstance(raw_symbols, (list, tuple)):
            raise SpecError("SYMBOLS", "symbols must be a list of perpetual contract symbols")
        cleaned = sorted({str(s).strip().upper() for s in raw_symbols if str(s).strip()})
        if cleaned:
            if universe_symbols and universe in universe_symbols:
                known = {str(s).strip().upper() for s in universe_symbols[universe]}
                unknown = [s for s in cleaned if s not in known]
                if unknown:
                    raise SpecError("SYMBOLS", f"symbols not in {universe}: {', '.join(unknown[:8])}")
            if rule["kind"] == "quantile_long_short" and len(cleaned) < wb.QUANTILE_MIN_SYMBOLS:
                raise SpecError("SYMBOLS", f"quantile_long_short needs at least {wb.QUANTILE_MIN_SYMBOLS} symbols")
            if rule["kind"] == "count_long_short":
                need = wb.COUNT_MIN_SYMBOLS_PER_LEG * int(rule["per_leg"])
                if len(cleaned) < need:
                    raise SpecError("SYMBOLS", f"count_long_short with per_leg={rule['per_leg']} needs at least {need} symbols")
            clean_symbols = cleaned
    spec_out: dict[str, Any] = {
        "engine": ENGINE, "universe": universe, "signal": signal, "rule": rule, "start": start.isoformat(),
        "end": end.isoformat(), "cost_bps_per_side": wb.COST_BPS_PER_SIDE, "statistics": dict(wb.STATISTICS),
        "data_family": family,
    }
    if clean_symbols is not None:
        spec_out["symbols"] = clean_symbols
    return spec_out


def signal_coverage(data_dir: Path | str, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    """How many Mondays of the window carry the signal, and for how many names. Reads factor values only."""
    signal = spec.get("signal")
    if not signal or signal.get("source") != "panel_factor":
        return None
    values = wrd.load_panel_values(data_dir, [signal["factor"]])[signal["factor"]]
    start, end = date.fromisoformat(spec["start"]), date.fromisoformat(spec["end"])
    counts = sorted(len(v) for d, v in values.items() if start <= d <= end)
    weeks = ((end - start).days // 7) + 1
    return {"weeks_in_window": weeks, "weeks_with_signal": len(counts),
            "median_symbols": counts[len(counts) // 2] if counts else 0}


def run_spec(data_dir: Path | str, record_id: str, name: str, spec: Mapping[str, Any], spec_sha256: str, *,
             scores: Mapping[date, Mapping[str, float]] | None = None, now: datetime | None = None,
             ) -> tuple[dict[str, Any], list[ExplorationRecord]]:
    """Run the engine on the research stores; the result and the exploration record the run counts as."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    if spec.get("engine") != ENGINE:
        raise SpecError("ENGINE", f"spec engine {spec.get('engine')!r} is not {ENGINE}")
    members = wrd.load_members(data_dir, spec["universe"])
    closes, funding = wrd.load_closes(data_dir), wrd.load_funding(data_dir)
    signal_spec = spec.get("signal")
    signal = None
    if signal_spec and signal_spec["source"] == "panel_factor":
        signal = wrd.load_panel_values(data_dir, [signal_spec["factor"]])[signal_spec["factor"]]
    elif signal_spec:
        if scores is None:
            raise SpecError("SIGNAL", f"the scores of {signal_spec['record_id']} could not be read")
        signal = scores
    periods = wb.run(spec["rule"], members_by_month=members, closes_by_symbol=closes, funding=funding,
                     start=date.fromisoformat(spec["start"]), end=date.fromisoformat(spec["end"]), signal=signal,
                     symbols=spec.get("symbols"),
                     cost_bps_per_side=float(spec["cost_bps_per_side"]))
    stats = spec["statistics"]
    summary = wb.summarize(periods, block_weeks=int(stats["block_weeks"]), n_boot=int(stats["n_boot"]),
                           seed=int(stats["seed"]))
    result = {"record_id": record_id, "kind": "strategy_spec", "name": name, "spec": dict(spec),
              "spec_sha256": spec_sha256, "evaluated_at": now.isoformat(), "stat_kind": "EXPLORATORY",
              "summary": summary, "per_year": wb.per_year(periods), "weeks": wb.week_rows(periods),
              "symbols_held": len({s for p in periods for s in p["weights"]}),
              "validation_diagnostics": single_run_validation_diagnostics(
                  [float(p["net"]) for p in periods],
                  number_of_trials=trial_count_from_ledger(data_dir, kind="strategy_spec", record_id=record_id),
                  trial_count_source="LEDGER_KIND_PLUS_CURRENT:strategy_spec",
                  purge_gap=None,
                  post_test_embargo="NOT_APPLICABLE",
              ),
              "funding_diagnostics": summarize_book_funding_coverage(periods, funding)}
    keys = ("weeks", "mean_weekly", "std_weekly", "sharpe_annualized", "mean_weekly_2x_cost", "p_positive_2x_cost")
    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}", unit_id=record_id, utc_day=now.date().isoformat(),
        description=f"exploration backtest: {name}", outcome="RECORDED",
        parameters={"kind": "strategy_spec", "record_id": record_id, "spec_sha256": spec_sha256,
                    "quarter": wd.quarter_of(now.date()), "universe": spec["universe"], "rule": dict(spec["rule"]),
                    "signal": dict(signal_spec) if signal_spec else None, "start": spec["start"], "end": spec["end"]},
        exploratory_stat={"stat_kind": "EXPLORATORY", **{k: summary.get(k) for k in keys}})
    return result, [record]
