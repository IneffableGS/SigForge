"""Forward units preregistered from the weekly discovery (HG-UNIVERSE-DISCOVERY-1105 item 4, CHG-2026-11-023;
发现候选的前瞻预注册单元).

The owner approves a "待预注册候选" on the research screening page (decision ③ 甲); the approval freezes the
unit ``H-U100-<library entry id>``:

- ``data/research/preregistrations/<unit>.json`` - the spec (construction, forward start, looks, approver, the
  candidate's screens and the factor library version); written once, never overwritten;
- ``<unit>-lock.json`` - the spec's sha256 and the sha256 of every code file in ``LOCKED_FILES`` (the files that
  compute the panel and the verdict). A mismatch marks the unit INVALID (``run_single_evaluations``). Edit a
  locked file only together with an amendment record: add new factors in a new module instead. A unit of
  an entry defined by an expression (HG-FACTOR-PROPOSAL-1111) records the expression in its spec and also
  locks the expression core, the expression panel code and the operator set it names (``locked_files``).

Construction (the screened one made a forward test, as H-LOWVOL-1W): the entry's factor on the research
universe daily panel (``factor_panel_u100_1d.db``: point-in-time membership, factor from data before ``ts``,
forward = the 1d bar starting at ``ts``), the extreme ``QUANTILE`` held long / short with equal weights
(``measure.long_short_leg_weights``) in the screened direction, re-formed every ``REBALANCE_EVERY`` scored
days (the screened weekly holding), net of ``2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover``. Forward from
the first Monday 00:00 UTC strictly after the approval; nothing before it is read. One period per day, judged
group-sequentially at ``LOOKS`` (O'Brien-Fleming, one-sided ``ONE_SIDED_ALPHA``) by
``research_gate.evaluate_sequential_research_gate`` (annualized Sharpe > 1.0, HG-GATE-1104).

The first final verdict is recorded once by ``run_single_evaluations``; the confirmatory test registry
gains one entry at that verdict (its counting rule), not at the approval.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer2_factor.expression import load_operator_set, set_relpath
from sigforge.layer7_evolution.alpha.measure import leg_turnover, long_short_leg_weights
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.research_gate import evaluate_sequential_research_gate
from sigforge.layer7_evolution.research.sequential_evaluation import obrien_fleming_boundaries

_ROOT = Path(__file__).resolve().parents[4]
UNIT_PREFIX = "H-U100-"
PREREG_RELDIR = Path("research") / "preregistrations"
PANEL_RELPATH = Path("research") / "universe100" / "factor_panel_u100_1d.db"
QUANTILE = 0.3
REBALANCE_EVERY = 7
MIN_SYMBOLS = 5
LOOKS = (90, 180, 270, 365)
ONE_SIDED_ALPHA = 0.025
PERIOD_HOURS = 24.0
BLOCK_SIZE = 7
GATE = "HG-GATE-1104 (annualized Sharpe > 1.0)"
COST_RULE = "2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover per period"
PENDING = "PENDING_PREREGISTRATION"
LOCKED_FILES = (
    "src/sigforge/layer7_evolution/research/discovered_unit.py",
    "src/sigforge/layer7_evolution/research/research_gate.py",
    "src/sigforge/layer7_evolution/research/period_invariant_gate.py",
    "src/sigforge/layer7_evolution/research/sequential_evaluation.py",
    "src/sigforge/layer7_evolution/research/mean_reversion_cost_sensitivity.py",
    "src/sigforge/layer7_evolution/research/weekly_discovery.py",
    "src/sigforge/layer7_evolution/alpha/measure.py",
    "src/sigforge/layer7_evolution/alpha/policy.py",
    "src/sigforge/layer2_factor/research_panels.py",
    "src/sigforge/layer2_factor/index_panels.py",
    "src/sigforge/layer2_factor/pit_price_panel.py",
    "src/sigforge/layer0_universe/research_universe.py",
    "src/sigforge/layer0_universe/crypto_index.py",
    "src/sigforge/layer0_universe/pit_membership.py",
    "src/sigforge/layer1_data/sources/research_derivatives.py",
    "src/sigforge/layer1_data/sources/vision_download.py",
    "src/sigforge/layer1_data/sources/binance_vision.py",
    "src/sigforge/contracts/production_costs.py",
    "src/sigforge/contracts/risk_metrics.py",
    "scripts/research/build_research_universe.py",
    "scripts/research/research_universe_derivatives.py",
    "scripts/research/build_research_panels.py",
    "scripts/research/discovered_units_evaluate.py",
)

# A unit of an entry defined by an expression (HG-FACTOR-PROPOSAL-1111) also locks what computes that factor:
# the expression core, the panel code and the operator set version the entry names.
EXPRESSION_KEYS = ("expression", "expression_set", "expression_sha256")
EXPRESSION_LOCKED_FILES = (
    "src/sigforge/layer2_factor/expression.py",
    "src/sigforge/layer2_factor/expression_panels.py",
)

Panel = dict[str, dict[str, float]]


class PreregistrationError(ValueError):
    """The approval cannot freeze a unit (wrong candidate state, missing approver, library mismatch)."""


def sha256_file(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def forward_start_after(at: datetime) -> datetime:
    """The first Monday 00:00 UTC strictly after ``at``."""
    at = at.astimezone(timezone.utc)
    day = at.date() + timedelta(days=1)
    day += timedelta(days=(7 - day.weekday()) % 7)
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


def preregistration_spec(candidate: Mapping[str, Any], entry: Mapping[str, Any], *, approved_by: str, note: str,
                         now: datetime, library_sha256: str) -> dict[str, Any]:
    if candidate.get("status") != PENDING:
        raise PreregistrationError(f"candidate {candidate.get('candidate_id')} is {candidate.get('status')}, not {PENDING}")
    if not str(approved_by or "").strip():
        raise PreregistrationError("the approver's name is required")
    for key in ("factor", "direction", "panel"):
        if candidate.get(key) != entry.get(key):
            raise PreregistrationError(f"candidate and library entry differ in {key}")
    if candidate.get("candidate_id") != entry.get("id"):
        raise PreregistrationError("candidate and library entry differ in id")
    expression = {k: entry[k] for k in EXPRESSION_KEYS} if entry.get("expression") is not None else {}
    return {
        "unit_id": f"{UNIT_PREFIX}{entry['id']}", "kind": "discovered_forward_unit",
        "decision": "HG-UNIVERSE-DISCOVERY-1105 (CHG-2026-11-023), decision 3: preregistration approved by the owner",
        "approved_by": str(approved_by).strip(), "approval_note": str(note or "").strip(), "approved_at": now.isoformat(),
        "factor": entry["factor"], "family": entry["family"], "direction": entry["direction"], **expression,
        "rationale": entry["rationale"], "reference": dict(entry["reference"]),
        "panel": PANEL_RELPATH.as_posix(), "quantile": QUANTILE, "weighting": "equal",
        "rebalance_every": REBALANCE_EVERY, "min_symbols": MIN_SYMBOLS,
        "forward_start": forward_start_after(now).isoformat(), "looks": list(LOOKS),
        "one_sided_alpha": ONE_SIDED_ALPHA, "period_hours": PERIOD_HOURS, "block_size": BLOCK_SIZE,
        "gate": GATE, "cost": COST_RULE, "cost_bps": PRODUCTION_CONSERVATIVE_TCA_BPS,
        "source": {"candidate_id": candidate["candidate_id"], "library_sha256": library_sha256,
                   "first_batch": candidate.get("first_batch"), "screens": list(candidate.get("screens") or []),
                   "latest": candidate.get("latest")},
    }


def locked_files(spec: Mapping[str, Any]) -> tuple[str, ...]:
    """The code files a unit's lock hashes: ``LOCKED_FILES``, plus the expression code for an expression entry
    (the core, the panel code, the entry's operator set and the sets that one is built on, ``DEPENDS_ON``)."""
    if spec.get("expression") is None:
        return LOCKED_FILES
    version = spec["expression_set"]
    depends = getattr(importlib.import_module(load_operator_set(version).module), "DEPENDS_ON", ())
    return (*LOCKED_FILES, *EXPRESSION_LOCKED_FILES, set_relpath(version), *depends)


def _paths(data_dir: Path | str, unit_id: str) -> tuple[Path, Path]:
    folder = Path(data_dir) / PREREG_RELDIR
    return folder / f"{unit_id}.json", folder / f"{unit_id}-lock.json"


def write_preregistration(spec: Mapping[str, Any], data_dir: Path | str, *,
                          root: Path | str = _ROOT) -> tuple[Path, Path]:
    """Write the spec and its lock once (``FileExistsError`` if the unit exists)."""
    spec_path, lock_path = _paths(data_dir, spec["unit_id"])
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    with spec_path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(spec, indent=2, ensure_ascii=False))
    lock = {"preregistration": spec["unit_id"], "units": [spec["unit_id"]], "spec": spec_path.name,
            "spec_sha256": sha256_file(spec_path), "forward_start": spec["forward_start"],
            "looks_periods": list(spec["looks"]), "one_sided_alpha": spec["one_sided_alpha"], "gate": spec["gate"],
            "authorization": [f"{spec['approved_by']} {spec['approved_at']} (research screening page)"],
            "hash_rule": "sha256 of the file bytes with CRLF normalized to LF",
            "files": {rel: sha256_file(Path(root) / rel) for rel in locked_files(spec)}}
    with lock_path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(lock, indent=2, ensure_ascii=False))
    return spec_path, lock_path


