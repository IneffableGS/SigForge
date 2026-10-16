"""VS-02C: H03 EVENT research evidence -> canonical Claim Plane -> Qualification.

Approved decisions (Phase B): HD-1=A (DIRECTIONAL_RETURN accepts the EVENT
observation population) · HD-2=A (sample_n per direction) · HD-3=A (two
direction submissions sharing one multiplicity family, m=2) · HD-4=B (this
minimal EVENT claim measurement producer) · HD-5=A (the claim keeps the existing
Claim Plane CI construction; the H03 MBB interval stays research inference
evidence) · HD-6=A (direction-level EvidenceIdentityV1 via the existing
constructor; the research evidence fingerprint is carried by existing lineage
fields only) · HD-7=A (reuse directional_family_multiplicity) · HD-8=A (any
Qualification outcome is acceptable) · HD-9=A (the producer is fed GROSS signed
bps and applies the 17 bps research cost exactly once).

Additive by construction: it consumes the EXISTING canonical run / dataset and
the EXISTING claim plane (ClaimSubmission, EvaluationLedger, evaluate_claim) and
the EXISTING qualification producer. It defines no new identity, no new gate, no
threshold and no claim/qualification semantics.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.canonical_research_measurement import (
    measure_event_direction_oos,
)
from sigforge.application.directional_claim import (
    DIRECTIONAL_RESEARCH_COST_BPS,
    DIRECTION_LONG,
    DIRECTION_SHORT,
    _append_measurement,
    build_directional_submission,
    directional_claim_to_qualification,
    directional_family_multiplicity,
    evaluate_directional_claim,
)
from sigforge.application.h03_measurement_pipeline import (
    load_canonical_run,
    load_local_bars,
)
from sigforge.application.multiplicity_governance import evaluate_multiplicity
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.research_foundation_run import FoundationRunConfig
from sigforge.application.statistical_contract import load_statistical_contract_v2
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.layer2_factor.ma_crossover import detect_crossover_events
from sigforge.layer7_evolution.alpha.claim_evidence import DIRECTIONAL_CLAIM_TYPE
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_stats import (
    _bootstrap_ci,
    derive_window_seed,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

HYPOTHESIS_ID = "H03"
RESEARCH_UNIT_REF = "H03-direct-no-unit"
PRODUCER_IDENTITY = "vs02c-h03-event-claim-v1"
CONTRACT_FILE = "statistical_contract/statistical_contract_v2.json"
EXPECTED_OBSERVATION_SEMANTICS = "EVENT"


class H03EventClaimError(RuntimeError):
    """The H03 EVENT claim path failed closed."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _sha256_json(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def locked_h03_parameters(run_root: Path | str) -> dict[str, Any]:
    """Read the locked H03 parameters from the run's own contract v2 + H03 config.

    horizon / observation semantics come from the statistical contract bound to the
    run; the MA windows come from the canonical H03 foundation run config. Nothing
    is guessed and nothing is hard-coded.
    """
    root = Path(run_root)
    contract_path = root / CONTRACT_FILE
    if not contract_path.is_file():
        raise H03EventClaimError("H03_EVENT_CLAIM_CONTRACT_MISSING")
    contract = load_statistical_contract_v2(contract_path)
    semantics = str(contract["observation_semantics"])
    if semantics != EXPECTED_OBSERVATION_SEMANTICS:
        raise H03EventClaimError(
            f"H03_EVENT_CLAIM_SEMANTICS_NOT_EVENT:{semantics}"
        )
    config = FoundationRunConfig()
    return {
        "horizon_bars": int(contract["horizon_bars"]),
        "observation_semantics": semantics,
        "overlap_policy": str(contract["overlap_policy"]),
        "ma_fast": int(config.ma_fast),
        "ma_slow": int(config.ma_slow),
        "contract_fingerprint": str(contract["content_fingerprint"]),
        "contract_path": str(contract_path),
    }


def measure_event_signed_returns(
    run_root: Path | str,
    *,
    requirements_path: Path | str,
    requirement_id: str,
) -> dict[str, Any]:
    """Re-measure the canonical run's own bytes with the EXISTING EVENT producers."""
    root = Path(run_root)
    bundle = load_canonical_run(
        root, requirements_path=requirements_path, requirement_id=requirement_id
    )
    run = bundle["run"]
    params = locked_h03_parameters(root)
    bars = load_local_bars(root)
    closes = [float(bar["close"]) for bar in bars]
    events = detect_crossover_events(
        closes, fast=params["ma_fast"], slow=params["ma_slow"]
    )
    per_direction: dict[int, list[float]] = {}
    points: dict[int, list[Any]] = {}
    for direction in (DIRECTION_LONG, DIRECTION_SHORT):
        subset = measure_event_direction_oos(
            bars, events, direction=direction, horizon_bars=params["horizon_bars"]
        )
        points[direction] = list(subset)
        per_direction[direction] = [
            direction * float(point.forward_return) * 10000.0 for point in subset
        ]
    return {
        "run": run,
        "parameters": params,
        "bars": bars,
        "events_detected": len(events),
        "long_returns_bps": per_direction[DIRECTION_LONG],
        "short_returns_bps": per_direction[DIRECTION_SHORT],
        "long_points": points[DIRECTION_LONG],
        "short_points": points[DIRECTION_SHORT],
    }


