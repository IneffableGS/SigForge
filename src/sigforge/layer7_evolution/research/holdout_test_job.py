"""One-shot confirmatory holdout test validator and runner (UI-initiated).

A holdout test binds immutably to a declared exploratory ``intraday_spec`` (``IS-*``) or
``strategy_spec`` (``SP-*``) via its frozen ``spec_sha256``. It refuses (fail-closed)
before saving or running whenever the requested ``[start, end]`` window overlaps:

- any existing holdout test (in ``holdout_tests.json`` or ``data_usage_ui.jsonl``),
- any exploratory backtest on overlapping strategy/symbol dates, or
- conflicting historical uses recorded in ``docs/registries/data_usage.json``.

Once executed (one shot), it records the outcome into the workspace confirmatory test log
(``research/confirmatory_tests_ui.jsonl``) and consumes the window permanently in the
workspace data-usage log (``research/data_usage_ui.jsonl``).
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.research_records import (
    HOLDOUT_TESTS,
    INTRADAY_SPECS,
    STRATEGY_SPECS,
    RecordError,
)
from sigforge.layer7_evolution.research import intraday_backtest as ib
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.data_usage import DATA_USAGE_PATH, holdout_conflicts
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord

ENGINE = "holdout_test/1"
CONFIRMATORY_UI_RELPATH = Path("research") / "confirmatory_tests_ui.jsonl"
DATA_USAGE_UI_RELPATH = Path("research") / "data_usage_ui.jsonl"
ALLOWED_TARGET_KINDS = ("intraday_spec", "strategy_spec")
ALLOWED_ISOLATION_MODES = ("forward_clean", "strict_clean")
CLOSED_STATUSES = ("DECLINED", "WITHDRAWN")
GLOBAL_PRICE_WARN_IDS = frozenset({"PRICE-EARLY-RESEARCH", "DISCOVERY-WEEKLY-U100-PRICE"})


class HoldoutSpecError(ValueError):
    """Fail-closed validation error on a holdout test specification."""

    def __init__(self, code: str, message: str, *, conflicts: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.conflicts = conflicts


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise HoldoutSpecError("WINDOW", f"{what} must be YYYY-MM-DD") from exc


def _overlaps(s1: date, e1: date, s2: date, e2: date) -> bool:
    return s1 <= e2 and s2 <= e1


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def _append_jsonl(path: Path, entry: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False) + "\n")


def load_ui_confirmatory_tests(data_dir: Path | str) -> list[dict[str, Any]]:
    return _read_jsonl(Path(data_dir) / CONFIRMATORY_UI_RELPATH)


def load_ui_data_usage(data_dir: Path | str) -> list[dict[str, Any]]:
    return _read_jsonl(Path(data_dir) / DATA_USAGE_UI_RELPATH)


def _target_record(data_dir: Path, target_kind: str, target_record_id: str) -> dict[str, Any]:
    if target_kind not in ALLOWED_TARGET_KINDS:
        raise HoldoutSpecError("TARGET_KIND", f"target_kind must be one of {ALLOWED_TARGET_KINDS}")
    store = INTRADAY_SPECS if target_kind == "intraday_spec" else STRATEGY_SPECS
    try:
        rec = store.find(store.read(data_dir), str(target_record_id).strip())
    except RecordError as exc:
        raise HoldoutSpecError("TARGET_NOT_FOUND", f"target record {target_record_id!r} not found in {target_kind}") from exc
    if rec.get("status") in CLOSED_STATUSES:
        raise HoldoutSpecError("TARGET_CLOSED", f"target record {target_record_id} is {rec.get('status')} and cannot be verified")
    return rec


def _registry_conflict_split(
    family: str,
    symbols: list[str],
    start: date,
    end: date,
    *,
    root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split ``docs/registries/data_usage.json`` hits into strict bounded vs global/ongoing factor warnings."""
    hits = holdout_conflicts(family, symbols, start, end, path=root / DATA_USAGE_PATH, root=root)
    blocking: list[dict[str, Any]] = []
    advisory: list[dict[str, Any]] = []
    for entry in hits:
        entry_info = {
            "id": entry.get("id"),
            "family": entry.get("family"),
            "start": entry.get("start"),
            "end": entry.get("end"),
            "used_by": entry.get("used_by"),
        }
        # Open-ended global panel entries (start=None or end=None on cross-sectional panel) are flagged as
        # advisory in forward_clean mode, whereas bounded / exact-symbol overlaps always block.
        is_global_advisory = (
            entry.get("id") in GLOBAL_PRICE_WARN_IDS
            or (entry.get("symbols") == "all" and (entry.get("start") is None or entry.get("end") is None))
        )
        if is_global_advisory:
            advisory.append(entry_info)
        else:
            blocking.append(entry_info)
    return blocking, advisory


