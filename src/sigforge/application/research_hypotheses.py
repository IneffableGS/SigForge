"""Hypothesis records: where an idea is written down before anything is measured (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-071).

A record is a note, not a test. What gets tested keeps its own identity (a factor library entry, a strategy spec,
a model experiment, a forward unit); the record ties the idea to those objects through the ``hypothesis_id`` they
carry. Recording reads no data and spends no trial, so it needs no approval: anyone holding the API key may record
one, an AI session included, and the author and source are kept as given.

- **No edits.** A record is never changed after it is written, so a statement, a direction or a falsification
  condition cannot be reworded once results exist. To change an idea, drop the record (with a reason) and write
  a new one that names it in ``supersedes``.
- **Validation plan.** ``plan`` is an ordered choice among the paths the system already has (``PLAN_PATHS``).
  Each path's decision rule is fixed in code; a record cannot state a rule of its own.
- **Fit first (CHG-2026-11-075).** A record says how often the idea trades, what it decides on and whether it
  needs data the research stores do not hold; ``fit`` turns that into the paths that can take it. An idea no
  path can take is still recorded, with an empty plan and the capabilities it waits for: it is never given a
  plan that cannot run, and the number of ideas waiting for a capability is the case for building it.
- **Sources.** Papers of the literature registry go in ``literature``; anything else (a video, a book, an
  observation) in ``other_sources``, marked as not a paper. Neither is required.
- **Dropped and refuted ideas stay**: they are the feedback of the main line.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.factor_catalog import paper_titles
from sigforge.application.research_records import LINKED_STORES, MAX_NAME_CHARS, RecordError, RecordStore, text
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research.data_usage import DATA_USAGE_PATH

REPO_ROOT = Path(__file__).resolve().parents[3]
STORE = RecordStore(Path("research") / "hypotheses.json", "hypotheses", "hypothesis_id", "HY")
KINDS = ("factor", "strategy")
# A factor ranks contracts, so its direction is which end is bought; a strategy takes positions, so its direction
# is which sides it trades.
DIRECTIONS_BY_KIND = {"factor": ("long", "short", "unspecified"),
                      "strategy": ("both", "long_only", "short_only", "unspecified")}
DIRECTIONS = tuple(dict.fromkeys(d for options in DIRECTIONS_BY_KIND.values() for d in options))
SOURCES = ("human", "ai")
# What an idea needs before any path can test it (CHG-2026-11-075): how often it trades, what it decides on, and
# data beyond the three families the research stores hold.
FREQUENCIES = ("weekly", "daily", "intraday")
SHAPES = ("cross_section", "single_asset_timing", "event")
EXTRA_DATA = ("intraday_bars", "order_book", "classification_or_fundamentals", "other")
# Capabilities an idea may need and the system does not have: id -> what exists instead.
MISSING_CAPABILITIES = {
    "daily_rebalance_backtest": "the backtest engine rebalances weekly books on Mondays; nothing rebalances daily",
    "intraday_backtest": "cross-sectional intraday panel backtesting is not built; single-asset timing & event "
                         "strategies run via the exploratory intraday_spec engine",
    "event_strategy_backtest": "the weekly backtest engine covers weekly cross-sectional books; intraday single-asset "
                               "event strategies run via intraday_spec, while weekly listing-event rules keep "
                               "their own one-shot scripts",
    "data_intraday_bars": "minute bars exist for single-asset stores and external OHLCV inputs, not across the full "
                          "weekly cross-sectional u100 research panel",
    "data_order_book": "no order book history is kept; the per-second collectors were stopped on 2026-11-10",
    "data_classification_or_fundamentals": "perpetual contracts have no industry classification, and market "
                                           "capitalization is not in the research stores",
    "data_other": "data outside the research stores: a new source needs a preregistered hypothesis that requires it",
}
MAX_OTHER_SOURCES = 5
MAX_SOURCE_NOTE = 300
MAX_SOURCE_URL = 300
FAMILIES = tuple(wd.FAMILY_START)
# The validation paths that exist, in the order an idea usually takes them. Each path's rule is fixed in code.
PLAN_PATHS = (
    ("factor_screen", "weekly discovery: block-bootstrap lower bound of the net mean > 0 bps and deflated Sharpe "
                      "probability >= 0.95; one exploration trial per entry and data quarter"),
    ("forward_unit", "a preregistered, locked forward unit evaluated once by its sequential test; one confirmatory "
                     "test"),
    ("exploration_backtest", "a strategy spec run once by the weekly backtest engine; a report without a pass rule; "
                             "one exploration trial"),
    ("incubation", "the tier-0 entry rule and the owner-signed scope file; continuous validation with staged capital"),
)
STATUS_OPEN = "OPEN"
STATUS_DROPPED = "DROPPED"
STAGE_QUANTIFIED = "QUANTIFIED"
STAGE_NO_PATH = "NO_PATH"  # open, and no validation path can take it until a missing capability exists
MAX_LITERATURE = 8


def _root(root: Path | str | None) -> Path:
    return Path(root) if root is not None else REPO_ROOT


def _choices(value: Any, allowed: tuple[str, ...], code: str, what: str) -> list[str]:
    items = [text(v, 40) for v in value] if isinstance(value, list) else []
    if not items or len(set(items)) != len(items) or not set(items) <= set(allowed):
        raise RecordError(422, code, f"{what}: choose at least one of {', '.join(allowed)}, each once")
    return items


def fit(frequency: str, shape: str, extra_data: list[str] | tuple[str, ...] = ()) -> dict[str, list[str]]:
    """Which validation paths can take an idea of this frequency and shape, and which capabilities it lacks.

    One missing capability closes every path: an idea is never given a plan that cannot run. A weekly ranking of
    contracts can take all four paths; a weekly rule that times each contract on its own starts at exploration
    backtest and incubation; an intraday single-asset or event rule can run an exploratory intraday backtest."""
    missing = []
    if frequency == "daily":
        missing.append("daily_rebalance_backtest")
    elif frequency == "intraday" and shape == "cross_section":
        missing.append("intraday_backtest")
    if shape == "event" and frequency != "intraday":
        missing.append("event_strategy_backtest")
    for name in EXTRA_DATA:
        if name not in extra_data:
            continue
        if name == "intraday_bars" and frequency == "intraday" and shape != "cross_section":
            continue
        missing.append(f"data_{name}")
    if missing:
        return {"paths": [], "missing": missing}
    every = [p for p, _ in PLAN_PATHS]
    if frequency == "intraday":
        return {"paths": ["exploration_backtest"], "missing": []}
    return {"paths": every if shape == "cross_section" else ["exploration_backtest", "incubation"], "missing": []}


def _other_sources(value: Any) -> list[dict[str, str | None]]:
    """Sources that are not papers of the literature registry: a note each, with an optional link."""
    if value in (None, []):
        return []
    problem = RecordError(422, "OTHER_SOURCES", f"another source is a note of at most {MAX_SOURCE_NOTE} characters with "
                                                f"an optional http(s) link; at most {MAX_OTHER_SOURCES}")
    if not isinstance(value, list) or len(value) > MAX_OTHER_SOURCES:
        raise problem
    out = []
    for item in value:
        note = text(item.get("note"), MAX_SOURCE_NOTE + 1) if isinstance(item, Mapping) else ""
        url = text(item.get("url"), MAX_SOURCE_URL + 1) if isinstance(item, Mapping) else ""
        if not note or len(note) > MAX_SOURCE_NOTE or len(url) > MAX_SOURCE_URL or (
                url and not url.startswith(("http://", "https://"))):
            raise problem
        out.append({"note": note, "url": url or None})
    return out


def record_hypothesis(data_dir: Path | str, payload: Mapping[str, Any], *, now: datetime | None = None,
                      root: Path | str | None = None) -> dict[str, Any]:
    """Write one hypothesis record; ``RecordError`` 422 names what is missing."""
    data_dir, root = Path(data_dir), _root(root)
    now = now or datetime.now(timezone.utc)
    statement, mechanism, falsification = (text(payload.get(k)) for k in ("statement", "mechanism", "falsification"))
    if not statement or not mechanism or not falsification:
        raise RecordError(422, "INCOMPLETE", "the statement, the mechanism and the falsification condition are required")
    kind, direction, source = (text(payload.get(k), 20) for k in ("kind", "direction", "source"))
    if kind not in KINDS:
        raise RecordError(422, "KIND", f"kind must be one of {', '.join(KINDS)}")
    if direction not in DIRECTIONS_BY_KIND[kind]:
        raise RecordError(422, "DIRECTION", f"the direction of a {kind} hypothesis must be one of "
                                            f"{', '.join(DIRECTIONS_BY_KIND[kind])}")
    if source not in SOURCES:
        raise RecordError(422, "SOURCE", f"source must be one of {', '.join(SOURCES)}")
    created_by = text(payload.get("created_by"), MAX_NAME_CHARS)
    if not created_by:
        raise RecordError(422, "CREATED_BY", "the author's name is required")
    frequency, shape = text(payload.get("frequency"), 20), text(payload.get("shape"), 30)
    if frequency not in FREQUENCIES or shape not in SHAPES:
        raise RecordError(422, "FIT", f"say how often the idea trades ({', '.join(FREQUENCIES)}) and what it decides on "
                                      f"({', '.join(SHAPES)})")
    extra = payload.get("extra_data") or []
    if not isinstance(extra, list) or len(set(extra)) != len(extra) or not set(extra) <= set(EXTRA_DATA):
        raise RecordError(422, "FIT", f"extra data: any of {', '.join(EXTRA_DATA)}, each once")
    extra = [name for name in EXTRA_DATA if name in extra]
    families = _choices(payload.get("data_families"), FAMILIES, "DATA_FAMILIES", "data families")
    fitted = fit(frequency, shape, extra)
    chosen = payload.get("plan") or []
    if not fitted["paths"]:
        if chosen:
            raise RecordError(422, "PLAN", "no validation path can take this idea yet, so its plan stays empty: missing "
                                           + ", ".join(fitted["missing"]))
        plan: list[str] = []
    else:
        plan = _choices(chosen, tuple(fitted["paths"]), "PLAN", "validation plan")
    literature = [text(v, 120) for v in payload.get("literature") or []] if isinstance(
        payload.get("literature") or [], list) else None
    known = paper_titles(root)
    if literature is None or len(literature) > MAX_LITERATURE or len(set(literature)) != len(literature) or any(
            p not in known for p in literature):
        raise RecordError(422, "LITERATURE", "a paper named as a source must be a literature registry id, each once; "
                                             "anything else goes under other sources")
    other_sources = _other_sources(payload.get("other_sources"))
    supersedes = text(payload.get("supersedes"), 40) or None
    with STORE.lock:
        store = STORE.read(data_dir)
        if supersedes is not None:
            STORE.find(store, supersedes)
        record = {"hypothesis_id": STORE.next_id(store, now), "status": STATUS_OPEN, "kind": kind,
                  "statement": statement, "mechanism": mechanism, "direction": direction, "literature": literature,
                  "other_sources": other_sources, "data_families": families, "frequency": frequency, "shape": shape,
                  "extra_data": extra, "fit": fitted, "falsification": falsification, "plan": plan,
                  "supersedes": supersedes, "created_by": created_by, "source": source,
                  "created_at": now.isoformat(), "dropped_by": None, "dropped_at": None, "drop_reason": None}
        store["hypotheses"].append(record)
        STORE.write(data_dir, store, now)
    return record


def drop_hypothesis(data_dir: Path | str, hypothesis_id: str, *, by: str, reason: str,
                    now: datetime | None = None) -> dict[str, Any]:
    """Mark a record as given up, with who and why; the record and everything linked to it stay."""
    now = now or datetime.now(timezone.utc)
    who, why = text(by, MAX_NAME_CHARS), text(reason)
    if not who or not why:
        raise RecordError(422, "DROP", "who drops the hypothesis and why are required")
    with STORE.lock:
        store = STORE.read(data_dir)
        record = STORE.find(store, hypothesis_id)
        if record.get("status") != STATUS_OPEN:
            raise RecordError(409, "NOT_OPEN", f"{hypothesis_id} is {record.get('status')}, not {STATUS_OPEN}")
        record.update(status=STATUS_DROPPED, dropped_by=who, dropped_at=now.isoformat(), drop_reason=why)
        STORE.write(data_dir, store, now)
    return {"ok": True, "hypothesis_id": hypothesis_id, "status": STATUS_DROPPED}


def delete_hypothesis(data_dir: Path | str, hypothesis_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Permanently delete a hypothesis record if nothing downstream is linked to it."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    with STORE.lock:
        store = STORE.read(data_dir)
        STORE.find(store, hypothesis_id)
        attached = links(data_dir).get(hypothesis_id, [])
        if attached:
            raise RecordError(
                409,
                "HYPOTHESIS_LINKED",
                f"{hypothesis_id} is linked to {len(attached)} downstream record(s) and cannot be deleted; drop it instead",
            )
        store["hypotheses"] = [r for r in store["hypotheses"] if r.get("hypothesis_id") != hypothesis_id]
        STORE.write(data_dir, store, now)
    return {"ok": True, "deleted": hypothesis_id}


def require_open(data_dir: Path | str, hypothesis_id: Any) -> str | None:
    """``hypothesis_id`` when it names an open record, ``None`` when none was given; ``RecordError`` otherwise.

    What a proposal, a spec or an experiment calls before it stores the id it was given."""
    wanted = text(hypothesis_id, 40)
    if not wanted:
        return None
    record = STORE.find(STORE.read(data_dir), wanted)
    if record.get("status") != STATUS_OPEN:
        raise RecordError(409, "HYPOTHESIS_NOT_OPEN", f"{wanted} is {record.get('status')}, not {STATUS_OPEN}")
    return wanted


def _proposal_links(data_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    from sigforge.application import factor_proposals as fp  # imported here: it validates ids through this module

    try:
        proposals = fp._read_store(data_dir)["proposals"]
    except fp.ProposalError:
        return []
    return [(str(p["hypothesis_id"]), {"type": "factor_proposal", "id": p.get("proposal_id"),
                                       "status": p.get("status"), "entry_id": (p.get("entry") or {}).get("id")})
            for p in proposals if p.get("hypothesis_id")]


def _record_links(data_dir: Path, store: RecordStore, kind: str) -> list[tuple[str, dict[str, Any]]]:
    return [(str(r["hypothesis_id"]), {"type": kind, "id": r.get(store.id_field), "status": r.get("status")})
            for r in store.records(data_dir) or [] if r.get("hypothesis_id")]


def links(data_dir: Path | str) -> dict[str, list[dict[str, Any]]]:
    """What each hypothesis was turned into, read from the stores that carry a ``hypothesis_id``."""
    data_dir = Path(data_dir)
    found: dict[str, list[dict[str, Any]]] = {}
    pairs = _proposal_links(data_dir)
    for kind, store in LINKED_STORES:
        pairs += _record_links(data_dir, store, kind)
    for hypothesis_id, link in pairs:
        found.setdefault(hypothesis_id, []).append(link)
    return found


def _usage_rows(root: Path) -> dict[str, int] | None:
    try:
        entries = json.loads((root / DATA_USAGE_PATH).read_text(encoding="utf-8"))["entries"]
    except (OSError, ValueError, KeyError):
        return None
    counts = dict.fromkeys(FAMILIES, 0)
    for entry in entries:
        family = entry.get("family") if isinstance(entry, dict) else None
        if family in counts:
            counts[family] += 1
    return counts


def waiting(records: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Missing capability -> how many open hypotheses wait for it: the demand for building it."""
    counts: dict[str, int] = {}
    for record in records or []:
        if record.get("status") == STATUS_OPEN:
            for capability in (record.get("fit") or {}).get("missing") or []:
                counts[capability] = counts.get(capability, 0) + 1
    return [{"capability": cid, "hypotheses": counts[cid]} for cid in MISSING_CAPABILITIES if cid in counts]