def build_event_directional_measurement(
    *,
    run: Any,
    direction: int,
    signed_returns_bps: list[float],
    points: list[Any],
    dataset_ref: str,
    parameters: dict[str, Any],
    ledger: EvaluationLedger,
    symbol: str,
    cost_bps: float = DIRECTIONAL_RESEARCH_COST_BPS,
    seed: int = 0,
) -> dict[str, Any]:
    """One direction's EVENT claim measurement + direction-level evidence identity."""
    sample_n = len(signed_returns_bps)
    if sample_n < 2:
        raise H03EventClaimError(f"H03_EVENT_CLAIM_INSUFFICIENT_POINTS:{sample_n}")
    direction_tag = "long" if direction == DIRECTION_LONG else "short"
    trace_id = _sha256_json(
        {
            "fingerprint_target": "vs02c-h03-event-claim-trace-v1",
            "research_run_id": run.research_run_id,
            "dataset_ref": dataset_ref,
            "hypothesis_id": HYPOTHESIS_ID,
            "direction": direction,
            "horizon_bars": int(parameters["horizon_bars"]),
        }
    )
    identity = EvidenceIdentityV1(
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_id=run.sequence_ref.sequence_id,
        sequence_fingerprint=run.sequence_ref.sequence_fingerprint,
        research_unit_ref=run.research_unit_ref,
        lock_sha256=run.lock_sha256,
        dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        production_hypothesis_id="no-production-counterpart",
        economic_unit_version=run.economic_unit_version,
        evidence_type="RESEARCH_OOS_EDGE",
        horizon=int(parameters["horizon_bars"]),
        sample_n=sample_n,
        # existing lineage field: the claim trace + the research evidence it derives from
        validation_trace_ids=(trace_id,),
    )
    policy = ClaimPolicy()
    window_seed = derive_window_seed(int(seed), 0)
    gross_edge_bps = sum(signed_returns_bps) / sample_n
    edge_bps = gross_edge_bps - float(cost_bps)          # cost applied exactly once
    lower_gross, upper_gross = _bootstrap_ci(
        signed_returns_bps,
        ci_level=policy.ci_level,
        r=policy.bootstrap_r,
        window_seed=window_seed,
    )
    payload: dict[str, Any] = {
        "claim_type": DIRECTIONAL_CLAIM_TYPE,
        "hypothesis_id": HYPOTHESIS_ID,
        "direction": int(direction),
        "run_id": run.research_run_id,
        "evidence_id": identity.evidence_identity_fingerprint,
        "sequence": identity.sequence_id,
        "evidence_trace_id": trace_id,
        "measurement_source": "measured",
        "evidence_type": "RESEARCH_OOS_EDGE",
        "observation_semantics": str(parameters["observation_semantics"]),
        "observation_unit": "EVENT_OPPORTUNITY",
        "overlap_policy": str(parameters["overlap_policy"]),
        "horizon": int(parameters["horizon_bars"]),
        "sample_n": sample_n,
        "signed_returns_bps": signed_returns_bps,
        "returns_std_bps": statistics.stdev(signed_returns_bps),
        "cost_bps": float(cost_bps),
        "cost_source_class": "CONSERVATIVE_MODEL",
        "cost_applied_count": 1,
        "gross_edge_bps": gross_edge_bps,
        "edge_bps": edge_bps,
        "ci_low_bps": lower_gross - float(cost_bps),
        "ci_high_bps": upper_gross - float(cost_bps),
        "ci_level": policy.ci_level,
        "bootstrap_r": policy.bootstrap_r,
        "window_seed": window_seed,
        "claim_policy_version": policy.version,
        "evaluation_contract_ref": str(parameters["contract_fingerprint"]),
        "direction_tag": direction_tag,
        "observation_count": sample_n,
        "first_observation_ts": str(getattr(points[0], "ts", "")),
        "last_observation_ts": str(getattr(points[-1], "ts", "")),
        # provenance (existing payload fields; no contract change)
        "produced_at_utc": _utc_now(),
    }
    _append_measurement(ledger, payload=payload, trace_id=trace_id, symbol=symbol)
    return {
        "measurement": payload,
        "identity": identity,
        "trace_id": trace_id,
        "direction_tag": direction_tag,
    }


