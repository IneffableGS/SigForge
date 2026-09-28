"""Slice A — Canonical Research Entry (RESEARCH-CANONICAL-ORCHESTRATION).

Single canonical route: ResearchIntent -> dataset -> ReplayManifest ->
ResearchRun. Delegates to existing producers only (CcxtOHLCVSource,
build_dataset_identity, ReplayManifest, HypothesisMappingStore,
build_research_run, ResearchRunStore); implements no domain logic.

Admission boundary (Slice B): this entry uses the non-canonical builder
(no L2 admission object exists yet). The result is explicitly flagged
``admission = NOT_BOUND``; no admission object is fabricated, and the
canonical admission entry remains for Slice B.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    build_research_run,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.contracts.dataset_identity import normalize_dataset_path
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.l1_replay_manifest import ReplayManifest
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

ENTRY_VERSION = "slice-a-canonical-entry-v1"
ADMISSION_STATUS = "NOT_BOUND (Slice B)"
NO_UNIT_LOCK_KIND = "vs02b-no-unit-lock-declaration-v1"


class CanonicalResearchEntryError(RuntimeError):
    """Canonical research entry failed fail-closed (no partial run)."""


@dataclass(frozen=True)
class ResearchIntent:
    """Explicit research intent (no global state, no fallback)."""

    hypothesis_id: str
    symbol: str
    timeframe: str
    bars: int
    run_root: Path | str
    producer_identity: str = "slice-a-canonical-entry-v1"
    research_unit_ref: str = "H03-direct-no-unit"


@dataclass(frozen=True)
class CanonicalEntryResult:
    run: Any
    sequence: Any
    dataset_identity: Any
    hypothesis_identity: Any
    manifest: ReplayManifest
    dataset_ref: str
    bars: list[dict[str, Any]]
    lock_sha: str
    admission: str
    persisted_path: str
    run_root: Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_text(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _ms_to_iso(ms: int) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()


def _validate_intent(intent: ResearchIntent) -> None:
    if not isinstance(intent, ResearchIntent):
        raise CanonicalResearchEntryError("RESEARCH_INTENT_INVALID")
    hypothesis = HypothesisRegistry().get(intent.hypothesis_id)
    if hypothesis is None:
        raise CanonicalResearchEntryError(
            f"RESEARCH_HYPOTHESIS_UNKNOWN:{intent.hypothesis_id}"
        )
    if not intent.symbol or "/" not in intent.symbol:
        raise CanonicalResearchEntryError("RESEARCH_SYMBOL_INVALID")
    if intent.timeframe not in ("1h", "4h", "1d"):
        raise CanonicalResearchEntryError("RESEARCH_TIMEFRAME_INVALID")
    if not isinstance(intent.bars, int) or isinstance(intent.bars, bool):
        raise CanonicalResearchEntryError("RESEARCH_BARS_INVALID")
    if intent.bars < 60 or intent.bars > 1000:
        raise CanonicalResearchEntryError("RESEARCH_BARS_OUT_OF_RANGE")


async def fetch_bars(intent: ResearchIntent, *, source: Any | None = None) -> list[dict[str, Any]]:
    """Fetch REAL public klines (read-only, no auth, no orders)."""
    from sigforge.layer1_data.models import DataKind, DataQuery
    from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource

    src = source or CcxtOHLCVSource(testnet=False, default_type="spot")
    bars = await src.fetch(
        DataQuery(symbol=intent.symbol, kind=DataKind.OHLCV,
                  timeframe=intent.timeframe, limit=intent.bars)
    )
    if not bars:
        raise CanonicalResearchEntryError("RESEARCH_FETCH_EMPTY")
    return bars


def persist_dataset(bars: list[dict[str, Any]], *, run_root: Path,
                    intent: ResearchIntent) -> dict[str, Any]:
    if not bars:
        raise CanonicalResearchEntryError("RESEARCH_DATASET_EMPTY")
    dataset_dir = run_root / "dataset"
    bars_path = dataset_dir / "bars.jsonl"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    with bars_path.open("w", encoding="utf-8") as handle:
        for bar in bars:
            handle.write(json.dumps(bar, sort_keys=True) + "\n")
    first_ts = int(bars[0]["timestamp"])
    last_ts = int(bars[-1]["timestamp"])
    dataset_ref = (
        f"binance-spot-{intent.symbol.replace('/', '').lower()}"
        f"-{intent.timeframe}-{first_ts}-{last_ts}"
    )
    manifest = {
        "kind": "slice-a-dataset-manifest-v1",
        "dataset_ref": dataset_ref,
        "symbol": intent.symbol,
        "timeframe": intent.timeframe,
        "bars": len(bars),
        "first_ts_ms": first_ts,
        "last_ts_ms": last_ts,
        "source": "ccxt_ohlcv",
        "venue": "binance_spot_public",
        "auth": "none-public-klines",
        "bars_path": bars_path.name,
    }
    _write_json(dataset_dir / "dataset_manifest.json", manifest)
    return {"dataset_ref": dataset_ref, "bars_path": bars_path, "manifest": manifest}


def _no_unit_lock_declaration(*, run_ref: str, hypothesis_id: str) -> dict[str, Any]:
    return {
        "kind": NO_UNIT_LOCK_KIND,
        "statement": (
            "No research-unit LOCK exists for this direct registry-hypothesis "
            "run. The sha256 of THIS document is carried in lock_sha256 fields "
            "for mechanical identity completeness only and MUST NOT be "
            "interpreted as a unit LOCK or admission."
        ),
        "run_ref": run_ref,
        "hypothesis_id": hypothesis_id,
    }


def build_entry_run(*, dataset: dict[str, Any], run_root: Path,
                    intent: ResearchIntent) -> dict[str, Any]:
    """Dataset -> identity -> replay -> mapping -> ResearchRun (existing producers)."""
    from sigforge.application.dataset_manifest import build_dataset_identity

    lock_doc = _no_unit_lock_declaration(
        run_ref=intent.research_unit_ref, hypothesis_id=intent.hypothesis_id
    )
    lock_path = _write_json(run_root / "no_unit_lock.json", lock_doc)
    lock_sha = _sha256_file(lock_path)
    dataset_identity = build_dataset_identity(
        dataset_ref=dataset["dataset_ref"],
        files=[dataset["bars_path"].name],
        lock_sha256=lock_sha,
        root=dataset["bars_path"].parent,
        dataset_window={
            "first": _ms_to_iso(dataset["manifest"]["first_ts_ms"]),
            "last": _ms_to_iso(dataset["manifest"]["last_ts_ms"]),
        },
        rows=dataset["manifest"]["bars"],
    )
    manifest = ReplayManifest(
        replay_ref=f"{dataset['dataset_ref']}-replay",
        dataset_ref=dataset["dataset_ref"],
        dataset_byte_identity=dataset_identity.dataset_sha256,
        dataset_logical_identity=dataset_identity.dataset_identity_fingerprint,
        provider_id="ccxt-binance-spot-public",
        normalization_version="none-raw-klines-v1",
        clock_semantics="venue-ms-utc",
        replay_source=(normalize_dataset_path(
            dataset["bars_path"].relative_to(run_root).as_posix()),),
        produced_at_utc=_utc_now(),
        producer_identity=intent.producer_identity,
    )
    mapping_store = HypothesisMappingStore.from_root(run_root / "registry")
    mapping_store.register(HypothesisMappingRecord(
        research_unit_ref=intent.research_unit_ref,
        lock_sha256=lock_sha,
        research_hypothesis_ref=intent.hypothesis_id,
        production_hypothesis_id="no-production-counterpart",
        effective_version=ENTRY_VERSION,
        status="ACTIVE",
        created_by=intent.producer_identity,
        created_at_utc=_utc_now(),
    ))
    request = ResearchRunRequest(
        run_kind="HISTORICAL_REMEASUREMENT",
        research_unit_ref=intent.research_unit_ref,
        lock_sha256=lock_sha,
        dataset_ref=dataset["dataset_ref"],
        dataset_files=(dataset["bars_path"].name,),
        research_hypothesis_ref=intent.hypothesis_id,
        production_hypothesis_id="no-production-counterpart",
        fills=(),
        legs=(),
        dataset_window={
            "first": _ms_to_iso(dataset["manifest"]["first_ts_ms"]),
            "last": _ms_to_iso(dataset["manifest"]["last_ts_ms"]),
        },
        rows=dataset["manifest"]["bars"],
        produced_at_utc=_utc_now(),
        producer_identity=intent.producer_identity,
    )
    run_store = ResearchRunStore.from_root(run_root / "research_runs")
    try:
        result = build_research_run(
            request, mapping_store=mapping_store,
            dataset_root=dataset["bars_path"].parent, run_store=run_store,
        )
    except Exception as exc:  # noqa: BLE001 - fail-closed, no partial run
        raise CanonicalResearchEntryError(f"ENTRY_RUN_BUILD_FAILED:{exc}") from exc
    if result.run is None:
        raise CanonicalResearchEntryError("ENTRY_RUN_EMPTY")
    _write_json(run_root / "replay_manifest.json",
                json.loads(manifest.model_dump_json()))
    return {
        "run": result.run, "sequence": result.sequence,
        "dataset_identity": result.dataset_identity,
        "hypothesis_identity": result.hypothesis_identity,
        "lock_sha": lock_sha, "manifest": manifest,
        "persisted_path": str(result.persisted_path) if result.persisted_path else "",
    }


async def canonical_research_entry(intent: ResearchIntent, *,
                                   source: Any | None = None) -> CanonicalEntryResult:
    """Assemble -> validate -> bind -> delegate (no domain logic here)."""
    _validate_intent(intent)
    run_root = Path(intent.run_root)
    bars = await fetch_bars(intent, source=source)
    dataset = persist_dataset(bars, run_root=run_root, intent=intent)
    built = build_entry_run(dataset=dataset, run_root=run_root, intent=intent)
    return CanonicalEntryResult(
        run=built["run"], sequence=built["sequence"],
        dataset_identity=built["dataset_identity"],
        hypothesis_identity=built["hypothesis_identity"],
        manifest=built["manifest"], dataset_ref=dataset["dataset_ref"],
        bars=bars, lock_sha=built["lock_sha"], admission=ADMISSION_STATUS,
        persisted_path=built["persisted_path"], run_root=run_root,
    )