def check_clean_holdout(
    data_dir: Path,
    *,
    target_kind: str,
    target_record_id: str,
    target_spec: Mapping[str, Any],
    family: str,
    symbols: list[str],
    start: date,
    end: date,
    isolation_mode: str,
    root: Path,
    exclude_holdout_id: str | None = None,
) -> dict[str, Any]:
    """Fail-closed check ensuring zero exploratory or prior holdout contamination on the target window."""
    if isolation_mode not in ALLOWED_ISOLATION_MODES:
        raise HoldoutSpecError("ISOLATION_MODE", f"isolation_mode must be one of {ALLOWED_ISOLATION_MODES}")

    target_sym_set = set(symbols)
    local_holdout_conflicts: list[dict[str, Any]] = []
    for hr in HOLDOUT_TESTS.records(data_dir) or []:
        rid = str(hr.get("record_id") or "")
        if exclude_holdout_id and rid == exclude_holdout_id:
            continue
        if hr.get("status") in CLOSED_STATUSES:
            continue
        hspec = hr.get("spec") if isinstance(hr.get("spec"), Mapping) else {}
        hsym = set(str(s) for s in (hspec.get("symbols") or []))
        try:
            hs, he = _day(hspec.get("start"), "holdout.start"), _day(hspec.get("end"), "holdout.end")
        except HoldoutSpecError:
            continue
        same_target = str(hspec.get("target_record_id")) == target_record_id
        overlap_syms = target_sym_set & hsym
        if same_target and overlap_syms and _overlaps(start, end, hs, he):
            local_holdout_conflicts.append({
                "id": rid,
                "reason": "duplicate holdout on same target/symbol/window",
                "start": hs.isoformat(),
                "end": he.isoformat(),
                "symbols": sorted(overlap_syms),
            })

    for usage_entry in load_ui_data_usage(data_dir):
        if usage_entry.get("family") != family:
            continue
        usyms = set(str(s) for s in (usage_entry.get("symbols") or []))
        overlap_syms = target_sym_set if usage_entry.get("symbols") == "all" else (target_sym_set & usyms)
        if not overlap_syms:
            continue
        try:
            us, ue = _day(usage_entry.get("start"), "usage.start"), _day(usage_entry.get("end"), "usage.end")
        except HoldoutSpecError:
            continue
        if _overlaps(start, end, us, ue):
            local_holdout_conflicts.append({
                "id": usage_entry.get("id"),
                "reason": "window already consumed by workspace UI holdout",
                "start": us.isoformat(),
                "end": ue.isoformat(),
                "symbols": sorted(overlap_syms),
            })

    if local_holdout_conflicts:
        raise HoldoutSpecError(
            "HOLDOUT_ALREADY_CONSUMED",
            f"holdout window already consumed ({local_holdout_conflicts[0]['id']}: "
            f"{local_holdout_conflicts[0]['start']}..{local_holdout_conflicts[0]['end']}); a holdout is strictly one-shot",
            conflicts={"holdout_conflicts": local_holdout_conflicts},
        )

    exploration_conflicts: list[dict[str, Any]] = []
    if target_kind == "intraday_spec":
        target_strat = str(target_spec.get("strategy_id") or "")
        for rec in INTRADAY_SPECS.records(data_dir) or []:
            if rec.get("status") in CLOSED_STATUSES:
                continue
            rspec = rec.get("spec") if isinstance(rec.get("spec"), Mapping) else {}
            rsym = str(rspec.get("symbol") or "")
            rstrat = str(rspec.get("strategy_id") or "")
            if rsym in target_sym_set and (str(rec.get("record_id")) == target_record_id or rstrat == target_strat):
                try:
                    rs, re = _day(rspec.get("start"), "spec.start"), _day(rspec.get("end"), "spec.end")
                except HoldoutSpecError:
                    continue
                if _overlaps(start, end, rs, re):
                    exploration_conflicts.append({
                        "record_id": rec.get("record_id"),
                        "symbol": rsym,
                        "strategy_id": rstrat,
                        "start": rs.isoformat(),
                        "end": re.isoformat(),
                    })
    else:
        for rec in STRATEGY_SPECS.records(data_dir) or []:
            if rec.get("status") in CLOSED_STATUSES:
                continue
            rspec = rec.get("spec") if isinstance(rec.get("spec"), Mapping) else {}
            if str(rec.get("record_id")) == target_record_id or rspec.get("universe") == target_spec.get("universe"):
                try:
                    rs, re = _day(rspec.get("start"), "spec.start"), _day(rspec.get("end"), "spec.end")
                except HoldoutSpecError:
                    continue
                if _overlaps(start, end, rs, re):
                    exploration_conflicts.append({
                        "record_id": rec.get("record_id"),
                        "universe": rspec.get("universe"),
                        "start": rs.isoformat(),
                        "end": re.isoformat(),
                    })

    if exploration_conflicts:
        c0 = exploration_conflicts[0]
        raise HoldoutSpecError(
            "HOLDOUT_OVERLAPS_EXPLORATION",
            f"holdout window {start.isoformat()}..{end.isoformat()} overlaps exploratory backtest "
            f"{c0['record_id']} ({c0['start']}..{c0['end']}); choose an untouched post-sample window or unseen symbol",
            conflicts={"exploration_conflicts": exploration_conflicts},
        )

    bounded_reg, advisory_reg = _registry_conflict_split(family, symbols, start, end, root=root)
    if bounded_reg:
        b0 = bounded_reg[0]
        raise HoldoutSpecError(
            "DATA_USAGE_CONTAMINATED",
            f"holdout overlaps bounded historical registry entry {b0['id']} ({b0['start']}..{b0['end']}: {b0['used_by']})",
            conflicts={"registry_blocking": bounded_reg, "registry_advisory": advisory_reg},
        )
    if isolation_mode == "strict_clean" and advisory_reg:
        a0 = advisory_reg[0]
        raise HoldoutSpecError(
            "DATA_USAGE_CONTAMINATED",
            f"strict_clean mode refuses global registry overlap {a0['id']} ({a0['used_by']}); "
            "use forward_clean mode or select an unconsumed family/period",
            conflicts={"registry_blocking": bounded_reg, "registry_advisory": advisory_reg},
        )

    return {
        "clean": True,
        "isolation_mode": isolation_mode,
        "family": family,
        "symbols": symbols,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "registry_blocking": bounded_reg,
        "registry_advisory": advisory_reg,
        "exploration_conflicts": [],
        "holdout_conflicts": [],
    }


