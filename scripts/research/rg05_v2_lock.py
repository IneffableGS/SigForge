"""Create the RG-05 v2 Research Unit LOCK (canonical derivation).

Consumes the Human Authorization for DEC-RESEARCH-ALPHA-2026-09-17
(RG-05 v2 Sequential-Only Research Start = AUTHORIZED) by creating the
Research Unit LOCK *before* research execution, in the order required by the
authorization:

    preregistration v2 FROZEN -> Human start authorization -> LOCK -> execution

The LOCK binds to (a) the exact preregistration v2 fingerprint, (b) the exact
Research Unit (SOL + BTC + ETH, 1H), and (c) the exact 18-cell grid identity.
``identity_sha256`` and ``lock_sha256`` are derived with the canonical
serialization rules of ``docs/governance/2026-09-research-unit-artifact-schema-v1.md``
(UTF-8, ``sort_keys=True``, ``separators=(",", ":")``, ``ensure_ascii=False``,
SHA-256, self-excluding for ``lock_sha256``).

This script is research governance only: it never touches the execution spine,
production configuration, thresholds or the Frozen Zone.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RG05 = ROOT / "docs" / "research" / "rg-05"
PREREG_PATH = RG05 / "preregistration_v2.json"
LOCK_PATH = RG05 / "research_unit_lock.json"

GATE_ID = "DEC-RESEARCH-ALPHA-2026-09-17"
PREREG_VERSION = "rg05-prereg-v2"
EXPECTED_FINGERPRINT = (
    "81f0f9dda88235582e7a47732d0c224721fa5e65cef566258e08945f5e05704c"
)
EXPECTED_CELLS = 18


def canonical(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    artifact = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    cells = artifact["cells"]
    fingerprint = sha256_hex(canonical(cells))

    # Fail closed on any preregistration identity mismatch.
    checks = {
        "kind": artifact["kind"] == "rg05_preregistration_v2",
        "version": artifact["version"] == PREREG_VERSION,
        "status": artifact["status"] == "FROZEN",
        "gate_id": artifact["gate_id"] == GATE_ID,
        "total_cells": artifact["total_cells"] == EXPECTED_CELLS == len(cells),
        "fingerprint_declared": artifact["preregistration_fingerprint"]
        == EXPECTED_FINGERPRINT,
        "fingerprint_recomputed": fingerprint == EXPECTED_FINGERPRINT,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        print(f"BLOCKED: preregistration verification failed: {failed}")
        return 2

    thresholds = sorted({c["sequential_threshold"] for c in cells})
    assets = sorted({c["asset"] for c in cells})
    horizons = sorted({c["label_horizon_hours"] for c in cells})
    grid = {
        "sequential_thresholds": thresholds,
        "assets": assets,
        "label_horizons_hours": horizons,
        "cell_count": len(cells),
    }
    expected_grid = {
        "sequential_thresholds": [3, 5],
        "assets": ["BTC", "ETH", "SOL"],
        "label_horizons_hours": [6, 12, 24],
        "cell_count": 18,
    }
    if grid != expected_grid:
        print(f"BLOCKED: 18-cell grid mismatch: {grid}")
        return 2

    # Tier 2 identity fields frozen at LOCK.
    identity_payload = {
        "hypothesis_family_id": "RG-05-B-SEQUENTIAL-DIRECTION",
        "research_unit_id": "RG-05-SEQDIR-SOL-BTC-ETH",
        "strategy_logic_fingerprint": EXPECTED_FINGERPRINT,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
    }
    identity_sha256 = sha256_hex(canonical(identity_payload))

    lock = {
        "kind": "research_unit_lock",
        "schema_version": "ru-lock-v1",
        "research_unit_id": identity_payload["research_unit_id"],
        "gate_id": GATE_ID,
        "prereg_version": PREREG_VERSION,
        "preregistration_fingerprint": EXPECTED_FINGERPRINT,
        "hypothesis_family_id": identity_payload["hypothesis_family_id"],
        "factor_family_ids": ["SEQUENTIAL_DIRECTION"],
        "strategy_logic_fingerprint": EXPECTED_FINGERPRINT,
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
        "research_unit": {
            "assets": ["SOL", "BTC", "ETH"],
            "timeframe": "1H",
            "data_source": "Binance USDT-M Futures 1H OHLCV",
            "rolling_basis": "30D (720 x 1h bars)",
            "research_unit_scope": "single unit (SOL + BTC + ETH), asset = attempt dimension",
        },
        "grid": grid,
        "dataset_refs": [
            {
                "asset": "SOL",
                "path": "data/production_alpha/sol_usdt/raw/klines_1h.csv",
                "evidence_role": "ALPHA_EVIDENCE",
                "rows": 51892,
                "first_bar_utc": "2020-09-14T07:00:00Z",
                "last_bar_utc": "2026-08-16T10:00:00Z",
                "funding_path": "data/production_alpha/sol_usdt/raw/funding.csv",
            },
            {
                "asset": "BTC",
                "path": "data/experiment1b_research/raw/BTCUSDT-1h.csv",
                "evidence_role": "ALPHA_EVIDENCE",
                "rows": 52000,
                "first_bar_utc": "2020-09-14T07:00:00Z",
                "last_bar_utc": "2026-08-20T22:00:00Z",
                "funding_path": "data/experiment1b_research/raw/BTCUSDT-funding.csv",
            },
            {
                "asset": "ETH",
                "path": "data/experiment1b_research/raw/ETHUSDT-1h.csv",
                "evidence_role": "ALPHA_EVIDENCE",
                "rows": 52000,
                "first_bar_utc": "2020-09-14T07:00:00Z",
                "last_bar_utc": "2026-08-20T22:00:00Z",
                "funding_path": "data/experiment1b_research/raw/ETHUSDT-funding.csv",
            },
        ],
        "dataset_fingerprint": sha256_hex(
            canonical(
                {
                    "assets": ["SOL", "BTC", "ETH"],
                    "timeframe": "1H",
                    "bar_windows": {
                        "SOL": ["2020-09-14T07:00:00Z", "2026-08-16T10:00:00Z"],
                        "BTC": ["2020-09-14T07:00:00Z", "2026-08-20T22:00:00Z"],
                        "ETH": ["2020-09-14T07:00:00Z", "2026-08-20T22:00:00Z"],
                    },
                }
            )
        ),
        "evaluation_contract": {
            "cost_rt_bps": 14,
            "cost_composition": "fee 5 bps/side + slippage 2 bps/side + realized funding",
            "oos_start": "2026-01-01T00:00:00Z",
            "oos_end": "data_end",
            "sampling": "non-overlap (every H-th bar)",
            "ci_method": "mean +/- 1.96 x SE (normal approximation)",
            "qualification_threshold": "ci_low_bps >= 22.0 AND n >= 50 AND net > 0",
        },
        "identity_sha256": identity_sha256,
        "locked_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_cells": EXPECTED_CELLS,
        "lock_state": "LOCKED",
        "status": "LOCKED",
    }
    lock["lock_sha256"] = sha256_hex(
        canonical({k: v for k, v in lock.items() if k != "lock_sha256"})
    )

    previous = json.loads(LOCK_PATH.read_text(encoding="utf-8")) if LOCK_PATH.exists() else {}
    payload = dict(lock)
    if previous:
        payload["supersedes"] = {
            "reason": (
                "pre-authorization placeholder lacked preregistration binding; "
                "identity_sha256/lock_sha256 were not derivable from any canonical "
                "payload. Replaced by the canonical first LOCK for RG-05 v2."
            ),
            "previous_identity_sha256": previous.get("identity_sha256", ""),
            "previous_lock_sha256": previous.get("lock_sha256", ""),
            "previous_locked_at_utc": previous.get("locked_at_utc", ""),
        }
        payload["lock_sha256"] = sha256_hex(
            canonical({k: v for k, v in payload.items() if k != "lock_sha256"})
        )

    LOCK_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Preregistration verified:")
    print(f"  fingerprint      : {fingerprint}")
    print(f"  cells            : {len(cells)} {grid}")
    print("LOCK written:")
    print(f"  path             : {LOCK_PATH}")
    print(f"  identity_sha256  : {payload['identity_sha256']}")
    print(f"  lock_sha256      : {payload['lock_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
