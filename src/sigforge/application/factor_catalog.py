"""Read model of the factor library and of the exploration ledger (read-only; research only).

Joins what the research jobs already wrote, by the ids those files declare:

- the factor library (``config/research/discovery/factor_library.json``): one entry = a factor, a direction, a
  holding period, a rationale and a source;
- the definitions of the panel factors (``layer2_factor.research_factor_catalog``);
- every screen of an entry (``data/research/factor_screen_*.json`` results that name ``library_entry``; a result
  without it is never attached to an entry by guessing);
- the candidate state of an entry (``data/research/discovery/candidates.json``) and its forward unit;
- the diagnostics written when the batch ran (``layer7_evolution.research.factor_diagnostics``).

Nothing is computed from market data here: a missing file gives ``None`` or an empty list plus the reason.
The figures are exploratory (``stat_kind``), never evidence, and nothing here qualifies or authorizes anything.
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.discovery_candidates import CANDIDATES_RELPATH, WEEKLY_STATUS_RELPATH
from sigforge.layer2_factor.expression import ExpressionError, parse, set_relpath
from sigforge.layer2_factor.research_factor_catalog import (
    FORWARD_RETURN,
    RESEARCH_FACTOR_DEFINITIONS,
    definition_row,
)
from sigforge.layer7_evolution.research import factor_diagnostics as fd
from sigforge.layer7_evolution.research import low_vol_unit
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research.deflated_sharpe import DeflatedSharpeError, expected_maximum_sharpe

REPO_ROOT = Path(__file__).resolve().parents[3]
LEDGER_RELPATH = Path("research") / "discovery" / "exploration_ledger.jsonl"
PANELS_STATUS_RELPATH = Path("research") / "universe100" / "panels_status.json"
STAT_KIND = "EXPLORATORY"
STATUS_IN_LIBRARY = "IN_LIBRARY"
STATUS_SCREENED = "SCREENED"
REASON_PRICE_FULLY_USED = "PRICE_FULLY_USED"
REASON_EARLIER_HISTORY_RESERVED = "EARLIER_HISTORY_RESERVED"
WEEKS_PER_YEAR = 52
EXPRESSION_MIN_DATA = ("a window needs every day unless the expression gives min_obs; a division by zero, the log "
                       "of a non-positive number and a missing input are missing, never zero")
# Forward units whose module declares the panel factor it tests (unit id, factor id).
DECLARED_FACTOR_UNITS = ((low_vol_unit.UNIT_ID, low_vol_unit.FACTOR_ID),)

_CARD_FIELDS = (
    "status", "reason", "n_periods", "first_ts", "last_ts", "rank_ic_mean", "rank_ic_t", "direction_rank_ic_mean",
    "incremental_rank_ic_mean", "incremental_rank_ic_t", "gross_bps", "mean_turnover", "net_turnover_scaled_bps",
    "scaled_net_boot_lo_bps", "scaled_net_boot_hi_bps", "deflated_sharpe_probability", "leg_liquidity_usdt",
    "cost_bps_round_trip", "quantile", "weighting", "baselines", "number_of_trials", "quarter", "period")
_PANEL_FIELDS = ("finished_utc", "library_sha256", "price_start", "derivative_start", "panels")


def _read(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _library(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        return wd.load_factor_library(root=root), None
    except Exception as exc:  # noqa: BLE001 - reported; the page shows the reason instead of a list
        return None, f"{type(exc).__name__}: {exc}"


def paper_titles(root: Path) -> dict[str, str]:
    titles: dict[str, str] = {}
    try:
        lines = (root / wd.LITERATURE_PATH).read_text(encoding="utf-8").splitlines()
    except OSError:
        return titles
    for line in lines:
        if not line.strip():
            continue
        try:
            paper = json.loads(line)
        except ValueError:
            continue
        if paper.get("paper_id") and paper.get("title"):
            year = paper.get("year")
            titles[str(paper["paper_id"])] = f"{paper['title']} ({year})" if year else str(paper["title"])
    return titles


def _reports(data_dir: Path) -> list[dict[str, Any]]:
    """The screen reports, newest first."""
    out = []
    for path in (data_dir / "research").glob("factor_screen_*.json"):
        body = _read(path)
        if isinstance(body, dict):
            out.append(body)
    return sorted(out, key=lambda b: str(b.get("generated_at") or ""), reverse=True)


def library_screens(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Library entry -> its screens, newest first (only results that name the entry)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for report in _reports(Path(data_dir)):
        for r in report.get("results") or []:
            entry = r.get("library_entry")
            if not entry:
                continue
            out.setdefault(str(entry), []).append({
                "batch_id": report.get("batch_id"), "generated_at": report.get("generated_at"),
                "spec_sha256": report.get("spec_sha256"), **{k: r.get(k) for k in _CARD_FIELDS}})
    return out


def _candidates(data_dir: Path) -> dict[str, dict[str, Any]]:
    state = _read(data_dir / CANDIDATES_RELPATH)
    found = state.get("candidates") if isinstance(state, dict) else None
    return {str(k): v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def expression_definition(entry: Mapping[str, Any]) -> dict[str, Any] | None:
    """The definition of an entry given by an expression, in the shape of ``definition_row`` (``None`` otherwise)."""
    if entry.get("expression") is None:
        return None
    try:
        fields = list(parse(entry["expression"], set_version=entry["expression_set"]).fields)
    except ExpressionError:
        fields = []
    return {"factor_id": entry["factor"], "family": entry["family"], "formula": entry["expression"], "inputs": fields,
            "lookback_days": entry.get("lookback_days"), "min_data": EXPRESSION_MIN_DATA,
            "module": set_relpath(entry["expression_set"])}


def _expression(entry: Mapping[str, Any]) -> dict[str, Any] | None:
    if entry.get("expression") is None:
        return None
    return {"text": entry["expression"], "expression_set": entry.get("expression_set"),
            "sha256": entry.get("expression_sha256"), "families": list(entry.get("families") or []),
            "family_start": {f: wd.FAMILY_START[f].isoformat() for f in entry.get("families") or []
                             if f in wd.FAMILY_START},
            "proposal": entry.get("proposal")}


def _entry_row(entry: Mapping[str, Any], screens: list[dict[str, Any]], candidate: Mapping[str, Any] | None,
               titles: Mapping[str, str], *, retired: Mapping[str, Mapping[str, Any]] | None = None,
               panel_factors: Mapping[str, Any] | None = None) -> dict[str, Any]:
    latest = screens[0] if screens else None
    reference = dict(entry.get("reference") or {})
    status = (candidate or {}).get("status") or (STATUS_SCREENED if screens else STATUS_IN_LIBRARY)
    in_panel = entry["factor"] in (panel_factors.get(entry["panel"]) or ()) if panel_factors is not None else None
    return {
        "id": entry["id"], "factor": entry["factor"], "family": entry["family"], "panel": entry["panel"],
        "direction": entry["direction"], "rationale": entry.get("rationale"), "reference": reference,
        "reference_title": titles.get(str(reference.get("literature"))) if reference.get("literature") else None,
        "definition": expression_definition(entry) or definition_row(entry["factor"]),
        "expression": _expression(entry),
        "retired": dict((retired or {})[entry["id"]]) if entry["id"] in (retired or {}) else None,
        "in_panel": in_panel,
        "latest_screen": latest, "screens": len(screens), "status": status,
        "passed": wd.passes(latest) if latest else None,
        "unit_id": (candidate or {}).get("unit_id"),
    }


def _retired(library: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {r["id"]: {k: r.get(k) for k in ("at", "by", "reason")} for r in (library or {}).get("retired") or []}


def _panel_factors(panels: Any) -> dict[str, set[str]] | None:
    """panel name -> the factor ids the last panel build wrote; ``None`` when no build is on record."""
    built = panels.get("panels") if isinstance(panels, dict) else None
    if not isinstance(built, dict):
        return None
    return {name: set((body or {}).get("factors") or {}) for name, body in built.items() if isinstance(body, dict)}


def _latest_correlation(data_dir: Path) -> dict[str, Any] | None:
    for report in _reports(data_dir):
        batch_id = report.get("batch_id")
        if not batch_id:
            continue
        try:
            found = fd.read_correlation(data_dir, str(batch_id))
        except ValueError:
            continue
        if found and found.get("ids"):
            return {"ids": found["ids"], "matrix": found.get("matrix"), "batch_id": batch_id}
    return None


def trials_total(data_dir: Path) -> int:
    return sum(int(row.get("tests_conducted") or 0) for row in _ledger_rows(Path(data_dir)))


def factor_catalog(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]:
    """The library entries with their definition, latest screen and state; see the module docstring."""
    data_dir, root = Path(data_dir), Path(root)
    library, problem = _library(root)
    screens = library_screens(data_dir)
    candidates = _candidates(data_dir)
    titles = paper_titles(root)
    panels = _read(data_dir / PANELS_STATUS_RELPATH)
    retired = _retired(library)
    entries = [_entry_row(e, screens.get(e["id"], []), candidates.get(e["id"]), titles, retired=retired,
                          panel_factors=_panel_factors(panels))
               for e in (library or {}).get("entries") or []]
    listed = {e["factor"] for e in entries}
    return {
        "library": {"library_id": (library or {}).get("library_id"), "declared_at": (library or {}).get("declared_at"),
                    "library_sha256": (library or {}).get("library_sha256"), "path": wd.LIBRARY_PATH.as_posix(),
                    "detail": problem},
        "entries": entries,
        "unlisted_factors": [definition_row(f) for f in RESEARCH_FACTOR_DEFINITIONS if f not in listed] if library else [],
        "correlation": _latest_correlation(data_dir),
        "panels": {k: panels.get(k) for k in _PANEL_FIELDS} if isinstance(panels, dict) else None,
        "trials_total": trials_total(data_dir),
        "retired": len(retired),
        "selection_rule": wd.SELECTION_RULE,
        "stat_kind": STAT_KIND,
        "source": "factor library / research factor definitions / factor_screen reports / discovery candidates / "
                  "factor diagnostics (read-only)",
    }


def factor_detail(data_dir: Path, entry_id: str, *, root: Path = REPO_ROOT,
                  uses: Mapping[str, Mapping[str, list[str]]] | None = None) -> dict[str, Any] | None:
    """One entry with all its screens, the diagnostics of the latest one and where it leads; ``None`` if unknown.

    ``uses`` maps a panel factor to the model experiments and strategies that declare it
    (``strategy_research.factor_uses``); without it the two lists are empty.
    """
    data_dir, root = Path(data_dir), Path(root)
    library, _ = _library(root)
    entry = next((e for e in (library or {}).get("entries") or [] if e["id"] == entry_id), None)
    if entry is None:
        return None
    screens = library_screens(data_dir).get(entry_id, [])
    candidate = _candidates(data_dir).get(entry_id)
    row = _entry_row(entry, screens, candidate, paper_titles(root), retired=_retired(library),
                     panel_factors=_panel_factors(_read(data_dir / PANELS_STATUS_RELPATH)))
    diagnostics: dict[str, Any] | None = None
    if screens and screens[0].get("batch_id"):
        try:
            diagnostics = fd.read_entry(data_dir, str(screens[0]["batch_id"]), entry_id)
        except ValueError:
            diagnostics = None
    if diagnostics is None:
        reason = "no diagnostics were written for the latest screen" if screens else "the entry has not been screened"
        diagnostics = {"status": fd.STATUS_NOT_AVAILABLE, "reason": reason}
    family = entry["family"]
    units = []
    if row["unit_id"]:
        units.append({"unit_id": row["unit_id"], "via": "discovered_unit"})
    units += [{"unit_id": unit, "via": "declared_factor"} for unit, factor in DECLARED_FACTOR_UNITS
              if factor == entry["factor"]]
    use = (uses or {}).get(entry["factor"]) or {}
    return {
        **row, "screens": screens, "diagnostics": diagnostics,
        "data_window": {"start": wd.window_start(family).isoformat(),
                        "reason": REASON_PRICE_FULLY_USED if family == "price" else REASON_EARLIER_HISTORY_RESERVED},
        "forward_return": FORWARD_RETURN.get(entry["panel"]),
        "links": {"units": units, "models": list(use.get("models") or []),
                  "strategies": list(use.get("strategies") or [])},
        "stat_kind": STAT_KIND,
    }


def _ledger_rows(data_dir: Path) -> list[dict[str, Any]]:
    try:
        lines = (data_dir / LEDGER_RELPATH).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _kind(unit_id: str) -> str:
    if unit_id.startswith("DISCOVERY"):
        return "discovery"
    return "unit" if unit_id.startswith("H-") else "strategy"


def _next_quarter(quarter: str) -> str:
    year, q = int(quarter[:4]), int(quarter[-1])
    return f"{year + 1}Q1" if q == 4 else f"{year}Q{q + 1}"


def _sample_periods(data_dir: Path) -> int | None:
    """The longest sample of the latest weekly discovery batch (the noise benchmark's sample length)."""
    for report in _reports(data_dir):
        if str(report.get("batch_id") or "").startswith(wd.BATCH_PREFIX):
            periods = [int(r["n_periods"]) for r in report.get("results") or [] if r.get("n_periods")]
            return max(periods) if periods else None
    return None


def noise_benchmark_sharpe(trials: int, sample_periods: int | None) -> float | None:
    """Expected maximum annualized Sharpe of ``trials`` independent strategies with no edge.

    Assumes normal weekly returns over ``sample_periods`` weeks, so a Sharpe estimate has variance
    ``1 / (sample_periods - 1)``; the best of N such estimates is ``expected_maximum_sharpe``.
    """
    if not sample_periods or sample_periods < 3 or trials < 1:
        return None
    try:
        per_period = expected_maximum_sharpe(number_of_trials=trials, sharpe_variance=1.0 / (sample_periods - 1))
    except DeflatedSharpeError:
        return None
    return per_period * math.sqrt(WEEKS_PER_YEAR)


def exploration_ledger_view(data_dir: Path, *, now: datetime | None = None) -> dict[str, Any]:
    """The ledger by batch in the order it was written, with the cumulative trial count and the noise benchmark."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    sample = _sample_periods(data_dir)
    batches: dict[str, dict[str, Any]] = {}
    for row in _ledger_rows(data_dir):
        unit = str(row.get("unit_id") or "")
        b = batches.setdefault(unit, {"unit_id": unit, "first_day": row.get("utc_day"), "trials": 0, "kind": _kind(unit),
                                      "_sha": set()})
        b["trials"] += int(row.get("tests_conducted") or 0)
        if row.get("utc_day") and (b["first_day"] is None or str(row["utc_day"]) < str(b["first_day"])):
            b["first_day"] = row["utc_day"]
        b["_sha"].add((row.get("parameters") or {}).get("spec_sha256"))
    out, cumulative = [], 0
    for b in batches.values():
        cumulative += b["trials"]
        sha = b.pop("_sha")
        out.append({**b, "cumulative": cumulative, "spec_sha256": next(iter(sha)) if len(sha) == 1 else None,
                    "noise_benchmark_sharpe": noise_benchmark_sharpe(cumulative, sample)})
    quarter = wd.quarter_of(now.astimezone(timezone.utc).date())
    return {
        "total": cumulative, "batches": out,
        "noise_benchmark": {"sample_periods": sample, "periods_per_year": WEEKS_PER_YEAR,
                            "assumption": "independent trials, normal returns, true Sharpe 0"},
        "weekly": _read(data_dir / WEEKLY_STATUS_RELPATH),
        "selection_rule": wd.SELECTION_RULE, "quarter": quarter, "next_full_screen": _next_quarter(quarter),
        "stat_kind": STAT_KIND,
        "source": "exploration ledger / weekly discovery status (read-only)",
    }