def lock_problems(lock_path: Path | str, data_dir: Path | str, *, root: Path | str = _ROOT) -> list[str]:
    """Files whose hash differs from the lock: the spec (by name) and the locked code files."""
    lock_path = Path(lock_path)
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [f"{lock_path.name} (lock unreadable)"]
    spec_path = Path(data_dir) / PREREG_RELDIR / lock["spec"]
    bad = [] if spec_path.is_file() and sha256_file(spec_path) == lock.get("spec_sha256") else [spec_path.name]
    for rel, digest in (lock.get("files") or {}).items():
        path = Path(root) / rel
        if not path.is_file() or sha256_file(path) != digest:
            bad.append(rel)
    return bad


def load_panels(db: Path | str, factor_id: str) -> tuple[Panel, Panel]:
    factors: Panel = {}
    forwards: Panel = {}
    with sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True) as conn:
        for ts, sym, value in conn.execute("SELECT ts, symbol, value FROM factor_values WHERE factor_id = ?",
                                           (factor_id,)):
            if value is not None:
                factors.setdefault(ts, {})[sym] = float(value)
        for ts, sym, ret in conn.execute("SELECT ts, symbol, return_pct FROM forward_returns WHERE horizon = '1d'"):
            if ret is not None:
                forwards.setdefault(ts, {})[sym] = float(ret)
    return factors, forwards