def check_spec(
    data_dir: Path | str,
    payload: Mapping[str, Any],
    *,
    root: Path | str,
    today: date,
    scores: Mapping[date, Mapping[str, float]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and freeze a UI-initiated one-shot holdout verification spec (reads zero returns)."""
    data_dir, root = Path(data_dir), Path(root)
    target_kind = str(payload.get("target_kind") or "").strip()
    target_record_id = str(payload.get("target_record_id") or "").strip()
    isolation_mode = str(payload.get("isolation_mode") or "forward_clean").strip()

    target_rec = _target_record(data_dir, target_kind, target_record_id)
    target_spec = dict(target_rec.get("spec") or {})
    target_sha = str(target_rec.get("spec_sha256") or "")

    start = _day(payload.get("start"), "start")
    end = _day(payload.get("end"), "end")
    if end <= start:
        raise HoldoutSpecError("WINDOW", "holdout end date must be after start date")
    if end > today:
        raise HoldoutSpecError("WINDOW", f"holdout end {end.isoformat()} cannot exceed today {today.isoformat()}")

    coverage: dict[str, Any] = {}
    if target_kind == "intraday_spec":
        holdout_symbol = str(payload.get("symbol") or target_spec.get("symbol") or "").strip().upper()
        symbols_meta = ibj.available_symbol_coverages(data_dir)
        if holdout_symbol not in symbols_meta:
            raise HoldoutSpecError("SYMBOL", f"symbol {holdout_symbol!r} not available in local kline stores")
        eval_spec = {**target_spec, "symbol": holdout_symbol, "start": start.isoformat(), "end": end.isoformat()}
        try:
            cov = ibj.coverage_check(data_dir, eval_spec)
        except (ibj.SpecError, ValueError, FileNotFoundError) as exc:
            raise HoldoutSpecError("COVERAGE", str(exc)) from exc
        if not cov or int(cov.get("exec_bars_est") or cov.get("bars_1m") or 0) < 12:
            raise HoldoutSpecError("COVERAGE", f"insufficient kline bars for {holdout_symbol} in {start}..{end}")
        coverage = cov
        family = "price"
        symbols = [holdout_symbol]
        min_trades = max(1, int(payload.get("min_trades") or 5))
    else:
        eval_spec = {**target_spec, "start": start.isoformat(), "end": end.isoformat()}
        try:
            cov = wbj.signal_coverage(data_dir, eval_spec)
        except Exception as exc:  # noqa: BLE001
            raise HoldoutSpecError("COVERAGE", f"weekly signal coverage unavailable: {exc}") from exc
        if int(cov.get("weeks") or 0) < 2:
            raise HoldoutSpecError("COVERAGE", f"need at least 2 completed weeks in holdout window, got {cov.get('weeks')}")
        sig = target_spec.get("signal") or {}
        if sig.get("source") == "model_experiment":
            if scores is not None:
                last_score_day = max(scores.keys()) if scores else None
                if last_score_day is None or end > last_score_day:
                    raise HoldoutSpecError("SCORES_RANGE", "model_experiment scores do not cover holdout end date")
            family = "price"
        elif sig.get("source") == "panel_factor":
            family = "funding" if "fund" in str(sig.get("factor", "")).lower() else "price"
        else:
            family = "price"
        symbols = list(target_spec.get("symbols") or wrd.available_symbols(data_dir, str(target_spec.get("universe"))))
        coverage = cov
        holdout_symbol = None
        min_trades = max(2, int(payload.get("min_weeks") or 4))

    clean = check_clean_holdout(
        data_dir,
        target_kind=target_kind,
        target_record_id=target_record_id,
        target_spec=target_spec,
        family=family,
        symbols=symbols,
        start=start,
        end=end,
        isolation_mode=isolation_mode,
        root=root,
    )

    frozen_spec = {
        "engine": ENGINE,
        "target_kind": target_kind,
        "target_record_id": target_record_id,
        "target_spec_sha256": target_sha,
        "target_name": target_rec.get("name"),
        "target_strategy_id": target_spec.get("strategy_id") if target_kind == "intraday_spec" else (target_spec.get("rule") or {}).get("kind"),
        "symbol": holdout_symbol,
        "symbols": symbols,
        "family": family,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "isolation_mode": isolation_mode,
        "min_sample": min_trades,
        "target_spec": eval_spec,
    }
    report = {
        "cleanliness": clean,
        "coverage": coverage,
        "target": {
            "record_id": target_record_id,
            "kind": target_kind,
            "spec_sha256": target_sha,
            "hypothesis_id": target_rec.get("hypothesis_id"),
        },
        "note": "Holdout check validated non-contamination without inspecting returns; one-shot lock applies on approval.",
    }
    return frozen_spec, report


def run_spec(
    data_dir: Path | str,
    record_id: str,
    name: str,
    spec: Mapping[str, Any],
    spec_sha256: str,
    *,
    root: Path | str | None = None,
    now: datetime | None = None,
    scores: Mapping[date, Mapping[str, float]] | None = None,
) -> tuple[dict[str, Any], list[ExplorationRecord]]:
    """Run one locked confirmatory holdout test and register confirmatory + data-usage logs."""
    data_dir = Path(data_dir)
    root = Path(root) if root is not None else Path(__file__).resolve().parents[4]
    now = now or datetime.now(timezone.utc)
    if spec.get("engine") != ENGINE:
        raise HoldoutSpecError("ENGINE", f"engine {spec.get('engine')!r} != {ENGINE}")

    start = date.fromisoformat(str(spec["start"]))
    end = date.fromisoformat(str(spec["end"]))
    target_kind = str(spec["target_kind"])
    target_record_id = str(spec["target_record_id"])
    target_spec = dict(spec["target_spec"])
    family = str(spec.get("family") or "price")
    symbols = [str(s) for s in (spec.get("symbols") or [])]

    # Re-verify cleanliness fail-closed immediately before execution
    clean = check_clean_holdout(
        data_dir,
        target_kind=target_kind,
        target_record_id=target_record_id,
        target_spec=target_spec,
        family=family,
        symbols=symbols,
        start=start,
        end=end,
        isolation_mode=str(spec.get("isolation_mode") or "forward_clean"),
        root=root,
        exclude_holdout_id=record_id,
    )

    min_sample = int(spec.get("min_sample") or (5 if target_kind == "intraday_spec" else 4))
    if target_kind == "intraday_spec":
        raw_res, _, trade_rows = ibj.run_spec(data_dir, record_id, name, target_spec, spec_sha256, now=now)
        summary = dict(raw_res.get("summary") or {})
        trades = int(summary.get("trades") or 0)
        net_pnl = float(summary.get("total_net_pnl") or 0.0)
        pf = summary.get("profit_factor")
        win_rate = summary.get("win_rate")
        mean_r = summary.get("mean_r")
        sharpe = summary.get("daily_sharpe")
        if trades < min_sample:
            verdict = "INSUFFICIENT_SAMPLE"
        elif net_pnl > 0.0 and (pf is None or float(pf) > 1.0):
            verdict = "PASS"
        else:
            verdict = "FAIL"
        out_summary = {
            **summary,
            "verdict": verdict,
            "min_sample": min_sample,
            "sample_count": trades,
            "win_rate": win_rate,
            "mean_r": mean_r,
            "daily_sharpe": sharpe,
        }
        extra = {
            "symbol": raw_res.get("symbol"),
            "strategy_id": raw_res.get("strategy_id"),
            "timeframe_minutes": raw_res.get("timeframe_minutes"),
            "bars": raw_res.get("bars"),
            "daily_pnl": raw_res.get("daily_pnl"),
            "equity_curve": raw_res.get("equity_curve"),
            "trades_preview": trade_rows[:50],
            "trades_count": len(trade_rows),
        }
    else:
        raw_res, _ = wbj.run_spec(data_dir, record_id, name, target_spec, spec_sha256, scores=scores, now=now)
        summary = dict(raw_res.get("summary") or {})
        weeks = int(summary.get("weeks") or 0)
        mean_1x = float(summary.get("mean_weekly") or 0.0)
        mean_2x = float(summary.get("mean_weekly_2x_cost") or 0.0)
        p_2x = summary.get("p_positive_2x_cost")
        if weeks < min_sample:
            verdict = "INSUFFICIENT_SAMPLE"
        elif mean_1x > 0.0 and mean_2x > 0.0 and (p_2x is None or float(p_2x) <= 0.10):
            verdict = "PASS"
        else:
            verdict = "FAIL"
        out_summary = {
            **summary,
            "verdict": verdict,
            "min_sample": min_sample,
            "sample_count": weeks,
        }
        extra = {
            "per_year": raw_res.get("per_year"),
            "weeks": raw_res.get("weeks"),
            "symbols_held": raw_res.get("symbols_held"),
        }

    evidence_rel = f"data/research/runs/{record_id}/result.json"
    result = {
        "record_id": record_id,
        "kind": "holdout_test",
        "name": name,
        "spec": dict(spec),
        "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(),
        "stat_kind": "CONFIRMATORY_HOLDOUT",
        "verdict": verdict,
        "cleanliness": clean,
        "summary": out_summary,
        "registered_confirmatory": True,
        "registered_data_usage": True,
        "evidence_ref": evidence_rel,
        **extra,
    }

    _append_jsonl(
        data_dir / DATA_USAGE_UI_RELPATH,
        {
            "id": f"HOLDOUT-{record_id}",
            "family": family,
            "symbols": symbols,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "used_by": f"UI one-shot holdout {record_id} ({name}) validating {target_record_id}: {verdict}",
            "evidence_ref": evidence_rel,
            "recorded_at": now.isoformat(),
        },
    )
    _append_jsonl(
        data_dir / CONFIRMATORY_UI_RELPATH,
        {
            "unit_id": record_id,
            "target_record_id": target_record_id,
            "target_spec_sha256": spec.get("target_spec_sha256"),
            "evaluated": now.date().isoformat(),
            "cells": 1,
            "verdict": verdict,
            "evidence_ref": evidence_rel,
            "count_basis": f"UI one-shot holdout ({target_kind} {target_record_id}, {start.isoformat()}..{end.isoformat()})",
            "holdout": {
                "stage": "STAGE_1_UI_HOLDOUT",
                "verdict": verdict,
                "n_periods": out_summary.get("sample_count"),
                "sharpe_annualized": out_summary.get("sharpe_annualized") or out_summary.get("daily_sharpe"),
                "p_value": out_summary.get("p_positive_2x_cost"),
                "net_mean_bps": None,
            },
        },
    )

    # Confirmatory holdouts write confirmatory & data-usage registries, not exploratory trial inflation.
    return result, []
