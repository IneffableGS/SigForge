"""Restart/recovery dry-run evidence (TEST_VERIFIED, not live).

Simulates a restart against a fresh OMS instance: seeds one recorded fill,
reconciles OMS position vs venue position (PositionSync), runs the mandatory
startup truth path (ExecutionTruthStartup), and writes machine-readable
evidence. No live account is touched; LIVE restart drills remain
REQUIRES_SANCTIONED_LIVE_EXECUTION.
"""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT / "src"))

from sigforge.contracts.trading_context import TradingMode  # noqa: E402
from sigforge.layer5_execution.exchange.fake import FakeExchange  # noqa: E402
from sigforge.layer5_execution.oms import OrderManagementSystem  # noqa: E402
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery  # noqa: E402
from sigforge.layer5_execution.recovery.position_sync import PositionSync  # noqa: E402
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup  # noqa: E402
from sigforge.persistence.repository import Repository  # noqa: E402


def run_dry_recovery_evidence(*, root: Path, out: Path) -> dict:
    repo = Repository(root / "ledger.db")
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("65183.5")})
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    # Seed one recorded fill (position exists after "restart").
    oms.record_fill(
        fill_id="restart-dry-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.5"),
        price=Decimal("65183.5"),
        intent_type="open_long",
        trace_id="restart-dry",
    )
    oms.recompute_position("BTC/USDT")
    ex.set_position_size("BTC/USDT", Decimal("0.5"))

    psync = PositionSync(oms, recovery_v0=True, mode="paper")
    sync = psync.sync(
        "BTC/USDT",
        venue_size=ex.fetch_position_size("BTC/USDT"),
        mode=TradingMode.PAPER,
    )
    frec = FillRecovery(oms, ex, recovery_v0=False)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=psync,
        fill_recovery=frec,
        mode="paper",
        immutable_fills_enabled=True,
    )
    st = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    ok = bool(
        sync.matched
        and st.truth_verified
        and not st.opens_blocked
        and st.error is None
    )
    evidence = {
        "module": "restart_recovery_evidence",
        "mode": "dry_run_test_verified",
        "verdict": "PASS" if ok else "FAIL",
        "reconciliation_zero": bool(sync.matched),
        "truth_verified": bool(st.truth_verified),
        "opens_blocked": bool(st.opens_blocked),
        "recovery_state": str(st.recovery_state),
        "note": "TEST_VERIFIED dry-run only; LIVE restart drill remains REQUIRES_SANCTIONED_LIVE_EXECUTION",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="data/restart_recovery_dryrun")
    parser.add_argument("--out", default="docs/audits/2026-08-30-restart-recovery-evidence/evidence.json")
    args = parser.parse_args()
    evidence = run_dry_recovery_evidence(root=Path(args.root), out=Path(args.out))
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
