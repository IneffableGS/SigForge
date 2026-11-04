"""Backfill / accumulate the universe v2 factor panels (4h, 1h, 1d). Data only.

Writes ONLY:
  data/panels_v2/ohlcv_v2.db
  data/panels_v2/factor_panel_v2_{4h,1h,1d}.db
  data/panels_v2/factor_panel_v2_4h_deriv.db and factor_panel_v2_1h_flow.db
    (OI-11 step 4 panels from derivatives_history.db and the stream collector;
    the flow panel is built incrementally with a weekly full rebuild, OI-34)
  data/panels_v2/factor_panel_v2_1h_flow.state.json (last full rebuild)
  data/panels_v2/status.json and data/panels_v2/runs.ndjson (one line per run,
    including each panel's newest timestamp and whether it is stale)

Exit codes: 0 = every timeframe ok, 2 = some failed, 3 = all failed.

Usage:
    python scripts/ops/accumulate_factor_panels.py [--data-dir data] [--timeframes 4h 1h 1d]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer2_factor.derivative_panels import build_derivative_panel
from sigforge.layer2_factor.flow_panel_incremental import build_flow_panel_incremental
from sigforge.layer2_factor.universe_factor_panels import PANEL_DIR, TIMEFRAMES, accumulate, panel_freshness


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    parser.add_argument("--timeframes", nargs="+", default=list(TIMEFRAMES), choices=list(TIMEFRAMES))
    args = parser.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    report = accumulate(args.data_dir, timeframes=tuple(args.timeframes))
    for name, build in (("deriv_4h", build_derivative_panel), ("flow_1h", build_flow_panel_incremental)):
        try:
            report[name] = build(args.data_dir)
        except Exception as exc:  # noqa: BLE001 - one panel failing must not stop the others
            report[name] = {"error": f"{type(exc).__name__}: {exc}"}
        print(f"{name}: {report[name]}")
    # Read the panels themselves: a run can report ok while a panel does not advance.
    report["freshness"] = panel_freshness(args.data_dir, now=datetime.fromisoformat(report["run_at"]))
    stale = [name for name, row in report["freshness"].items() if row["stale"]]
    print(f"stale panels: {', '.join(stale) or 'none'}")

    out_dir = Path(args.data_dir) / PANEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (out_dir / "runs.ndjson").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(report, sort_keys=True) + "\n")

    rows = report["timeframes"].values()
    for row in rows:
        detail = row.get("error") or f"factor_ts={row.get('factor_ts')} symbols={row.get('symbols_with_data')}"
        print(f"{row['timeframe']}: {'ok' if row['ok'] else 'FAIL'} {detail}")
    failed = sum(1 for row in rows if not row["ok"])
    if failed == len(report["timeframes"]):
        return 3
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
