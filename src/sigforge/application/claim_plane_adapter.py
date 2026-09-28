"""VS-02C minimal adapter: run-owned evidence -> existing claim plane.

Reuses untouched: ``load_claim_evidence``/``evaluate_claim`` (claim plane),
``EvaluationLedger`` (storage), ``build_qualification_result`` (qualifier).
New here: run-scoped ledger assembly, ClaimSubmission binding, verdict
persistence, and claim->qualification wiring. No threshold, semantic,
identity or namespace changes. No legacy trade/serve/workflow imports.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.alpha.claim_evidence import ClaimSubmission
from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
from sigforge.layer7_evolution.ledger import EvaluationLedger

CLAIM_ADAPTER_VERSION = "vs02c-claim-adapter-v1"
UNIVERSE_VERSION = "binance_spot_v1"
FACTOR_ID = "ma-crossover-h03"


class ClaimAdapterError(RuntimeError):
    """Claim-plane wiring failed fail-closed (no verdict fabricated)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def assemble_run_ledger(*, run_root: Path, manifest: dict[str, Any],
                        evidence_record: dict[str, Any]) -> Path:
    """Write run-owned validation rows to a RUN-SCOPED ledger DB."""
    claim_dir = run_root / "claim"
    db_path = claim_dir / "evaluation.db"
    if db_path.is_file():
        db_path.unlink()
    ledger = EvaluationLedger(db_path)
    trace_id = str(evidence_record.get("_evidence_trace_id") or "")
    if not trace_id:
        raise ClaimAdapterError("CLAIM_TRACE_MISSING")
    payload = {
        "hypothesis_id": manifest["hypothesis"]["id"],
        "measurement_source": "measured",
        "sample_n": manifest["sample_n"],
        "factor_id": FACTOR_ID,
        "window_returns": evidence_record.get("window_returns"),
        "window_returns_source": evidence_record.get("window_returns_source"),
        "evidence_type": evidence_record.get("evidence_type"),
        "dataset_ref": manifest["dataset_ref"],
        "research_run_id": manifest["research_run_id"],
        "net_edge_bps": manifest["net_edge_bps"],
        "horizon": evidence_record.get("horizon"),
    }
    ledger.append(
        trace_id=trace_id,
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload=payload,
    )
    measurement = {
        "kind": "vs02c-claim-measurement-v1",
        "trace_id": trace_id,
        "ledger_db": db_path.name,
        "rows": ledger.count("alpha_validation"),
        "produced_at_utc": _utc_now(),
    }
    _write_json(claim_dir / "measurement.json", measurement)
    return db_path


PANEL_FACTOR_ID = "ma-crossover-h03"
PANEL_METHOD = "ma-spread-panel-v1"


async def fetch_panel_bars(*, symbols, timeframe="4h", limit=250, source=None):
    from sigforge.layer1_data.models import DataKind, DataQuery
    from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
    src = source or CcxtOHLCVSource(testnet=False, default_type="spot")
    out = {}
    for symbol in symbols:
        bars = await src.fetch(DataQuery(symbol=symbol, kind=DataKind.OHLCV,
                                       timeframe=timeframe, limit=limit))
        if not bars:
            raise ClaimAdapterError("CLAIM_PANEL_FETCH_EMPTY:" + str(symbol))
        out[symbol] = bars
    return out


def assemble_claim_panel(*, symbols_bars, panel_db, factor_id=PANEL_FACTOR_ID,
                         ma_fast=20, ma_slow=50):
    import sqlite3
    from datetime import datetime, timezone
    panel_db = Path(panel_db)
    if panel_db.is_file():
        panel_db.unlink()
    panel_db.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with sqlite3.connect(str(panel_db)) as conn:
        conn.execute(
            "CREATE TABLE factor_values (symbol TEXT, ts TEXT, factor_id TEXT, value REAL)"
        )
        for symbol, bars in symbols_bars.items():
            closes = [float(b["close"]) for b in bars]
            for i in range(ma_slow, len(closes)):
                fast = sum(closes[i - ma_fast + 1:i + 1]) / ma_fast
                slow = sum(closes[i - ma_slow + 1:i + 1]) / ma_slow
                if slow == 0:
                    continue
                ts = datetime.fromtimestamp(int(bars[i]["timestamp"]) / 1000,
                                          tz=timezone.utc).isoformat()
                conn.execute(
                    "INSERT INTO factor_values VALUES (?, ?, ?, ?)",
                    (symbol, ts, factor_id, (fast - slow) / slow))
                rows += 1
        conn.commit()
    if not rows:
        raise ClaimAdapterError("CLAIM_PANEL_EMPTY")
    return panel_db


def read_universe_fingerprint(*, universe_version: str = UNIVERSE_VERSION) -> str:
    """Read-only reference to the existing universe contract (never minted)."""
    path = Path("data") / "universe" / f"{universe_version}.json"
    if not path.is_file():
        raise ClaimAdapterError("CLAIM_UNIVERSE_MISSING")
    try:
        contract = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ClaimAdapterError("CLAIM_UNIVERSE_UNREADABLE") from exc
    fingerprint = str(contract.get("fingerprint") or "")
    if not fingerprint:
        raise ClaimAdapterError("CLAIM_UNIVERSE_FINGERPRINT_MISSING")
    return fingerprint