def build_periods(spec: Mapping[str, Any], db: Path | str) -> list[PanelTrade]:
    factors, forwards = load_panels(db, spec["factor"])
    start = datetime.fromisoformat(spec["forward_start"])
    long_side = spec["direction"] == "long"
    rows: list[tuple[str, float, float]] = []
    prev: tuple[dict[str, float], dict[str, float]] | None = None
    for ts in sorted(t for t in factors if datetime.fromisoformat(t) >= start):
        fwd = forwards.get(ts, {})
        values = {s: v for s, v in factors[ts].items() if s in fwd}
        if len(values) < spec["min_symbols"] or len(set(values.values())) < 2:
            continue
        if prev is None or len(rows) % spec["rebalance_every"] == 0:
            top, bottom = long_short_leg_weights(values, spec["quantile"])
            legs = (top, bottom) if long_side else (bottom, top)
            turnover = leg_turnover(legs, prev)
            prev = legs
        else:
            legs, turnover = prev, 0.0  # held between rebalances; a held symbol without a return adds 0
        long_w, short_w = legs
        gross = sum(w * fwd.get(s, 0.0) for s, w in long_w.items()) - sum(w * fwd.get(s, 0.0) for s, w in short_w.items())
        rows.append((ts, gross * 1e4, turnover))
    cost = float(spec["cost_bps"])
    return [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                       regime="all", gross_bps=g, net_bps=g - 2 * cost * t, mae_bps=None) for ts, g, t in rows]


def evaluate(spec: Mapping[str, Any], db: Path | str) -> dict[str, Any]:
    looks = tuple(int(n) for n in spec["looks"])
    result = evaluate_sequential_research_gate(
        build_periods(spec, db), looks=looks, boundaries=obrien_fleming_boundaries(looks, float(spec["one_sided_alpha"])),
        period_hours=float(spec["period_hours"]), block_size=int(spec["block_size"]))
    return {"unit_id": spec["unit_id"], **result}


def evaluate_all(data_dir: Path | str, *, root: Path | str = _ROOT) -> list[dict[str, Any]]:
    """One result per preregistered unit, each with ``lock_problems`` (empty when spec and code match)."""
    out = []
    for lock_path in sorted((Path(data_dir) / PREREG_RELDIR).glob(f"{UNIT_PREFIX}*-lock.json")):
        unit_id = lock_path.name[: -len("-lock.json")]
        problems = lock_problems(lock_path, data_dir, root=root)
        if problems:
            out.append({"unit_id": unit_id, "verdict": "INVALID", "lock_problems": problems})
            continue
        spec = json.loads(_paths(data_dir, unit_id)[0].read_text(encoding="utf-8"))
        panel = Path(data_dir) / spec["panel"]
        if not panel.is_file():  # never recorded: EVIDENCE MISSING is not a verdict
            out.append({"unit_id": unit_id, "verdict": "EVIDENCE MISSING", "look": 0, "n_periods": 0,
                        "reason": f"research panel missing: {spec['panel']}", "lock_problems": []})
            continue
        out.append({**evaluate(spec, panel), "lock_problems": []})
    return out
