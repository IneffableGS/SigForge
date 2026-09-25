"""Generate RG-05 v2 Sequential-only Preregistration (18 cells).

Supersedes v1 (36 cells) after semantic audit found 18 Range Position cells
were duplicates of RG-06 D1. Zero-return semantics explicitly defined by
Human Gate 2026-09-17.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "research" / "rg-05"
OUT.mkdir(parents=True, exist_ok=True)

ASSETS = ("SOL", "BTC", "ETH")
HORIZONS = (6, 12, 24)
THRESHOLDS = (3, 5)
GATE_ID = "DEC-RESEARCH-ALPHA-2026-09-17"
PREREG_VERSION = "rg05-prereg-v2"

cells = []
cid = 0

for threshold in THRESHOLDS:
    for asset in ASSETS:
        for horizon in HORIZONS:
            cid += 1
            cells.append({
                "cell_id": f"RG05V2-{cid:03d}",
                "family": "B",
                "family_name": "Sequential Direction Pattern",
                "construction": f"SEQ-DIR-{threshold}",
                "sequential_threshold": threshold,
                "asset": asset,
                "label_horizon_hours": horizon,
                "signal_definition": {
                    "direction": {
                        "+1": "return[t] > 0",
                        "-1": "return[t] < 0",
                        "0": "return[t] == 0",
                    },
                    "run_length_up": "count of consecutive direction=+1 bars ending at t",
                    "run_length_down": "count of consecutive direction=-1 bars ending at t",
                    "zero_return_semantics": "direction=0 BREAKS BOTH RUNS (run_length_up=0 AND run_length_down=0)",
                    "zero_return_source": "Human Gate 2026-09-17 (ZERO_RETURN_SEMANTICS resolved)",
                    "long_condition": f"run_length_up >= {threshold}",
                    "short_condition": f"run_length_down >= {threshold}",
                    "flat_condition": "neither threshold met",
                    "lookahead": "NONE — uses only closed 1H bar returns",
                },
                "information_dimension": "sequential direction path (run length)",
                "not_equivalent_to": [
                    "momentum (uses cumulative net change, not per-bar direction count)",
                    "RSI (uses up/down magnitude classification, not consecutive direction)",
                    "range position (uses high/low range, not direction sequence)",
                ],
            })

canonical = json.dumps(cells, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

artifact = {
    "kind": "rg05_preregistration_v2",
    "version": PREREG_VERSION,
    "gate_id": GATE_ID,
    "created_at_utc": datetime.now(timezone.utc).isoformat(),
    "status": "FROZEN",
    "total_cells": len(cells),
    "preregistration_fingerprint": fingerprint,
    "supersedes": {
        "version": "rg05-prereg-v1",
        "fingerprint": "f88e5be40f706b56e2acaa6890150c971e67f4772fce6769834f56a1fe81deee",
        "reason": "18 Range Position cells = semantic duplicate of RG-06 D1 (all negative, best CI-low = -27.85 bps)",
        "superseded_by": "RG-05 FINAL SEMANTIC AUDIT (2026-09-17)",
    },
    "zero_return_semantics": {
        "status": "RESOLVED BY HUMAN GATE",
        "decision": "direction=0 when return==0; BREAKS BOTH RUNS",
        "source": "Human Decision 2026-09-17",
        "not_skipped": True,
        "not_carried_forward": True,
        "not_reinterpreted": True,
    },
    "excluded_family": {
        "name": "Range Position",
        "reason": "semantic duplicate of RG-06 D1",
        "cells_removed": 18,
        "all_negative": True,
        "best_ci_low_bps": -27.85,
    },
    "research_unit": {
        "assets": list(ASSETS),
        "timeframe": "1H",
        "data_source": "Binance USDT-M Futures 1H OHLCV",
        "data_files": {
            "SOL": "data/production_alpha/sol_usdt/raw/klines_1h.csv",
            "BTC": "data/experiment1b_research/raw/BTCUSDT-1h.csv",
            "ETH": "data/experiment1b_research/raw/ETHUSDT-1h.csv",
        },
        "rolling_basis": "30D (720 x 1h bars)",
    },
    "evaluation_contract": {
        "cost_rt_bps": 14,
        "cost_composition": "fee 5 bps/side + slippage 2 bps/side + realized funding",
        "oos_start": "2026-01-01T00:00:00Z",
        "oos_end": "data_end",
        "oos_identity": "calendar-based (matching Exp1/1B precedent; CycleLedger ADVANCED for future units)",
        "sampling": "non-overlap (every H-th bar)",
        "ci_method": "mean +/- 1.96 x SE (normal approximation)",
        "certification_threshold": "ci_low_bps >= 22.0 AND n >= 50",
        "certification_authority": "application.research_certification.evaluate_certification",
    },
    "multiplicity": {
        "method": "Holm step-down",
        "scope": "Research-Unit-wise",
        "alpha": 0.05,
        "family": "all 18 cells = one correction family",
        "implementation": "application.multiplicity_governance.holm_step_down",
    },
    "closed_space_declaration": {
        "total_previously_evaluated": 156,
        "this_round_cells": 18,
        "overlap_with_closed": "NONE (Sequential Direction uses PATH information not present in any closed cell)",
        "closed_cells_not_reopened": 156,
        "range_position_excluded": "semantic duplicate of RG-06 D1 (all negative)",
    },
    "cells": cells,
}

out_path = OUT / "preregistration_v2.json"
out_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Preregistration v2 written: {out_path}")
print(f"Cells: {len(cells)}")
print(f"Fingerprint: {fingerprint}")
print(f"Total: {len(cells)}")
