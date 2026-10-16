"""H03 real measurement -> AlphaEvidence -> EvidenceIdentity -> contract v2 -> MBB.

Reuses the existing canonical producers only:
    detect_crossover_events + measure_event_direction_oos   (EVENT, horizon 9)
    build_evidence                                          (AlphaEvidence + EvidenceIdentityV1)
    h03_statistical_inference.run_direction_inference        (locked MBB, percentile CI)
    closed_candle_acquisition.run_closed_candle_acquisition  (H1-H8 acquisition + admission)

Replay is LOCAL ONLY: ``replay_measurement_from_local_dataset`` reads the stored
``dataset/bars.jsonl`` and never touches the network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from sigforge.application.canonical_research_entry import ResearchIntent
from sigforge.application.canonical_research_measurement import build_evidence
from sigforge.application.closed_candle_acquisition import (
    run_closed_candle_acquisition,
)
from sigforge.application.h03_statistical_inference import (
    inference_artifact_path,
    persist_inference_artifact,
    run_direction_inference,
)
from sigforge.application.statistical_contract import (
    contract_fingerprint,
    load_statistical_contract,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource

HYPOTHESIS_ID = "H03"
RESEARCH_UNIT_REF = "H03-direct-no-unit"
MA_FAST, MA_SLOW = 20, 50
OBSERVATIONS_ARTIFACT = "measurement/observations.json"
EVIDENCE_ARTIFACT = "evidence/alpha_evidence.json"
EVIDENCE_IDENTITY_ARTIFACT = "evidence/evidence_identity.json"
V2_CONTRACT_ARTIFACT = "statistical_contract/statistical_contract_v2.json"


class H03MeasurementError(RuntimeError):
    """Fail-closed measurement error (machine-readable reason)."""


def measure_event_observations(
    bars: Sequence[dict[str, Any]], *, horizon_bars: int
) -> dict[str, Any]:
    """Canonical H03 EVENT measurement (one observation per crossover)."""
    from sigforge.application.canonical_research_measurement import (
        measure_event_direction_oos,
    )

    closes = [float(bar["close"]) for bar in bars]
    if len(closes) <= MA_SLOW + horizon_bars:
        # the locked measurement cannot even form one event observation
        raise H03MeasurementError(
            f"MEASUREMENT_WINDOW_TOO_SHORT:{len(closes)}<={MA_SLOW + horizon_bars}"
        )
    events = detect_crossover_events(closes, fast=MA_FAST, slow=MA_SLOW)
    long_points = measure_event_direction_oos(
        list(bars), events, direction=1, horizon_bars=horizon_bars
    )
    short_points = measure_event_direction_oos(
        list(bars), events, direction=-1, horizon_bars=horizon_bars
    )
    rows = [
        {"ts": p.ts, "direction": 1, "gross_return_bps": p.forward_return * 10000.0}
        for p in long_points
    ] + [
        {"ts": p.ts, "direction": -1, "gross_return_bps": -p.forward_return * 10000.0}
        for p in short_points
    ]
    rows.sort(key=lambda row: (row["ts"], row["direction"]))
    return {
        "horizon_bars": horizon_bars,
        "events_detected": len(events),
        "observations": rows,
        "long_gross_bps": [r["gross_return_bps"] for r in rows if r["direction"] == 1],
        "short_gross_bps": [r["gross_return_bps"] for r in rows if r["direction"] == -1],
        "points": list(long_points) + list(short_points),
    }


def contract_paths(run_root: Path | str) -> dict[str, Path]:
    root = Path(run_root)
    return {
        "v2": root / V2_CONTRACT_ARTIFACT,
        "inference_dir": root / "statistical_contract" / "inference",
        "observations": root / OBSERVATIONS_ARTIFACT,
        "evidence": root / EVIDENCE_ARTIFACT,
        "evidence_identity": root / EVIDENCE_IDENTITY_ARTIFACT,
    }


def persist_measurement_artifacts(
    run_root: Path | str,
    *,
    observations: dict[str, Any],
    evidence_bundle: dict[str, Any],
    run_id: str,
    dataset_ref: str,
    observed_at_utc: str,
) -> dict[str, str]:
    """Persist the observation set, AlphaEvidence and EvidenceIdentityV1."""
    import json

    paths = contract_paths(run_root)
    from sigforge.contracts.canonical_serialization import canonical_decimal

    def _canonical_row(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "ts": row["ts"],
            "direction": row["direction"],
            "gross_return_bps": canonical_decimal(
                f"{float(row['gross_return_bps']):.6f}", field="gross_return_bps"
            ),
        }

    content = {
        "artifact_kind": "h03-event-observations-v1",
        "research_run_id": run_id,
        "dataset_ref": dataset_ref,
        "hypothesis_ref": HYPOTHESIS_ID,
        "observation_semantics": "EVENT",
        "observation_unit": "EVENT_OPPORTUNITY",
        "horizon_bars": observations["horizon_bars"],
        "observed_at_utc": observed_at_utc,
        "events_detected": observations["events_detected"],
        "observations": [_canonical_row(row) for row in observations["observations"]],
    }
    document = {**content, "content_fingerprint": contract_fingerprint(content)}
    paths["observations"].parent.mkdir(parents=True, exist_ok=True)
    paths["observations"].write_text(
        json.dumps(document, sort_keys=True, indent=2), encoding="utf-8"
    )
    paths["evidence"].parent.mkdir(parents=True, exist_ok=True)
    paths["evidence"].write_text(
        json.dumps(evidence_bundle["evidence"].to_dict(), sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["evidence_identity"].write_text(
        json.dumps(
            evidence_bundle["identity"].model_dump(mode="json"),
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {key: str(value) for key, value in paths.items()}


def load_local_bars(run_root: Path | str) -> list[dict[str, Any]]:
    """Read the stored dataset bytes (offline replay source)."""
    import json

    bars_path = Path(run_root) / "dataset" / "bars.jsonl"
    if not bars_path.is_file():
        raise H03MeasurementError("MEASUREMENT_DATASET_MISSING")
    return [
        json.loads(line)
        for line in bars_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_canonical_run(run_root: Path | str, *, requirements_path, requirement_id):
    """Load + verify the run/replay/requirement bundle of a canonical run root."""
    import json

    from sigforge.application.research_run_store import (
        CANONICAL_BOUND,
        classify_run_canonical_class,
        verify_run_binding,
    )
    from sigforge.contracts.canonical_sequence import CanonicalSequence
    from sigforge.contracts.l1_replay_manifest import ReplayManifest
    from sigforge.contracts.l1_research_requirement import ResearchRequirement
    from sigforge.contracts.research_run import ResearchRun

    root = Path(run_root)
    run_files = sorted((root / "research_runs").glob("*.json"))
    if len(run_files) != 1:
        raise H03MeasurementError(
            f"MEASUREMENT_RUN_AMBIGUOUS:{len(run_files)}"
        )
    document = json.loads(run_files[0].read_text(encoding="utf-8"))
    run = ResearchRun.model_validate(document["run"])
    sequence = CanonicalSequence.model_validate(document["sequence"])
    replay = ReplayManifest.model_validate(
        json.loads((root / "replay_manifest.json").read_text(encoding="utf-8"))
    )
    row = json.loads(Path(requirements_path).read_text(encoding="utf-8").splitlines()[0])
    requirement = ResearchRequirement.model_validate(row["requirement"])
    if requirement.requirement_id != requirement_id:
        raise H03MeasurementError("MEASUREMENT_REQUIREMENT_MISMATCH")
    if classify_run_canonical_class(run) != CANONICAL_BOUND:
        raise H03MeasurementError("MEASUREMENT_RUN_NOT_CANONICAL_BOUND")
    ok, reasons = verify_run_binding(
        run,
        sequence,
        admission=run.admission,
        requirement=requirement,
        replay_manifest=replay,
    )
    if not ok:
        raise H03MeasurementError("MEASUREMENT_RUN_BINDING_INVALID:" + ",".join(reasons))
    return {"run": run, "sequence": sequence, "replay_manifest": replay,
            "requirement": requirement, "run_path": run_files[0]}


def measure_existing_canonical_run(
    *,
    run_root: Path | str,
    requirements_path: Path | str,
    requirement_id: str,
    observed_at_utc: str | None = None,
) -> dict[str, Any]:
    """Measure an EXISTING canonical run from its LOCAL dataset (offline, no network)."""
    bundle = load_canonical_run(
        run_root, requirements_path=requirements_path, requirement_id=requirement_id
    )
    run = bundle["run"]
    locked = load_statistical_contract()
    horizon_bars = int(locked["horizon_bars"])
    cost_bps = float(locked["cost_bps"])
    observations = replay_measurement_from_local_dataset(
        run_root, horizon_bars=horizon_bars
    )
    dataset_ref = run.dataset_identity.dataset_ref
    evidence_bundle = build_evidence(
        observations["points"],
        run=run,
        dataset_ref=dataset_ref,
        hypothesis_id=HYPOTHESIS_ID,
        horizon_bars=horizon_bars,
        cost_bps=cost_bps,
    )
    if observed_at_utc is None:
        manifest = json.loads(
            (Path(run_root) / "dataset" / "dataset_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        observed_at_utc = manifest["acquisition"]["observed_at_utc"]
    artifacts = persist_measurement_artifacts(
        run_root,
        observations=observations,
        evidence_bundle=evidence_bundle,
        run_id=run.research_run_id,
        dataset_ref=dataset_ref,
        observed_at_utc=observed_at_utc,
    )
    return {
        "run": run,
        "bundle": bundle,
        "observations": observations,
        "evidence": evidence_bundle,
        "artifacts": artifacts,
        "observed_at_utc": observed_at_utc,
    }


def replay_measurement_from_local_dataset(
    run_root: Path | str, *, horizon_bars: int
) -> dict[str, Any]:
    """Offline deterministic replay: local bytes only, NO network."""
    return measure_event_observations(
        load_local_bars(run_root), horizon_bars=horizon_bars
    )


async def run_clean_h03_measurement(
    *,
    run_root: Path | str,
    start_ms: int,
    end_ms: int,
    requirements_path: Path | str,
    requirement_id: str,
    source: CcxtOHLCVSource | None = None,
    symbol: str = "BTC/USDT",
    timeframe: str = "1h",
) -> dict[str, Any]:
    """ONE real acquisition -> CANONICAL_BOUND run -> measurement -> evidence."""
    locked = load_statistical_contract()
    horizon_bars = int(locked["horizon_bars"])
    cost_bps = float(locked["cost_bps"])
    root = Path(run_root)
    if root.exists() and any(root.iterdir()):
        raise H03MeasurementError(f"MEASUREMENT_RUN_ROOT_NOT_CLEAN:{root}")

    window_bars = max(1, (int(end_ms) - int(start_ms)) // 3_600_000)
    intent = ResearchIntent(
        hypothesis_id=HYPOTHESIS_ID,
        symbol=symbol,
        timeframe=timeframe,
        bars=window_bars,
        run_root=root,
        research_unit_ref=RESEARCH_UNIT_REF,
    )
    acquisition = await run_closed_candle_acquisition(
        intent=intent,
        start_ms=start_ms,
        end_ms=end_ms,
        requirements_path=requirements_path,
        requirement_id=requirement_id,
        source=source,
    )
    bars = acquisition["acquisition"]["bars"]
    run = acquisition["run"]
    dataset_ref = run.dataset_identity.dataset_ref
    observations = measure_event_observations(bars, horizon_bars=horizon_bars)
    evidence_bundle = build_evidence(
        observations["points"],
        run=run,
        dataset_ref=dataset_ref,
        hypothesis_id=HYPOTHESIS_ID,
        horizon_bars=horizon_bars,
        cost_bps=cost_bps,
    )
    artifacts = persist_measurement_artifacts(
        root,
        observations=observations,
        evidence_bundle=evidence_bundle,
        run_id=run.research_run_id,
        dataset_ref=dataset_ref,
        observed_at_utc=acquisition["acquisition"]["acquisition_manifest"][
            "observed_at_utc"
        ],
    )
    return {
        "run": run,
        "acquisition": acquisition,
        "observations": observations,
        "evidence": evidence_bundle,
        "artifacts": artifacts,
    }


def run_locked_inference(
    *,
    run_root: Path | str,
    contract: dict[str, Any],
    contract_file: Path | str,
    observations: dict[str, Any],
    dataset_ref: str,
    observed_at_utc: str,
) -> dict[str, Any]:
    """Locked MBB inference (L=3, R=5000, percentile CI) per direction."""
    paths = contract_paths(run_root)
    provenance = {
        "artifact_role": "REAL_MEASUREMENT",
        "source": "real Binance closed-candle acquisition (local dataset replay)",
        "dataset_ref": dataset_ref,
        "observed_at_utc": observed_at_utc,
        "research_run_id": contract["research_run_id"],
    }
    results: dict[str, Any] = {}
    for direction, values in (
        ("long", observations["long_gross_bps"]),
        ("short", observations["short_gross_bps"]),
    ):
        artifact = run_direction_inference(
            direction=direction,
            gross_returns_bps=values,
            returns_provenance=provenance,
            contract=contract,
        )
        target = inference_artifact_path(direction, directory=paths["inference_dir"])
        status = persist_inference_artifact(
            artifact, path=target, contract_path=contract_file
        )
        results[direction] = {"artifact": artifact, "path": str(target), "status": status}
    return results
