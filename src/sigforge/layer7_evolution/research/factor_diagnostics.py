"""Diagnostics of a recorded factor screen: the same result taken apart, never a new trial (research only).

A screen (``factor_screen.screen_factor``) leaves one exploration card: means over the scored periods. This
module splits that card into its periods (rank IC, gross, turnover, net), the mean forward return of five
buckets and the mean net per year, for the page that shows the factor library.

Two rules keep this from becoming another look at the data:

- **Window.** The decomposition is computed inside the card's own window (``first_ts`` .. ``last_ts``) with
  the card's own direction and construction. The research panels are rebuilt daily, so a later computation
  on the whole panel would include periods the screen never saw.
- **Reconciliation.** The mean of the recomputed net series must equal the card's
  ``net_turnover_scaled_bps`` (and the period count its ``n_periods``). If it does not, the result is
  ``NOT_RECONCILED`` and carries no series: the panel changed, and showing the new numbers under the old
  record would be wrong.

Variants (another holding period, quantile or weighting) are new trials: they go through a declared batch
(``factor_screen_run``), not through here. ``rank_correlation`` uses factor values only, no returns.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.ic import spearman
from sigforge.layer7_evolution.research.factor_screen import (
    STATUS_OK,
    load_panel_factor,
    long_short_periods,
    scored_timestamps,
)

Panel = Mapping[str, Mapping[str, float]]  # ts -> symbol -> value

RECONCILE_TOLERANCE_BPS = 1e-6
BUCKETS = 5
DIAGNOSTICS_RELDIR = Path("research") / "factor_diagnostics"
# As scripts/research/factor_screen_run.py reads a research_panel candidate; the reconciliation catches a drift.
RESEARCH_PANEL_RELDIR = Path("research") / "universe100"
BASELINE_FACTORS = ("ret_1d", "vol_28d")
CORRELATION_FILE = "correlation.json"
STATUS_RECONCILED = "RECONCILED"
STATUS_NOT_RECONCILED = "NOT_RECONCILED"
STATUS_NOT_AVAILABLE = "NOT_AVAILABLE"
STAT_KIND = "EXPLORATORY"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def decompose(factors: Panel, forwards: Panel, *, direction: str, cost_bps: float,
              baselines: Mapping[str, Panel] | None = None, rebalance_every: int = 1, weighting: str = "equal",
              risk: Panel | None = None) -> dict[str, Any]:
    """Per-period series, bucket means and yearly means of the long-short portfolio ``screen_factor`` judges.

    ``buckets_bps``: each scored period sorts its symbols by the factor in the declared direction and cuts
    them into ``BUCKETS`` equal groups (1 = least favoured, 5 = most favoured); the value is the mean forward
    return of the group, averaged over the periods, in bps.
    """
    baselines = dict(baselines or {})
    rows, _ = long_short_periods(factors, forwards, direction=direction, rebalance_every=rebalance_every,
                                 weighting=weighting, risk=risk, baselines=baselines)
    scored, _ = scored_timestamps(factors, forwards, baselines=baselines, risk=risk)
    sign = -1.0 if direction == "short" else 1.0
    buckets: list[list[float]] = [[] for _ in range(BUCKETS)]
    series: list[dict[str, Any]] = []
    for (ts, gross, turnover), (scored_ts, syms) in zip(rows, scored, strict=True):
        if ts != scored_ts:  # both walk the same scored timestamps in order
            raise ValueError(f"period mismatch: {ts} / {scored_ts}")
        x = [factors[ts][s] for s in syms]
        y = [forwards[ts][s] for s in syms]
        order = sorted(range(len(syms)), key=lambda i: (sign * x[i], syms[i]))
        for b in range(BUCKETS):
            group = order[b * len(order) // BUCKETS:(b + 1) * len(order) // BUCKETS]
            if group:
                buckets[b].append(sum(y[i] for i in group) / len(group))
        series.append({"ts": ts, "rank_ic": spearman(x, y), "gross_bps": gross, "turnover": turnover,
                       "net_bps": gross - 2 * cost_bps * turnover, "symbols": len(syms)})
    by_year: dict[str, list[float]] = {}
    for row in series:
        by_year.setdefault(row["ts"][:4], []).append(row["net_bps"])
    return {
        "series": series,
        "buckets_bps": [sum(b) / len(b) * 1e4 if b else None for b in buckets],
        "by_year": {year: {"periods": len(v), "mean_net_bps": sum(v) / len(v)} for year, v in sorted(by_year.items())},
    }


def diagnose(card: Mapping[str, Any], factors: Panel, forwards: Panel, *, cost_bps: float,
             baselines: Mapping[str, Panel] | None = None, risk: Panel | None = None) -> dict[str, Any]:
    """The card's decomposition inside its own window, or why there is none (see the module docstring)."""
    if card.get("status") != STATUS_OK or not card.get("first_ts") or not card.get("last_ts"):
        return {"status": STATUS_NOT_AVAILABLE,
                "reason": f"the screen is {card.get('status')}: {card.get('reason') or 'no scored window'}"}
    first, last = str(card["first_ts"]), str(card["last_ts"])
    recorded = card.get("net_turnover_scaled_bps")
    window = {ts: row for ts, row in forwards.items() if first <= ts <= last}
    parts = decompose(factors, window, direction=str(card["direction"]), cost_bps=cost_bps, baselines=baselines,
                      rebalance_every=int(card.get("rebalance_every") or 1),
                      weighting=str(card.get("weighting") or "equal"), risk=risk)
    series = parts["series"]
    recomputed = sum(r["net_bps"] for r in series) / len(series) if series else None
    base = {"window": [first, last], "recorded_net_bps": recorded, "recomputed_net_bps": recomputed}
    if recorded is None or recomputed is None:
        return {**base, "status": STATUS_NOT_RECONCILED, "reason": "no net return to compare"}
    if len(series) != card.get("n_periods"):
        return {**base, "status": STATUS_NOT_RECONCILED,
                "reason": f"{len(series)} periods in the window, the record has {card.get('n_periods')}"}
    if abs(recomputed - float(recorded)) > RECONCILE_TOLERANCE_BPS:
        return {**base, "status": STATUS_NOT_RECONCILED,
                "reason": "the panel changed inside the recorded window: the recomputed mean differs from the record"}
    return {**base, "status": STATUS_RECONCILED, "reason": None, **parts}


