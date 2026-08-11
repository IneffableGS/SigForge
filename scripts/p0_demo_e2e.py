#!/usr/bin/env python3
"""P0-F Phase 1: DEMO Real-Decision E2E evidence CLI (DRY-RUN only, no orders).

Drives the REAL decision chain (universe -> candidate -> fusion -> provenance)
through TradeService.trade in dry-run mode and emits layered evidence.
force_open is hard-rejected; soak force-open samples are NEVER decision
evidence. Requires explicit invocation for a real dry-run (network market data
is the normal analyze path); tests run with static_data.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _main() -> int:
    p = argparse.ArgumentParser(
        prog="p0_demo_e2e",
        description="P0-F dry-run decision-chain E2E evidence (no orders)",
    )
    p.add_argument("symbol", nargs="?", default="BTC/USDT")
    p.add_argument("--require-provenance", action="store_true",
                   help="intent must carry complete provenance (structural + "
                        "direction_reason/sizing_rationale/candidate_rank)")
    p.add_argument("--profile", default="p0_demo")
    p.add_argument("--config-dir", dest="config_dir", default="config")
    p.add_argument("--data-dir", dest="data_dir", default=str(ROOT / "data" / "demo_e2e"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    sys.path.insert(0, str(ROOT))
    from sigforge.application.p0_demo_e2e import (
        build_demo_settings,
        run_demo_e2e,
    )
    from sigforge.core.config.settings import load_sigforge_settings

    settings = build_demo_settings(load_sigforge_settings(args.config_dir))
    evidence = asyncio.run(
        run_demo_e2e(
            settings,
            args.data_dir,
            symbol=args.symbol,
            profile=args.profile,
            require_provenance=args.require_provenance,
            static_data=False,
        )
    )
    if args.json:
        print(json.dumps(evidence.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"p0-demo-e2e trace={evidence.trace_id} "
            f"source={evidence.decision_source} force_open={evidence.force_open} "
            f"intent={evidence.intent_id or '-'} provenance_ok={evidence.provenance_ok}"
        )
    if (
        args.require_provenance
        and evidence.intent_id is not None
        and not evidence.provenance_ok
    ):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
