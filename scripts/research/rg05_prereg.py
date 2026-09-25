"""Generate the RG-05 Final Preregistration Artifact (36 cells).

Produces a formal preregistration JSON with all cells explicitly enumerated,
definitions frozen, and provenance recorded. This is the authoritative
pre-registration document — no cells may be added or removed after this
artifact is created without a new Human Gate.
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
GATE_ID = "DEC-RESEARCH-ALPHA-2026-09-17"
PREREG_VERSION = "rg05-prereg-v1"

# --- Cell definitions -------------------------------------------------------

cells = []
cid = 0

# Primitive A: High/Low Range Position
for construction, lookback in [("RANGE-POS-12", 12), ("RANGE-POS-24", 24)]:
    for asset in ASSETS:
        for horizon in HORIZONS:
            cid += 1
            cells.append({
                "cell_id": f"RG05-{cid:03d}",
                "family": "A",
                "family_name": "High/Low Range Position",
                "construction": construction,
                "lookback_bars": lookback,
                "asset": asset,
                "label_horizon_hours": horizon,
                "signal_definition": {
                    "formula": "(close[t] - rolling_low_N[t]) / (rolling_high_N[t] - rolling_low_N[t])",
                    "rolling_low": f"min(low[t-{lookback-1}..t])",
                    "rolling_high": f"max(high[t-{lookback-1}..t])",
                    "long_condition": "range_pos < 0.2",
                    "short_condition": "range_pos > 0.8",
                    "flat_condition": "0.2 <= range_pos <= 0.8",
                    "zero_range_behavior": "signal = 0 (undefined range, no trade)",
                    "lookahead": "NONE — rolling window strictly backward-looking",
                },
                "information_dimension": "intrabar location within high/low range",
                "not_equivalent_to": [
                    "momentum (uses close pct_change, not high/low range)",
                    "RSI (uses up/down bar classification, not range position)",
                    "MA deviation (uses close vs SMA, not high/low range)",
                    "Donchian breakout (uses close > prior high, not range position)",
                ],
            })

# Primitive B: Sequential Direction Pattern
for construction, threshold in [("SEQ-DIR-3", 3), ("SEQ-DIR-5", 5)]:
    for asset in ASSETS:
        for horizon in HORIZONS:
            cid += 1
            cells.append({
                "cell_id": f"RG05-{cid:03d}",
                "family": "B",
                "family_name": "Sequential Direction Pattern",
                "construction": construction,
                "consecutive_threshold": threshold,
                "asset": asset,
                "label_horizon_hours": horizon,
                "signal_definition": {
                    "formula": ("run_length_up[t] = count of consecutive 1H returns > 0 ending at bar t; "
                                "run_length_down[t] = count of consecutive 1H returns < 0 ending at bar t"),
                    "long_condition": f"run_length_up[t] >= {threshold}",
                    "short_condition": f"run_length_down[t] >= {threshold}",
                    "flat_condition": "neither threshold met",
                    "zero_return_behavior": "breaks run (count resets to 0)",
                    "lookahead": "NONE — uses only closed 1H bar returns",
                    "not_momentum": "run_length counts PATH direction bars; momentum uses NET cumulative change; "
                                    "these diverge when intermediate bars have mixed signs (proven by simulation)",
                },
                "information_dimension": "sequential direction path (run length)",
                "not_equivalent_to": [
                    "momentum (uses cumulative net change, not per-bar direction count)",
                    "RSI (uses up/down magnitude classification, not consecutive direction)",
                ],
            })

# --- Provenance / fingerprint ------------------------------------------------

canonical = json.dumps(cells, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
prereg_fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

artifact = {
    "kind": "rg05_preregistration",
    "version": PREREG_VERSION,
    "gate_id": GATE_ID,
    "created_at_utc": datetime.now(timezone.utc).isoformat(),
    "status": "FROZEN",
    "total_cells": len(cells),
    "preregistration_fingerprint": prereg_fingerprint,
    "fingerprint_target": "canonical JSON of sorted cells array",
    "research_unit": {
        "assets": list(ASSETS),
        "timeframe": "1H",
        "data_source": "Binance USDT-M Futures 1H OHLCV",
        "data_files": {
            "SOL": "data/production_alpha/sol_usdt/raw/klines_1h.csv",
            "BTC": "data/experiment1b_research/raw/BTCUSDT-1h.csv",
            "ETH": "data/experiment1b_research/raw/ETHUSDT-1h.csv",
        },
        "rolling_basis": "30D (720 × 1h bars)",
    },
    "evaluation_contract": {
        "cost_rt_bps": 14,
        "oos_start": "2026-01-01T00:00:00Z",
        "oos_end": "data_end (2026-08-16)",
        "sampling": "non-overlap (every H-th bar)",
        "ci_method": "mean ± 1.96 × SE (normal approximation)",
        "certification_threshold": "ci_low_bps >= 22.0 AND n >= 50",
        "certification_authority": "application.research_certification.evaluate_certification",
    },
    "multiplicity": {
        "method": "Holm step-down",
        "scope": "Research-Unit-wise",
        "alpha": 0.05,
        "family": "all 36 cells = one correction family",
        "implementation": "application.multiplicity_governance.holm_step_down",
    },
    "primitive_definitions": {
        "A_range_position": {
            "information_source": "intrabar high/low/close range location",
            "why_new": "156 closed cells all used close-to-close returns or close-based indicators; "
                       "none used the RELATIVE POSITION of close within the high/low range",
            "economic_hypothesis": "price near range extremes tends to revert",
            "canonical_primitives": ["close", "high", "low"],
        },
        "B_sequential_direction": {
            "information_source": "consecutive direction of 1H returns (run length)",
            "why_new": "156 closed cells used cumulative net change (momentum); "
                       "sequential uses per-bar direction count (path information); "
                       "these diverge when intermediate returns have mixed signs",
            "economic_hypothesis": "after N consecutive same-direction bars, short-term continuation or exhaustion",
            "canonical_primitives": ["1H returns sequence"],
        },
    },
    "exclusion_rules": {
        "zero_range": "signal = 0 when rolling high == rolling low (undefined range)",
        "insufficient_lookback": "signal = 0 for first N-1 bars (insufficient rolling window)",
        "missing_data": "signal = 0 when required data missing (fail-closed)",
    },
    "closed_space_declaration": {
        "total_previously_evaluated": 156,
        "this_round_cells": 36,
        "overlap_with_closed": "NONE (all 36 cells use information dimensions not present in any closed cell)",
        "closed_cells_not_reopened": 156,
    },
    "cells": cells,
}

out_path = OUT / "preregistration_v1.json"
out_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Preregistration written: {out_path}")
print(f"Cells: {len(cells)}")
print(f"Fingerprint: {prereg_fingerprint}")
print(f"Total cell count: {len(cells)}")
