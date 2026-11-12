"""Build the research universe "加密 100" factor panels (HG-UNIVERSE-DISCOVERY-1105 item 3, CHG-2026-11-023).

Reads the research contract (``data/universe/binance_perp_index100_v1.json``), the perpetual daily bars
(``data/research/universe100/perp_daily.db``) and the derivatives (``derivatives.db``); writes
``data/research/universe100/factor_panel_u100_<panel>.db`` in the FactorPanelStore schema for each panel the
factor library uses (``1w``: Mondays, forward horizon "1w"; ``1d``: forward horizon "1d") and always ``1d`` (the
forward evaluation of discovered units; from the derivative window start when no entry screens on it), rebuilt
from scratch every time: ``panels_status.json`` is removed first and written last (``begin_build``), and each
panel is written to a temporary file that replaces the old one in one step (``write_panel``). Price factors from ``weekly_discovery.PRICE_START``; derivative factors from the derivative window
(``weekly_discovery.window_start``), so a factor never reads data before its recorded window.

Library entries defined by an expression (HG-FACTOR-PROPOSAL-1111) are computed by
``layer2_factor.expression_panels`` and written under their factor id into every panel, from their family's
window start; funding and derivative fields are missing before ``weekly_discovery.FAMILY_START``. Without
such entries nothing here differs from before.

Usage:
    python scripts/research/build_research_panels.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sqlite3
import sys
from contextlib import closing, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer2_factor import expression_panels
from sigforge.layer2_factor.index_panels import build_daily_panel, build_weekly_panel, panel_rows
from sigforge.layer2_factor.research_panels import derivative_factors, merge_panels
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.research.weekly_discovery import (
    FACTOR_FAMILY,
    FAMILY_START,
    PRICE_START,
    load_factor_library,
    window_start,
)

OUT = Path("research") / "universe100"
STATUS_NAME = "panels_status.json"


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def begin_build(root: Path) -> None:
    """Withdraw the previous completion record: until this rebuild finishes, the weekly discovery refuses
    ("research panels not built") instead of reading a panel that is being replaced."""
    (root / STATUS_NAME).unlink(missing_ok=True)


def write_panel(path: Path, factors, forwards, *, horizon: str) -> dict:
    """Write the panel to ``<path>.tmp`` and replace ``path`` in one step, so a reader (the daily evaluation of
    discovered units) sees the previous panel or the new one, never a partial one. A failure leaves the
    previous panel as it was; on Windows the replace also fails while another process holds the file open."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    counts = {}
    try:
        store = FactorPanelStore(tmp)
        for fid, by_ts in factors.items():  # one factor at a time keeps the row lists small
            rows, _ = panel_rows({fid: by_ts}, {}, horizon=horizon)
            store.upsert_many(factor_rows=rows, forward_rows=[])
            counts[fid] = {"rows": len(rows), "first": min(by_ts) if by_ts else None,
                           "last": max(by_ts) if by_ts else None}
        _, forward_rows = panel_rows({}, forwards, horizon=horizon)
        store.upsert_many(factor_rows=[], forward_rows=forward_rows)
    except BaseException:
        _release_connections()
        with suppress(OSError):  # keep the original error; the next run removes a leftover .tmp
            tmp.unlink(missing_ok=True)
        raise
    _release_connections()
    os.replace(tmp, path)
    return counts


def _release_connections() -> None:
    # FactorPanelStore's sqlite3 connections sit in a reference cycle and close only when collected; Windows
    # cannot replace or delete a file this process still holds open.
    gc.collect()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    root = data / OUT
    begin_build(root)
    contract = load_index_contract(data / RESEARCH_CONTRACT_RELPATH)
    members = research_members(contract)
    wanted = {s for syms in members.values() for s in syms}
    library = load_factor_library()
    screened = {e["panel"] for e in library["entries"]}
    panels = sorted(screened | {"1d"})  # 1d: the discovered units' forward evaluation (discovered_unit)

    bars: dict[str, dict[str, tuple[float, float]]] = {}
    with closing(_ro(root / "perp_daily.db")) as conn:
        for sym, day, close, qv in conn.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
            if sym in wanted:
                bars.setdefault(sym, {})[day] = (close, qv)
    funding: dict[str, list[tuple[int, float]]] = {}
    metrics: dict[str, dict[str, tuple]] = {}
    with closing(_ro(root / "derivatives.db")) as conn:
        for sym, t, rate in conn.execute("SELECT symbol, funding_time, rate FROM funding_rates ORDER BY symbol, funding_time"):
            funding.setdefault(sym, []).append((t, rate))
        for sym, day, oi, top, ls, taker in conn.execute(
                "SELECT symbol, day, oi_value_close, toptrader_ls_mean, long_short_mean, taker_ratio_mean FROM metrics_1d"):
            metrics.setdefault(sym, {})[day] = (oi, top, ls, taker)

    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    deriv_first = min(window_start("funding"), window_start("derivative_metrics"))
    starts = {f: datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat()
              for f, d in ((f, window_start(f)) for f in ("funding", "derivative_metrics"))}
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "contract": contract.fingerprint,
              "library_sha256": library["library_sha256"], "price_start": PRICE_START.isoformat(),
              "derivative_start": {f: window_start(f).isoformat() for f in ("funding", "derivative_metrics")},
              "end": end.isoformat(), "panels": {}}
    # entries defined by an expression: the fields they read, loaded once per operator set
    inputs = {version: expression_panels.load_inputs(
                  data, members, end=end, set_version=version, names=names,
                  mask_before={f: FAMILY_START[f] for f in ("funding", "derivative_metrics")})
              for version, names in expression_panels.entry_fields(library["entries"]).items()}
    first_ts = {"price": datetime(PRICE_START.year, PRICE_START.month, PRICE_START.day, tzinfo=timezone.utc).isoformat(),
                **starts}
    for name in panels:
        builder, step = (build_weekly_panel, 7) if name == "1w" else (build_daily_panel, 1)
        # a panel only the forward evaluation reads starts with the derivative window (lookbacks use the bars)
        first_day = PRICE_START if name in screened else deriv_first
        factors, forwards = builder(members, bars, start=first_day.isoformat(), end=end.isoformat())
        first = deriv_first + timedelta(days=(7 - deriv_first.weekday()) % 7) if name == "1w" else deriv_first
        days = [first + timedelta(days=i) for i in range(0, (end - first).days + 1, step)]
        extra = derivative_factors(members, funding, metrics, days=days)
        extra = {fid: {ts: v for ts, v in by_ts.items() if ts >= starts[FACTOR_FAMILY[fid]]}  # own family's window
                 for fid, by_ts in extra.items()}
        factors = merge_panels(factors, extra, forwards)
        if inputs:
            factors = merge_panels(factors, expression_panels.entry_panels(
                library["entries"], inputs, sorted(forwards), first_ts=first_ts), forwards)
        path = root / f"factor_panel_u100_{name}.db"  # rebuilt every time: the membership may be regenerated
        counts = write_panel(path, factors, forwards, horizon=name)
        forward_rows = sum(len(by_sym) for by_sym in forwards.values())
        report["panels"][name] = {"path": path.as_posix(), "timestamps": len(forwards), "forward_rows": forward_rows,
                                  "first": min(forwards) if forwards else None,
                                  "last": max(forwards) if forwards else None, "factors": counts}
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (root / STATUS_NAME).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({n: {k: v for k, v in p.items() if k != "factors"} for n, p in report["panels"].items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