def hypothesis_view(data_dir: Path | str, *, root: Path | str | None = None) -> dict[str, Any]:
    """Records (newest first) with what each was turned into, and what the form offers."""
    data_dir, root = Path(data_dir), _root(root)
    detail = None
    try:
        records = list(reversed(STORE.read(data_dir)["hypotheses"]))
    except RecordError as exc:
        records, detail = [], str(exc)
    linked = links(data_dir)
    rows = []
    for record in records:
        found = linked.get(record["hypothesis_id"], [])
        missing = (record.get("fit") or {}).get("missing") or []
        stage = STATUS_DROPPED if record.get("status") == STATUS_DROPPED else (
            STAGE_QUANTIFIED if found else STAGE_NO_PATH if missing else STATUS_OPEN)
        # a record written before the fit questions existed has none of these: say so with nulls, never a guess
        rows.append({"other_sources": [], "frequency": None, "shape": None, "extra_data": [], "fit": None,
                     **record, "links": found, "stage": stage})
    usage = _usage_rows(root)
    return {
        "hypotheses": rows, "open": sum(r["status"] == STATUS_OPEN for r in rows),
        "dropped": sum(r["status"] == STATUS_DROPPED for r in rows),
        "no_path": sum(r["stage"] == STAGE_NO_PATH for r in rows), "waiting": waiting(records), "detail": detail,
        "kinds": list(KINDS), "directions": list(DIRECTIONS), "sources": list(SOURCES),
        "directions_by_kind": {kind: list(options) for kind, options in DIRECTIONS_BY_KIND.items()},
        "frequencies": list(FREQUENCIES), "shapes": list(SHAPES), "extra_data": list(EXTRA_DATA),
        "fit_table": [{"frequency": f, "shape": s, **fit(f, s)} for f in FREQUENCIES for s in SHAPES],
        "missing_capabilities": [{"id": cid, "current_practice": practice}
                                 for cid, practice in MISSING_CAPABILITIES.items()],
        "families": [{"family": f, "discovery_start": wd.FAMILY_START[f].isoformat(),
                      "usage_rows": usage[f] if usage is not None else None} for f in FAMILIES],
        "plan_paths": [{"id": p, "rule": rule} for p, rule in PLAN_PATHS],
        "literature": [{"paper_id": pid, "title": title} for pid, title in sorted(paper_titles(root).items())],
        "source": "hypothesis records / factor proposals / strategy specs / intraday specs / model experiments / mining runs (read-only)",
    }
