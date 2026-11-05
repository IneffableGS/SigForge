"""Weekly automated discovery on the research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 3,
CHG-2026-11-023; exploratory, NOT governed evidence, never a trading input).

Rules fixed before the first run:

- **Library.** Only entries of ``config/research/discovery/factor_library.json`` are screened. Each names a
  panel factor (``research_panels.FACTOR_IDS``), its data family, a direction, a rationale and a source (a
  literature registry id or an existing research record). New ideas enter by adding an entry, never ad hoc.
- **Trials.** Every screen goes through ``factor_screen_run`` (spec written and hashed first, one exploration
  ledger record per screen; the deflated Sharpe uses the cumulative trial count). An entry is screened at most
  once per data quarter (``quarter_of``), so a weekly run screens the entries added since the last run and,
  in the first week of a quarter, the whole library again.
- **Windows.** Price data counts as fully used (``data_usage`` PRICE-EARLY-RESEARCH): from ``PRICE_START``.
  Funding and derivative metrics only from ``DERIVATIVE_START``, where an all-symbol use is already recorded
  (DISCOVERY-B2-VISION / -FUNDING), plus the factors' input lookback, so the earlier history stays unused
  for two-stage holdout tests of what discovery finds. The run refuses to read a family whose window is
  not recorded in ``docs/registries/data_usage.json`` under ``USAGE_IDS`` (``usage_recorded``).
- **Candidates.** ``passes``: status OK, block-bootstrap lower bound of the turnover-scaled net mean > 0 bps,
  and deflated Sharpe probability >= 0.95. Passing makes a "待预注册候选" (``STATUS_PENDING``) and nothing
  more: preregistration is the owner's decision (decision ③ 甲).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.index_panels import FACTOR_IDS as PRICE_FACTOR_IDS
from sigforge.layer2_factor.research_panels import DERIVATIVE_FACTOR_IDS, WINDOW_DAYS
from sigforge.layer7_evolution.alpha.measure import LONG_SHORT_QUANTILE, long_short_leg_weights
from sigforge.layer7_evolution.research.factor_screen import scored_timestamps

_ROOT = Path(__file__).resolve().parents[4]
LIBRARY_PATH = Path("config/research/discovery/factor_library.json")
ENTRY_ID = re.compile(r"^[A-Z0-9]+(-[A-Z0-9]+)*$")  # becomes part of unit ids and file names
LITERATURE_PATH = Path("docs/research/literature/registry.jsonl")
PANELS = ("1d", "1w")
FACTOR_FAMILY = {**{f: "price" for f in PRICE_FACTOR_IDS}, "funding_7d": "funding",
                 **{f: "derivative_metrics" for f in DERIVATIVE_FACTOR_IDS if f != "funding_7d"}}
PRICE_START = date(2021, 1, 4)  # first Monday of 2021; the research universe history starts 2020-09
DERIVATIVE_START = date(2025, 10, 27)  # DISCOVERY-B2-VISION / DISCOVERY-B2-VISION-FUNDING (all symbols)
DERIVATIVE_LOOKBACK_DAYS = WINDOW_DAYS + 1  # oi_chg_7d reads the close of D-8
FAMILY_START = {"price": PRICE_START, "funding": DERIVATIVE_START, "derivative_metrics": DERIVATIVE_START}
USAGE_IDS = {"price": "DISCOVERY-WEEKLY-U100-PRICE", "funding": "DISCOVERY-WEEKLY-U100-FUNDING",
             "derivative_metrics": "DISCOVERY-WEEKLY-U100-DERIVATIVES"}
COST_BPS_ROUND_TRIP = 17.0  # the measured round trip of the trading pool, as in batches B2-B5
MIN_BOOT_LO_BPS = 0.0
MIN_DEFLATED_SHARPE = 0.95
BATCH_PREFIX = "DISCOVERY-WEEKLY"
STATUS_PENDING = "PENDING_PREREGISTRATION"
STATUS_LAPSED = "LAPSED"
STATUS_PREREGISTERED = "PREREGISTERED"
STATUS_DECLINED = "DECLINED"
SELECTION_RULE = (f"status OK, scaled_net_boot_lo_bps > {MIN_BOOT_LO_BPS:g} and deflated_sharpe_probability >= "
                  f"{MIN_DEFLATED_SHARPE:g}; passing only makes a candidate for preregistration")


def _full(path: Path | str, root: Path) -> Path:
    return Path(path) if Path(path).is_absolute() else root / path


def _literature_ids(path: Path) -> set[str]:
    return {json.loads(line)["paper_id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def load_factor_library(path: Path | str = LIBRARY_PATH, *, root: Path | str = _ROOT) -> dict[str, Any]:
    """The validated library plus ``library_sha256`` (LF-normalized bytes)."""
    root = Path(root)
    raw = _full(path, root).read_bytes()
    library = json.loads(raw)
    literature = _literature_ids(root / LITERATURE_PATH)
    seen: set[str] = set()
    for e in library.get("entries") or []:
        where = e.get("id")
        if not where or where in seen or not ENTRY_ID.match(str(where)):
            raise ValueError(f"missing, duplicate or malformed entry id {where!r} (pattern {ENTRY_ID.pattern})")
        seen.add(where)
        if e.get("factor") not in FACTOR_FAMILY:
            raise ValueError(f"{where}: unknown factor {e.get('factor')!r}")
        if e.get("family") != FACTOR_FAMILY[e["factor"]]:
            raise ValueError(f"{where}: {e['factor']} is {FACTOR_FAMILY[e['factor']]} data, not {e.get('family')!r}")
        if e.get("panel") not in PANELS or e.get("direction") not in ("long", "short"):
            raise ValueError(f"{where}: panel must be one of {PANELS} and direction long or short")
        if not str(e.get("rationale", "")).strip():
            raise ValueError(f"{where}: a rationale is required")
        ref = e.get("reference") or {}
        if not ((ref.get("literature") and ref["literature"] in literature)
                or (ref.get("record") and (root / ref["record"]).exists())):
            raise ValueError(f"{where}: reference must be a literature registry id or an existing record: {ref}")
    if not seen:
        raise ValueError("the library has no entries")
    library["library_sha256"] = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    return library


def quarter_of(day: date) -> str:
    return f"{day.year}Q{(day.month - 1) // 3 + 1}"


def screened_entries(ledger_path: Path | str, quarter: str) -> set[str]:
    """Library entry ids with an exploration ledger record in ``quarter``."""
    path = Path(ledger_path)
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            params = json.loads(line).get("parameters") or {}
            if params.get("quarter") == quarter and params.get("library_entry"):
                out.add(params["library_entry"])
    return out


def due_entries(entries: Iterable[Mapping[str, Any]], screened: set[str]) -> list[Mapping[str, Any]]:
    return [e for e in entries if e["id"] not in screened]


def _ts(d: date) -> str:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat()


def window_start(family: str) -> date:
    start = FAMILY_START[family]
    return start if family == "price" else start + timedelta(days=DERIVATIVE_LOOKBACK_DAYS)


def batch_spec(entries: Sequence[Mapping[str, Any]], *, now: datetime, library_sha256: str,
               batch_id: str | None = None) -> dict[str, Any]:
    """A ``factor_screen.load_screen_spec`` batch of the due entries, written before the run."""
    day = now.astimezone(timezone.utc).date()
    end = _ts(day)
    return {
        "batch_id": batch_id or f"{BATCH_PREFIX}-{day:%Y%m%d}", "declared_at": now.isoformat(), "automated": True,
        "quarter": quarter_of(day), "library": LIBRARY_PATH.as_posix(), "library_sha256": library_sha256,
        "note": "Weekly automated discovery on the research universe (HG-UNIVERSE-DISCOVERY-1105). Declared by "
                "the scheduler before the run; exploratory, not governed evidence.",
        "selection_rule": SELECTION_RULE, "discovery_end": end, "cost_bps_round_trip": COST_BPS_ROUND_TRIP,
        "candidates": [{"factor": e["factor"], "source": "research_panel", "universe": "u100", "panel": e["panel"],
                        "direction": e["direction"], "rebalance_every": 1, "library_entry": e["id"],
                        "family": e["family"], "quarter": quarter_of(day),
                        "period": [_ts(window_start(e["family"])), end], "rationale": e["rationale"]}
                       for e in entries],
    }


def passes(card: Mapping[str, Any]) -> bool:
    lo, dsr = card.get("scaled_net_boot_lo_bps"), card.get("deflated_sharpe_probability")
    return (card.get("status") == "OK" and lo is not None and dsr is not None
            and lo > MIN_BOOT_LO_BPS and dsr >= MIN_DEFLATED_SHARPE)


_SCREEN_FIELDS = ("status", "reason", "first_ts", "last_ts", "n_periods", "direction_rank_ic_mean", "rank_ic_t",
                  "incremental_rank_ic_mean", "gross_bps", "mean_turnover", "net_turnover_scaled_bps",
                  "scaled_net_boot_lo_bps", "scaled_net_boot_hi_bps", "deflated_sharpe_probability",
                  "number_of_trials", "leg_liquidity_usdt")


def merge_candidates(state: Mapping[str, Any], results: Iterable[Mapping[str, Any]], *, batch_id: str,
                     generated_at: str) -> dict[str, Any]:
    """Fold one batch into the candidate list (keyed by library entry).

    Passing makes or re-opens a pending candidate; a pending one that fails its re-screen lapses; a
    preregistered or declined one keeps its status (its evaluation or the owner's decision is separate).
    """
    out = {"updated_at": generated_at, "selection_rule": SELECTION_RULE,
           "candidates": {k: dict(v) for k, v in (state.get("candidates") or {}).items()}}
    for r in results:
        cid, ok = r["library_entry"], passes(r)
        screen = {"batch_id": batch_id, "passed": ok, **{k: r.get(k) for k in _SCREEN_FIELDS if k in r}}
        current = out["candidates"].get(cid)
        if current is None:
            if not ok:
                continue
            current = {"candidate_id": cid, "factor": r["factor"], "panel": r["panel"], "direction": r["direction"],
                       "first_batch": batch_id, "screens": []}
        current["screens"] = [*current.get("screens", []), screen]
        current["latest"] = screen
        if current.get("status") in (STATUS_PREREGISTERED, STATUS_DECLINED):
            pass
        elif ok:
            current["status"] = STATUS_PENDING
        else:
            current["status"] = STATUS_LAPSED
        out["candidates"][cid] = current
    return out


def leg_liquidity(factors, forwards, size, *, quantile: float = LONG_SHORT_QUANTILE) -> float | None:
    """Capacity proxy: median over scored periods of the smallest 90-day median daily quote volume (USDT)
    among the symbols of both legs (``size`` is the ``size_qv90`` panel, the log of that volume)."""
    per_period = []
    for ts, syms in scored_timestamps(factors, forwards, baselines={}, risk=None)[0]:
        top, bottom = long_short_leg_weights({s: factors[ts][s] for s in syms}, quantile)
        sizes = [size[ts][s] for s in (*top, *bottom) if s in size.get(ts, {})]
        if sizes:
            per_period.append(math.exp(min(sizes)))
    return statistics.median(per_period) if per_period else None


def usage_recorded(entries: Iterable[Mapping[str, Any]], family: str) -> bool:
    """The registry records discovery's ongoing all-symbol use of ``family`` from its window start."""
    for e in entries:
        start = e.get("start")
        if (e.get("id") == USAGE_IDS.get(family) and e.get("family") == family and e.get("symbols") == "all"
                and e.get("end") is None and start and date.fromisoformat(str(start)[:10]) <= FAMILY_START[family]):
            return True
    return False