def assemble_run_panel(*, run_root: Path, bars: list[dict[str, Any]]) -> Path:
    """Run-owned 4h-schema panel DB with REAL single-symbol content.

    One symbol cannot satisfy the plane's 10-symbol panel rule; the resulting
    INSUFFICIENT is a real evaluation of real content, not a missing file.
    """
    db_path = run_root / "claim" / "panel.db"
    if db_path.is_file():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE factor_values (symbol TEXT, ts TEXT, factor_id TEXT, value REAL)"
        )
        for bar in bars:
            ts = datetime.fromtimestamp(int(bar["timestamp"]) / 1000, tz=timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO factor_values VALUES (?, ?, ?, ?)",
                ("BTC/USDT", ts, FACTOR_ID, float(bar["close"])),
            )
        conn.commit()
    return db_path


def build_submission(*, run_root: Path, manifest: dict[str, Any],
                     dataset_manifest: dict[str, Any], panel_db: Path,
                     universe_fingerprint: str,
                     cycle_db=None) -> ClaimSubmission:
    first_ms = int(dataset_manifest["first_ts_ms"])
    last_ms = int(dataset_manifest["last_ts_ms"])
    cutoff = datetime.fromtimestamp(first_ms / 1000, tz=timezone.utc).date().isoformat()
    window_end = datetime.fromtimestamp(last_ms / 1000, tz=timezone.utc).date().isoformat()
    submission = ClaimSubmission(
        hypothesis_id=manifest["hypothesis"]["id"],
        claim_type="all",
        data_cutoff=cutoff,
        window_end=window_end,
        universe_version=UNIVERSE_VERSION,
        fingerprint=universe_fingerprint,
        panel_db=str(panel_db),
        window_days=210,
        seed=0,
        cycle_db=(str(cycle_db) if cycle_db else ""),
    )
    _write_json(run_root / "claim" / "submission.json", {
        "hypothesis_id": submission.hypothesis_id,
        "claim_type": submission.claim_type,
        "data_cutoff": submission.data_cutoff,
        "window_end": submission.window_end,
        "universe_version": submission.universe_version,
        "fingerprint": submission.fingerprint,
        "panel_db": submission.panel_db,
        "window_days": submission.window_days,
        "seed": submission.seed,
        "research_run_id": manifest["research_run_id"],
        "dataset_ref": manifest["dataset_ref"],
    })
    return submission


def run_claim(*, run_root: Path, manifest: dict[str, Any],
              evidence_record: dict[str, Any], bars: list[dict[str, Any]],
              falsifiable_ic_range: tuple[float, float],
              expected_direction: str = "long",
              panel_db=None, cycle_db=None,
              lifecycle_db=None, record: bool = True) -> dict[str, Any]:
    """Execute the existing claim plane on run-owned inputs; persist verdict."""
    dataset_manifest = _read_json(run_root / "dataset" / "dataset_manifest.json")
    assemble_run_ledger(run_root=run_root, manifest=manifest, evidence_record=evidence_record)
    if panel_db is None:
        panel_db = assemble_run_panel(run_root=run_root, bars=bars)
    universe_fingerprint = read_universe_fingerprint()
    submission = build_submission(
        run_root=run_root, manifest=manifest, dataset_manifest=dataset_manifest,
        panel_db=panel_db, universe_fingerprint=universe_fingerprint,
        cycle_db=cycle_db,
    )
    ledger = EvaluationLedger(run_root / "claim" / "evaluation.db")
    submissions_dir = run_root / "claim" / "submissions"
    try:
        verdict = evaluate_claim(
            submission, ledger,
            expected_direction=expected_direction,
            falsifiable_ic_range=falsifiable_ic_range,
            effective_regime="all",
            lifecycle_db=lifecycle_db,
            submissions_dir=submissions_dir,
            record=record,
        )
    except Exception as exc:  # noqa: BLE001 - plane failure is fail-closed
        raise ClaimAdapterError(f"CLAIM_EVALUATION_FAILED:{exc}") from exc
    _write_json(run_root / "claim" / "verdict.json", verdict.to_dict())
    return {"verdict": verdict, "submission": submission}


def claim_to_qualification(*, run_root: Path, manifest: dict[str, Any],
                           verdict, evidence_identity_fp: str,
                           lock_sha: str, producer_identity: str) -> Any:
    """Feed a REAL verdict through the existing qualification producer."""
    from sigforge.application.qualification_result_producer import (
        build_qualification_result,
    )

    criterion_dir = run_root / "criterion"
    entries = {}
    for name in ("oos", "robustness", "replication", "multiplicity"):
        path = criterion_dir / f"{name}.json"
        entries[name] = (str(path), hashlib.sha256(path.read_bytes()).hexdigest())
    verdict_fp = _sha256_text(json.dumps(verdict.to_dict(), sort_keys=True))
    result = build_qualification_result(
        research_unit_ref=manifest["research_unit_ref"],
        research_unit_identity_sha256=_sha256_text("H03-direct-no-unit"),
        research_unit_lock_sha256=lock_sha,
        hypothesis_ref=manifest["hypothesis"]["id"],
        evaluation_contract_ref=_sha256_text("vs02b-run-evaluation-contract"),
        claim_verdict_fingerprint=verdict_fp,
        claim_status=verdict.status,
        criterion_artifacts=entries,
        evidence_refs={"measured": evidence_identity_fp},
        producer_identity=producer_identity,
        produced_at_utc=_utc_now(),
    )
    if result is None:
        raise ClaimAdapterError("CLAIM_QUALIFICATION_INVALID")
    _write_json(run_root / "claim" / "qualification.json",
                json.loads(result.model_dump_json()))
    return result