def run_h03_event_claim(
    *,
    run_root: Path | str,
    requirements_path: Path | str,
    requirement_id: str,
    symbol: str = "BTC/USDT",
    seed: int = 0,
    persist_qualification: bool = True,
) -> dict[str, Any]:
    """EVENT measurement -> claim measurement -> submission -> verdict -> qualification."""
    root = Path(run_root)
    measured = measure_event_signed_returns(
        root, requirements_path=requirements_path, requirement_id=requirement_id
    )
    run = measured["run"]
    params = measured["parameters"]
    dataset_ref = run.dataset_identity.dataset_ref
    ledger = EvaluationLedger(root / "directional_claim" / "evaluation.db")

    directions = (
        (DIRECTION_LONG, measured["long_returns_bps"], measured["long_points"]),
        (DIRECTION_SHORT, measured["short_returns_bps"], measured["short_points"]),
    )
    submissions: dict[str, Any] = {}
    verdicts: dict[str, Any] = {}
    measurements: dict[int, dict[str, Any]] = {}
    out_dirs: dict[str, Path] = {}
    for direction, returns, points in directions:
        built = build_event_directional_measurement(
            run=run,
            direction=direction,
            signed_returns_bps=list(returns),
            points=list(points),
            dataset_ref=dataset_ref,
            parameters=params,
            ledger=ledger,
            symbol=symbol,
            seed=seed,
        )
        tag = built["direction_tag"]
        measurement = built["measurement"]
        measurements[direction] = measurement
        points_ts = [
            str(getattr(point, "ts", "")) for point in points
        ] or [""]
        submission = build_directional_submission(
            measurement=measurement,
            data_cutoff=str(measurement["last_observation_ts"]),
            window_end=str(measurement["last_observation_ts"]),
            seed=seed,
        )
        verdict = evaluate_directional_claim(submission, ledger)
        out_dir = root / "directional_claim" / tag
        out_dirs[tag] = out_dir
        measurement_artifact = _write_json(out_dir / "measurement.json", measurement)
        _write_json(
            out_dir / "submission.json",
            {
                "hypothesis_id": submission.hypothesis_id,
                "claim_type": submission.claim_type,
                "direction": submission.direction,
                "run_id": submission.run_id,
                "evidence_id": submission.evidence_id,
                "sequence": submission.sequence,
                "data_cutoff": submission.data_cutoff,
                "window_end": submission.window_end,
                "seed": submission.seed,
                "observation_window": {
                    "first": str(measurement["first_observation_ts"]),
                    "last": str(measurement["last_observation_ts"]),
                },
                "point_timestamps": points_ts,
            },
        )
        _write_json(out_dir / "verdict.json", verdict.to_dict())
        submissions[tag] = submission
        verdicts[tag] = verdict

    multiplicity_family = directional_family_multiplicity(measurements=measurements)
    multiplicity_governance = evaluate_multiplicity(
        tests_conducted=int(multiplicity_family["tests_conducted"]),
        enumerated_attempt_count=int(multiplicity_family["enumerated_attempt_count"]),
        correction_method=str(multiplicity_family["correction_method"]),
    )
    _write_json(
        root / "directional_claim" / "multiplicity.json", multiplicity_family
    )

    qualifications: dict[str, Any] = {}
    for tag, submission in submissions.items():
        result = directional_claim_to_qualification(
            submission=submission,
            verdict=verdicts[tag],
            measurement_artifact=out_dirs[tag] / "measurement.json",
            research_unit_ref=run.research_unit_ref,
            # existing canonical convention for the direct (no-unit) H03 unit
            # (claim_plane_adapter.py:251)
            research_unit_identity_sha256=_sha256_text(RESEARCH_UNIT_REF),
            research_unit_lock_sha256=run.lock_sha256,
            evaluation_contract_ref=str(params["contract_fingerprint"]),
            multiplicity_governance=multiplicity_governance,
            producer_identity=PRODUCER_IDENTITY,
        )
        if result is None:
            raise H03EventClaimError(f"H03_EVENT_CLAIM_QUALIFICATION_INVALID:{tag}")
        _write_json(out_dirs[tag] / "qualification.json", result.model_dump(mode="json"))
        qualifications[tag] = result

    stored: dict[str, Any] = {}
    if persist_qualification:
        store_root = root / "qualification_store"
        store = QualificationResultStore.from_root(store_root)
        for tag, result in qualifications.items():
            target = store_root / tag / "qualification_result.json"
            store.write(result, target)
            round_trip = store.find_by_id(result.result_id)
            if round_trip.model_dump(mode="json") != result.model_dump(mode="json"):
                raise H03EventClaimError(
                    f"H03_EVENT_CLAIM_QUALIFICATION_ROUND_TRIP:{tag}"
                )
            stored[tag] = {
                "artifact": str(target),
                "result_id": round_trip.result_id,
                "qualification_status": round_trip.qualification_status,
                "claim_status": round_trip.claim_status,
                "criterion_results": dict(round_trip.criterion_results),
            }

    return {
        "run": run,
        "parameters": params,
        "events_detected": measured["events_detected"],
        "measurements": measurements,
        "submissions": submissions,
        "verdicts": verdicts,
        "multiplicity": multiplicity_family,
        "multiplicity_status": multiplicity_governance.status,
        "qualifications": qualifications,
        "stored": stored,
        "ledger_path": ledger.db_path,
    }


