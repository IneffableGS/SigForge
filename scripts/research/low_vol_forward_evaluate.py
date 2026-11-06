"""Forward evaluation of H-LOWVOL-1W (frozen with docs/research/2026-11-04-h-lowvol-1w-preregistration.md).

Run once a day by ``run_single_evaluations.py`` (lock ``docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json``):
reads the crypto 20 index daily panel and writes the group-sequential result; CONTINUE carries no
statistics.

Usage:
    python scripts/research/low_vol_forward_evaluate.py --data-dir data --out result.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.layer7_evolution.research.low_vol_unit import PANEL_RELPATH, evaluate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    result = evaluate(Path(args.data_dir) / PANEL_RELPATH)
    Path(args.out).write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
