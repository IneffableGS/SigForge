"""Slice A — Canonical Research Entry (RESEARCH-CANONICAL-ORCHESTRATION).

Single canonical route: ResearchIntent -> dataset -> ReplayManifest ->
ResearchRun. Delegates to existing producers only (CcxtOHLCVSource,
build_dataset_identity, ReplayManifest, HypothesisMappingStore,
build_research_run, ResearchRunStore); implements no domain logic.

Admission is resolved and validated through the existing data layer
``ResearchDataAdmission`` contract before the canonical ResearchRun is stored.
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
    build_canonical_research_run,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.research_eligibility import produce_admission
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_data_requirement import ResearchRequirement
from sigforge.contracts.dataset_identity import normalize_dataset_path
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.replay_manifest import ReplayManifest
from sigforge.application.research_market import (
    build_dataset_ref as _market_dataset_ref,
    provider_for as _market_provider,
    resolve_market as _resolve_market,
    venue_for as _market_venue,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

ENTRY_VERSION = "slice-a-canonical-entry-v1"
ADMISSION_STATUS = "NOT_BOUND (Slice B)"
DEFAULT_REQUIREMENTS_PATH = Path("config/research/requirements.jsonl")


class RequirementResolutionError(RuntimeError):
    """No canonical requirement resolves for this intent (fail-closed)."""


class AdmissionBindingError(RuntimeError):
    """Admission failed or run binding mismatched (fail-closed)."""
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
    admission_path: Path | str | None = None
    lock_path: Path | str | None = None
    caller_lock_sha256: str | None = None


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
    admission: Any
    requirement: ResearchRequirement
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




_TIMEFRAME_MS = {"1h": 3600000, "4h": 14400000, "1d": 86400000}


def _load_requirement_records(path: Path) -> list[dict]:
    if not path.is_file():
        raise RequirementResolutionError("REQUIREMENT_SOURCE_MISSING")
    try:
        import json as _json
        rows = [
            _json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except Exception as exc:
        raise RequirementResolutionError("REQUIREMENT_SOURCE_UNREADABLE") from exc
    return [row for row in rows if isinstance(row, dict)]


def resolve_research_requirement(
    intent: ResearchIntent,
    *,
    requirements_path: Path | str | None = None,
    requirement_id: str | None = None,
):
    """Resolve the single canonical ResearchRequirement for this intent.

    Unit LOCK requirements take precedence when a unit machine source exists
    (none registered: this branch misses by design, documented gap).
    Otherwise the registry-level record matching ``hypothesis_id`` is used
    (exact-one; zero or many fail closed). No default requirement ever.
    """
    _ = intent.research_unit_ref
    path = Path(requirements_path) if requirements_path is not None else DEFAULT_REQUIREMENTS_PATH
    rows = [
        row for row in _load_requirement_records(path)
        if row.get("kind") == "registry_research_requirement"
    ]
    if requirement_id is not None:
        # exact selection: the caller names the declaration it is bound to
        matches = [
            row
            for row in rows
            if (row.get("requirement") or {}).get("requirement_id") == requirement_id
        ]
        if not matches:
            raise RequirementResolutionError(
                f"REQUIREMENT_ID_NOT_FOUND:{requirement_id}"
            )
        if len(matches) > 1:
            raise RequirementResolutionError(
                f"REQUIREMENT_ID_AMBIGUOUS:{requirement_id}"
            )
        if matches[0].get("hypothesis_id") != intent.hypothesis_id:
            raise RequirementResolutionError("REQUIREMENT_HYPOTHESIS_MISMATCH")
    else:
        matches = [
            row
            for row in rows
            if row.get("hypothesis_id") == intent.hypothesis_id
        ]
        if not matches:
            raise RequirementResolutionError("REQUIREMENT_UNRESOLVED")
        if len(matches) > 1:
            raise RequirementResolutionError("REQUIREMENT_AMBIGUOUS")
    try:
        requirement = ResearchRequirement.model_validate(matches[0].get("requirement") or {})
    except Exception as exc:
        raise RequirementResolutionError("REQUIREMENT_MALFORMED") from exc
    if requirement.research_unit_ref != intent.research_unit_ref:
        raise RequirementResolutionError("REQUIREMENT_UNIT_MISMATCH")
    return requirement


def _audit_bars_ordering(bars: list[dict], *, step_ms: int) -> list[str]:
    problems: list[str] = []
    stamps = [int(bar["timestamp"]) for bar in bars]
    if len(set(stamps)) != len(stamps):
        problems.append("MONOTONICITY_VIOLATIONS:duplicate-ts")
    if any(later < earlier for earlier, later in zip(stamps, stamps[1:])):
        problems.append("MONOTONICITY_VIOLATIONS:non-monotonic")
    missing = sum(
        max(0, (later - earlier) // step_ms - 1)
        for earlier, later in zip(stamps, stamps[1:])
    )
    if missing:
        problems.append(f"GAP_ABOVE_THRESHOLD:{missing}-missing-intervals")
    return problems


def assemble_dataset_truth(
    *, intent: ResearchIntent, dataset: dict, bars: list[dict],
    dataset_identity, provider_id: str, replay_ref: str,
    closed_candle_policy: str | None = None,
) -> object:
    """Assemble DatasetTruth from real files (measurement, not semantics)."""
    from sigforge.application.dataset_manifest import verify_dataset_identity

    dataset_root = dataset["bars_path"].parent
    byte_ok, _ = verify_dataset_identity(dataset_identity, root=dataset_root)
    step_ms = _TIMEFRAME_MS[intent.timeframe]
    problems = _audit_bars_ordering(bars, step_ms=step_ms)
    state = build_day_state_record(
        dataset_ref=dataset["dataset_ref"],
        expected_symbols=[intent.symbol],
        present_symbols=[intent.symbol],
        observed_at_utc=_utc_now(),
        producer_identity=intent.producer_identity,
        manifest_present=True,
        manifest_verified=True,
        byte_verification=bool(byte_ok),
        coverage_report={"per_symbol": {intent.symbol: {"problems": problems}}},
    )
    first_ms = int(bars[0]["timestamp"])
    last_ms = int(bars[-1]["timestamp"])
    return DatasetTruth(
        dataset_ref=dataset["dataset_ref"],
        dataset_sha256=dataset_identity.dataset_sha256,
        dataset_identity_fingerprint=dataset_identity.dataset_identity_fingerprint,
        symbols=(intent.symbol,),
        window_start_utc=_ms_to_iso(first_ms),
        window_end_utc=_ms_to_iso(last_ms),
        clock_semantics="venue-ms-utc",
        provider_id=provider_id,
        acquisition_method="ccxt-public-ohlcv-fetch",
        acquisition_manifest_ref="dataset/dataset_manifest.json",
        replay_binding_ref=replay_ref,
        closed_candle_policy=closed_candle_policy,
        state_record=state,
    )




async def fetch_bars(
    intent: ResearchIntent,
    *,
    source: Any | None = None,
    market: Any | None = None,
) -> list[dict[str, Any]]:
    """Fetch REAL public klines (read-only, no auth, no orders)."""
    from sigforge.layer1_data.models import DataKind, DataQuery
    from sigforge.application.research_market import make_ohlcv_source

    if source is None and market is None:
        from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
        src = CcxtOHLCVSource(testnet=False, default_type="spot")
    elif source is None:
        src = make_ohlcv_source(market, testnet=False)
    else:
        src = source
        if market is not None:
            _resolve_market(market, source=src)
    bars = await src.fetch(
        DataQuery(symbol=intent.symbol, kind=DataKind.OHLCV,
                  timeframe=intent.timeframe, limit=intent.bars)
    )
    if not bars:
        raise CanonicalResearchEntryError("RESEARCH_FETCH_EMPTY")
    return bars


def persist_dataset(
    bars: list[dict[str, Any]],
    *,
    run_root: Path,
    intent: ResearchIntent,
    acquisition: dict[str, Any] | None = None,
    market: Any | None = None,
) -> dict[str, Any]:
    if not bars:
        raise CanonicalResearchEntryError("RESEARCH_DATASET_EMPTY")
    _dataset_market = _resolve_market(market, default="spot")
    dataset_dir = run_root / "dataset"
    bars_path = dataset_dir / "bars.jsonl"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    with bars_path.open("w", encoding="utf-8") as handle:
        for bar in bars:
            handle.write(json.dumps(bar, sort_keys=True) + "\n")
    first_ts = int(bars[0]["timestamp"])
    last_ts = int(bars[-1]["timestamp"])
    dataset_ref = _market_dataset_ref(
        market=_dataset_market,
        symbol=intent.symbol,
        timeframe=intent.timeframe,
        first_ts_ms=first_ts,
        last_ts_ms=last_ts,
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
        "venue": _market_venue(_dataset_market),
        "market": _dataset_market,
        "auth": "none-public-klines",
        "bars_path": bars_path.name,
    }
    if acquisition is not None:
        # HOW / WHEN / WHY acquisition evidence (never identity-bearing)
        manifest["acquisition"] = dict(acquisition)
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


def build_entry_run(
    *, dataset: dict[str, Any], run_root: Path,
    intent: ResearchIntent, bars: list[dict[str, Any]],
    provider_id: str, requirements_path: Path | str | None = None,
    market: Any | None = None,
    replay_provider_id: str | None = None,
    requirement_id: str | None = None,
    closed_candle_policy: str | None = None,
) -> dict[str, Any]:
    """Dataset -> identity -> replay -> mapping -> ResearchRun (existing producers)."""
    from sigforge.application.dataset_manifest import build_dataset_identity

    from sigforge.application.research_unit_binding import (
        bind_research_unit,
        is_legacy_unit_reference,
    )

    binding = None
    if not is_legacy_unit_reference(
        research_unit_ref=intent.research_unit_ref,
        admission_path=intent.admission_path,
        lock_path=intent.lock_path,
    ):
        # Real-unit path: verified LOCK truth only; caller SHA cross-checked.
        binding = bind_research_unit(
            research_unit_ref=intent.research_unit_ref,
            admission_path=intent.admission_path,
            lock_path=intent.lock_path,
            caller_lock_sha256=intent.caller_lock_sha256,
        )
        lock_sha = binding.lock_sha256
    else:
        # Legacy path (HD-4 compliant): historical placeholder preserved and
        # explicitly marked legacy; never presented as verified identity.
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
        provider_id=replay_provider_id or _market_provider(_resolve_market(market, default="spot")),
        normalization_version="none-raw-klines-v1",
        clock_semantics="venue-ms-utc",
        replay_source=(normalize_dataset_path(
            dataset["bars_path"].relative_to(run_root).as_posix()),),
        produced_at_utc=_utc_now(),
        producer_identity=intent.producer_identity,
    )
    manifest_path = _write_json(
        run_root / "replay_manifest.json", manifest.to_payload()
    )
    manifest = ReplayManifest.model_validate(
        json.loads(manifest_path.read_text(encoding="utf-8"))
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
    truth = assemble_dataset_truth(
        intent=intent, dataset=dataset, bars=bars,
        dataset_identity=dataset_identity, provider_id=provider_id,
        replay_ref=manifest.replay_ref,
        closed_candle_policy=closed_candle_policy,
    )
    requirement = resolve_research_requirement(
        intent, requirements_path=requirements_path, requirement_id=requirement_id
    )
    try:
        admission = produce_admission(
            truth=truth,
            requirement=requirement,
            produced_at_utc=_utc_now(),
            producer_identity=intent.producer_identity,
            replay_manifest_ref=manifest.replay_ref,
        )
    except Exception as exc:  # noqa: BLE001 - admission assembly is fail-closed
        raise AdmissionBindingError(f"ENTRY_ADMISSION_FAILED:{exc}") from exc
    if not admission.admitted:
        raise AdmissionBindingError(
            "ENTRY_ADMISSION_INELIGIBLE:"
            + ",".join(admission.verdict.reasons)
        )
    run_store = ResearchRunStore.from_root(run_root / "research_runs")
    try:
        result = build_canonical_research_run(
            request,
            admission=admission,
            mapping_store=mapping_store,
            requirement=requirement,
            replay_manifest=manifest,
            dataset_root=dataset["bars_path"].parent,
            run_store=run_store,
        )
    except Exception as exc:  # noqa: BLE001 - fail-closed, no partial run
        raise CanonicalResearchEntryError(f"ENTRY_RUN_BUILD_FAILED:{exc}") from exc
    if result.run is None:
        raise CanonicalResearchEntryError("ENTRY_RUN_EMPTY")
    if result.run.admission_dataset_ref != admission.dataset_ref:
        raise AdmissionBindingError("ENTRY_BINDING_DATASET_MISMATCH")
    if result.run.admission_requirement_id != admission.requirement_id:
        raise AdmissionBindingError("ENTRY_BINDING_REQUIREMENT_MISMATCH")
    if not result.run.has_admission_binding:
        raise AdmissionBindingError("ENTRY_BINDING_MISSING")
    return {
        "run": result.run, "sequence": result.sequence,
        "dataset_identity": result.dataset_identity,
        "hypothesis_identity": result.hypothesis_identity,
        "lock_sha": lock_sha, "manifest": manifest,
        "persisted_path": str(result.persisted_path) if result.persisted_path else "",
            "admission": admission,
        "requirement": requirement,
        "truth": truth,
    }


async def canonical_research_entry(
    intent: ResearchIntent, *,
    source: Any | None = None,
    requirements_path: Path | str | None = None,
    market: Any | None = None,
) -> CanonicalEntryResult:
    """Assemble -> validate -> bind -> delegate (no domain logic here)."""
    _validate_intent(intent)
    run_root = Path(intent.run_root)
    bars = await fetch_bars(intent, source=source, market=market)
    provider_id = str(getattr(source, 'source_id', '') or '')
    if not provider_id:
        from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource
        provider_id = CcxtOHLCVSource.source_id
    _entry_market = _resolve_market(market, source=source, default="spot")
    dataset = persist_dataset(bars, run_root=run_root, intent=intent, market=_entry_market)
    built = build_entry_run(dataset=dataset, run_root=run_root, intent=intent,
                            bars=bars, provider_id=provider_id,
                            requirements_path=requirements_path, market=_entry_market)
    return CanonicalEntryResult(
        run=built["run"], sequence=built["sequence"],
        dataset_identity=built["dataset_identity"],
        hypothesis_identity=built["hypothesis_identity"],
        manifest=built["manifest"], dataset_ref=dataset["dataset_ref"],
        bars=bars, lock_sha=built["lock_sha"], admission=built["admission"],
        requirement=built["requirement"],
        persisted_path=built["persisted_path"], run_root=run_root,
    )