def rank_correlation(panels: Mapping[str, Panel], *, min_symbols: int = 10) -> dict[str, Any]:
    """Mean over the common timestamps of the cross-sectional rank correlation of every pair (factor values only).

    A timestamp counts for a pair when at least ``min_symbols`` symbols have both values. ``None`` where no
    timestamp qualifies.
    """
    ids = list(panels)
    matrix: list[list[float | None]] = [[1.0 if a == b else None for b in ids] for a in ids]
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            b = ids[j]
            values: list[float] = []
            for ts in sorted(set(panels[a]) & set(panels[b])):
                syms = sorted(set(panels[a][ts]) & set(panels[b][ts]))
                if len(syms) < min_symbols:
                    continue
                r = spearman([panels[a][ts][s] for s in syms], [panels[b][ts][s] for s in syms])
                if r is not None:
                    values.append(r)
            matrix[i][j] = matrix[j][i] = sum(values) / len(values) if values else None
    return {"ids": ids, "matrix": matrix}


def _write(path: Path, body: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
    tmp.replace(path)


def _safe_name(name: Any) -> str:
    """A batch or entry id used as a file name: letters, digits, dot, dash and underscore only."""
    text = str(name or "")
    if not _NAME.match(text):
        raise ValueError(f"not a batch or entry id: {text!r}")
    return text


def batch_dir(data_dir: Path, batch_id: str) -> Path:
    return Path(data_dir) / DIAGNOSTICS_RELDIR / _safe_name(batch_id).lower()


def write_batch(report: Mapping[str, Any], data_dir: Path, *, cost_bps: float) -> dict[str, str]:
    """Diagnostics of the batch's library entries, one file each, plus their rank correlation.

    Only ``research_panel`` results that name a ``library_entry`` (the weekly discovery) are handled; the
    panels are read the way ``factor_screen_run`` reads them. Returns ``{library_entry: status}``.
    """
    data_dir = Path(data_dir)
    batch_id = str(report.get("batch_id") or "")
    out = batch_dir(data_dir, batch_id)
    generated_at = datetime.now(timezone.utc).isoformat()
    cache: dict[tuple[Path, str], tuple[dict, dict]] = {}

    def panel_of(db: Path, factor: str, horizon: str) -> tuple[dict, dict]:
        if (db, factor) not in cache:
            cache[(db, factor)] = load_panel_factor(db, factor, horizon)
        return cache[(db, factor)]

    statuses: dict[str, str] = {}
    windows: dict[str, dict] = {}
    for r in report.get("results") or []:
        entry = r.get("library_entry")
        if r.get("source") != "research_panel" or not entry or not _NAME.match(str(entry)):
            continue
        panel_name, factor = str(r.get("panel")), str(r.get("factor"))
        db = data_dir / RESEARCH_PANEL_RELDIR / f"factor_panel_u100_{panel_name}.db"
        head = {"batch_id": batch_id, "library_entry": entry, "factor": factor, "panel": panel_name,
                "direction": r.get("direction"), "spec_sha256": report.get("spec_sha256"),
                "generated_at": generated_at, "stat_kind": STAT_KIND, "cost_bps_round_trip": cost_bps}
        try:
            lo, hi = r["period"]
            forwards = {ts: v for ts, v in panel_of(db, "ret_1d", panel_name)[1].items() if lo <= ts < hi}
            factors = {ts: v for ts, v in panel_of(db, factor, panel_name)[0].items() if ts in forwards}
            baselines = {b: panel_of(db, b, panel_name)[0] for b in BASELINE_FACTORS if b != factor}
            result = diagnose(r, factors, forwards, cost_bps=cost_bps, baselines=baselines)
        except Exception as exc:  # noqa: BLE001 - reported per entry; the other entries still get theirs
            result = {"status": STATUS_NOT_AVAILABLE, "reason": f"{type(exc).__name__}: {exc}"}
        else:
            if result["status"] == STATUS_RECONCILED:
                first, last = result["window"]
                windows[entry] = {ts: v for ts, v in factors.items() if first <= ts <= last}
        _write(out / f"{entry}.json", {**head, **result})
        statuses[entry] = result["status"]
    if windows:
        _write(out / CORRELATION_FILE, {"batch_id": batch_id, "generated_at": generated_at,
                                        "note": "factor values only, no returns", **rank_correlation(windows)})
    return statuses


def read_entry(data_dir: Path, batch_id: str, entry_id: str) -> dict[str, Any] | None:
    try:
        path = batch_dir(data_dir, batch_id) / f"{_safe_name(entry_id)}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_correlation(data_dir: Path, batch_id: str) -> dict[str, Any] | None:
    try:
        return json.loads((batch_dir(data_dir, batch_id) / CORRELATION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
