"""VS-02B real research foundation run (H03 MA-crossover, real Binance klines).

What this is: the missing production orchestration (VS-02A G1/G2/G4). It
fetches a small window of REAL public Binance klines, persists a local
dataset, and runs the existing canonical builders in order:

    bars -> dataset identity -> ReplayManifest -> ResearchRun
         -> OOS measurement -> AlphaEvidence -> EvidenceIdentityV1
         -> criterion artifacts -> QualificationResult

What this is NOT:

* No unit admission is fabricated. H03 is a canonical registry hypothesis
  with no research-unit LOCK; the run is explicitly labeled
  ``H03-direct-no-unit`` and ``lock_sha256`` carries the sha256 of a
  persisted NO-UNIT-LOCK declaration (mechanical identity completeness
  only — see ``NO_UNIT_LOCK_KIND``). It MUST NOT be read as a unit LOCK.
* No claim verdict is fabricated. The claim plane is not integrated, so
  ``claim_status`` is honestly ``INSUFFICIENT`` and Qualification stops
  there (no Candidate, no Package, no Certification — per spec §10).
* No economic binding is attempted (zero fills). No orders. No venue writes.
* Statistics are reused untouched (``_edge_stats`` / ``compute_measured_edge``
  / ``validate_alpha_evidence``); only measurement *assembly* is new, and
  every method choice is recorded in the artifacts (never governed-window
  semantics: cycles are run-chronological partitions, documented as such).
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    build_research_run,
)
from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    _ms_to_iso,
    _sha256_text,
    _sha256_file,
    _utc_now,
    _write_json,
    build_entry_run,
    canonical_research_entry,
    fetch_bars,
    persist_dataset,
)
from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.contracts.dataset_identity import normalize_dataset_path
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.l1_replay_manifest import ReplayManifest
from sigforge.layer7_evolution.alpha.evidence_pipeline import (
    OosPoint,
    _edge_stats,
    compute_measured_edge,
)
from sigforge.layer7_evolution.alpha.evidence_validation import (
    validate_alpha_evidence,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

RUN_PROTOCOL_VERSION = "vs02b-ma-crossover-v1"
HYPOTHESIS_ID = "H03"
RESEARCH_UNIT_REF = "H03-direct-no-unit"
NO_UNIT_LOCK_KIND = "vs02b-no-unit-lock-declaration-v1"
EVALUATION_CONTRACT_KIND = "vs02b-run-evaluation-contract-v1"
CRITERION_VERSION = "vs02b-criterion-v1"
EVIDENCE_TYPE_DECLARED = "RESEARCH_OOS_EDGE"  # declared research type; never DIRECTIONAL_TRADE_EDGE (HG-04/P0-5)

SYMBOL = "BTC/USDT"
TIMEFRAME = "1h"


class FoundationRunError(RuntimeError):
    """The real-data foundation run failed fail-closed (no partial artifacts)."""


@dataclass(frozen=True)
class FoundationRunConfig:
    symbol: str = SYMBOL
    timeframe: str = TIMEFRAME
    bars: int = 1000
    ma_fast: int = 20
    ma_slow: int = 50
    horizon_bars: int = 6
    cost_bps: float = 17.0
    run_root: Path | str = "data/foundation_runs/vs02b-h03"
    producer_identity: str = "vs02b-foundation-run-v1"


def _moving_average(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = []
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= window:
            total -= values[i - window]
        out.append(total / window if i + 1 >= window else None)
    return out


def measure_oos(
    bars: list[dict[str, Any]], *, config: FoundationRunConfig
) -> list[OosPoint]:
    """H03 MA-crossover rule on real closes -> OOS points (deterministic)."""
    closes = [float(bar["close"]) for bar in bars]
    fast = _moving_average(closes, config.ma_fast)
    slow = _moving_average(closes, config.ma_slow)
    log_returns = [
        math.log(closes[i] / closes[i - 1]) if closes[i - 1] > 0 else 0.0
        for i in range(1, len(closes))
    ]
    vols = []
    for i in range(len(closes)):
        window = log_returns[max(0, i - 24):i] or [0.0]
        mean = sum(window) / len(window)
        vols.append(math.sqrt(sum((x - mean) ** 2 for x in window) / len(window)))
    median_vol = sorted(vols)[len(vols) // 2]
    points: list[OosPoint] = []
    horizon = config.horizon_bars
    for i in range(config.ma_slow, len(closes) - horizon):
        fast_value, slow_value = fast[i], slow[i]
        if fast_value is None or slow_value is None:
            continue
        long_signal = fast_value > slow_value
        forward = closes[i + horizon] / closes[i] - 1.0
        timestamp = datetime.fromtimestamp(
            int(bars[i]["timestamp"]) / 1000, tz=timezone.utc
        ).isoformat()
        points.append(
            OosPoint(
                ts=timestamp,
                raw_prob=1.0 if long_signal else 0.0,
                label=1 if forward > 0.001 else 0,
                forward_return=forward,
                regime="high_volatility" if vols[i] > median_vol else "ranging",
            )
        )
    if not points:
        raise FoundationRunError("FOUNDATION_OOS_EMPTY")
    return points


def build_evidence(
    points: list[OosPoint],
    *,
    run: dict[str, Any],
    dataset_ref: str,
    config: FoundationRunConfig,
) -> dict[str, Any]:
    """OOS points -> measured edge -> AlphaEvidence -> EvidenceIdentityV1."""
    stats = compute_measured_edge(
        points, cost_bps=config.cost_bps, min_samples=10
    )
    long_returns = [p.forward_return for p in points if p.raw_prob > 0.5]
    trace_id = fingerprint(
        {
            "fingerprint_target": "vs02b-evidence-trace-v1",
            "research_run_id": run["run"].research_run_id,
            "dataset_ref": dataset_ref,
            "hypothesis_id": HYPOTHESIS_ID,
            "protocol": RUN_PROTOCOL_VERSION,
        }
    )
    record = {
        "measurement_source": "measured",
        "hypothesis_id": HYPOTHESIS_ID,
        "window_returns": long_returns,
        "window_returns_source": dataset_ref,
        "evidence_type": EVIDENCE_TYPE_DECLARED,
        "sample_n": len(long_returns),
        "horizon": str(config.horizon_bars),
        "timestamp": _utc_now(),
        "_evidence_trace_id": trace_id,
    }
    evidence = validate_alpha_evidence(
        record, hypothesis_id=HYPOTHESIS_ID, tca_bps=config.cost_bps
    )
    if evidence is None:
        raise FoundationRunError("FOUNDATION_EVIDENCE_INVALID")
    identity = EvidenceIdentityV1(
        research_run_id=run["run"].research_run_id,
        run_fingerprint=run["run"].run_fingerprint,
        sequence_id=run["sequence"].sequence_id,
        sequence_fingerprint=run["sequence"].sequence_fingerprint,
        research_unit_ref=RESEARCH_UNIT_REF,
        lock_sha256=run["lock_sha"],
        dataset_identity_fingerprint=run["dataset_identity"].dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=run["hypothesis_identity"].mapping_fingerprint,
        production_hypothesis_id="no-production-counterpart",
        economic_unit_version=run["run"].economic_unit_version,
        evidence_type=EVIDENCE_TYPE_DECLARED,
        horizon=config.horizon_bars,
        sample_n=len(long_returns),
        validation_trace_ids=(trace_id,),
    )
    return {"evidence": evidence, "identity": identity, "stats": stats, "record": record}



def _artifact_doc(*, criterion, method, run, dataset_ref, stats, extra=None):
    doc = {
        "kind": "vs02b-criterion-artifact-v1",
        "criterion": criterion,
        "method": method,
        "method_note": (
            "Run-defined measurement on run-owned data. NOT governed 35-day "
            "OOS windows; cycles are run-chronological partitions."
        ),
        "protocol": RUN_PROTOCOL_VERSION,
        "hypothesis_id": HYPOTHESIS_ID,
        "research_run_id": run["run"].research_run_id,
        "dataset_ref": dataset_ref,
        "dataset_identity_fingerprint": run["dataset_identity"].dataset_identity_fingerprint,
        "produced_at_utc": _utc_now(),
        "stats": stats,
    }
    if extra:
        doc.update(extra)
    return doc


def build_criterion_artifacts(points, *, run, dataset_ref, run_root, cost_bps):
    criterion_dir = run_root / "criterion"
    paths = {}
    long_rets = [p.forward_return * 10000.0 for p in points if p.raw_prob > 0.5]
    full = _edge_stats(long_rets, cost_bps, 10, 22.0)
    n = len(points)
    thirds = [points[: n // 3], points[n // 3 : 2 * n // 3], points[2 * n // 3 :]]
    cycle_stats = [
        _edge_stats([p.forward_return * 10000.0 for p in c if p.raw_prob > 0.5], cost_bps, 10, 22.0)
        for c in thirds
    ]
    paths["oos"] = _write_json(
        criterion_dir / "oos.json",
        _artifact_doc(criterion="oos", method="oos-window-edge-v1", run=run,
                      dataset_ref=dataset_ref,
                      stats={"full_window": full, "cycles": cycle_stats}),
    )
    by_regime = {}
    for p in points:
        if p.raw_prob > 0.5:
            by_regime.setdefault(p.regime, []).append(p.forward_return * 10000.0)
    regime_stats = {r: _edge_stats(v, cost_bps, 10, 22.0) for r, v in by_regime.items()}
    paths["robustness"] = _write_json(
        criterion_dir / "robustness.json",
        _artifact_doc(criterion="robustness", method="regime-sliced-edge-v1", run=run,
                      dataset_ref=dataset_ref, stats={"per_regime": regime_stats}),
    )
    cycle_edges = [(c.get("edge_bps") if isinstance(c, dict) else None) for c in cycle_stats]
    agreement = bool(cycle_edges) and all(isinstance(e, (int, float)) and e > 0 for e in cycle_edges)
    paths["replication"] = _write_json(
        criterion_dir / "replication.json",
        _artifact_doc(criterion="replication", method="cycle-agreement-v1", run=run,
                      dataset_ref=dataset_ref,
                      stats={"cycle_edges_bps": cycle_edges, "all_positive": agreement, "cycles": 3}),
    )
    paths["multiplicity"] = _write_json(
        criterion_dir / "multiplicity.json",
        _artifact_doc(criterion="multiplicity", method="holm-single-test-vacuous-v1", run=run,
                      dataset_ref=dataset_ref,
                      stats={"m": 1, "method": "holm-bonferroni", "correction_factor": 1.0,
                             "note": "Single hypothesis: Holm correction vacuous (factor 1.0)."}),
    )
    return paths

def _evaluation_contract_ref(run_root, run):
    doc = {
        "kind": EVALUATION_CONTRACT_KIND,
        "protocol": RUN_PROTOCOL_VERSION,
        "research_run_id": run["run"].research_run_id,
        "rules": {"min_samples": 10, "cost_bps": 17.0, "cert_bar_bps": 22.0, "horizon_bars": 6},
        "frozen_at_utc": _utc_now(),
    }
    path = _write_json(run_root / "evaluation_contract.json", doc)
    return _sha256_file(path)


def build_qualification(*, artifacts, run, evidence, run_root, producer_identity):
    insufficiency = {
        "kind": "vs02b-claim-insufficiency-v1",
        "status": "INSUFFICIENT",
        "reason": "claim_plane_not_integrated",
        "detail": ("No ClaimVerdict evaluated: claim plane not wired to run-owned "
                   "data in VS-02B. No CLAIMED status asserted."),
        "research_run_id": run["run"].research_run_id,
        "produced_at_utc": _utc_now(),
    }
    insufficiency_fp = _sha256_text(json.dumps(insufficiency, sort_keys=True))
    _write_json(run_root / "claim_insufficiency.json", insufficiency)
    entries = {name: (str(path), _sha256_file(path)) for name, path in artifacts.items()}
    no_unit_identity = _sha256_text(json.dumps(
        {"kind": "vs02b-no-unit-identity-v1", "ref": RESEARCH_UNIT_REF}, sort_keys=True))
    result = build_qualification_result(
        research_unit_ref=RESEARCH_UNIT_REF,
        research_unit_identity_sha256=no_unit_identity,
        research_unit_lock_sha256=run["lock_sha"],
        hypothesis_ref=HYPOTHESIS_ID,
        evaluation_contract_ref=_evaluation_contract_ref(run_root, run),
        claim_verdict_fingerprint=insufficiency_fp,
        claim_status="INSUFFICIENT",
        criterion_artifacts=entries,
        evidence_refs={"measured": evidence["identity"].evidence_identity_fingerprint},
        producer_identity=producer_identity,
        produced_at_utc=_utc_now(),
    )
    if result is None:
        raise FoundationRunError("FOUNDATION_QUALIFICATION_INVALID")
    _write_json(run_root / "qualification.json", json.loads(result.model_dump_json()))
    return result


async def run_foundation(config, *, source=None, bars=None, requirements_path=None):
    from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry

    hypothesis = HypothesisRegistry().get(HYPOTHESIS_ID)
    if hypothesis is None:
        raise FoundationRunError("FOUNDATION_HYPOTHESIS_MISSING")
    run_root = Path(config.run_root)
    intent = ResearchIntent(
        hypothesis_id=HYPOTHESIS_ID,
        symbol=config.symbol,
        timeframe=config.timeframe,
        bars=config.bars,
        run_root=run_root,
        producer_identity=config.producer_identity,
    )
    if bars is None:
        entry = await canonical_research_entry(intent, source=source,
                                                 requirements_path=requirements_path)
        bars = entry.bars
        dataset = {"dataset_ref": entry.dataset_ref}
        built = {
            "run": entry.run,
            "sequence": entry.sequence,
            "dataset_identity": entry.dataset_identity,
            "hypothesis_identity": entry.hypothesis_identity,
            "lock_sha": entry.lock_sha,
        }
    else:
        provider_id = str(getattr(source, "source_id", "") or "") or None
        dataset = persist_dataset(bars, run_root=run_root, intent=intent)
        built = build_entry_run(dataset=dataset, run_root=run_root, intent=intent,
                                bars=bars, provider_id=provider_id,
                                requirements_path=requirements_path)
    points = measure_oos(bars, config=config)
    produced = build_evidence(points, run=built, dataset_ref=dataset["dataset_ref"], config=config)
    _write_json(run_root / "evidence" / "alpha_evidence.json", {
        "evidence": produced["evidence"].to_dict(),
        "record": produced["record"],
        "long_stats": produced["stats"]["long"],
        "short_stats": produced["stats"]["short"],
    })
    _write_json(run_root / "evidence_identity.json",
                json.loads(produced["identity"].model_dump_json()))
    artifacts = build_criterion_artifacts(points, run=built, dataset_ref=dataset["dataset_ref"],
                                          run_root=run_root, cost_bps=config.cost_bps)
    qualification = build_qualification(artifacts=artifacts, run=built, evidence=produced,
                                        run_root=run_root, producer_identity=config.producer_identity)
    manifest = {
        "kind": "vs02b-run-manifest-v1",
        "protocol": RUN_PROTOCOL_VERSION,
        "hypothesis": {"id": HYPOTHESIS_ID, "name": hypothesis.name},
        "research_unit_ref": RESEARCH_UNIT_REF,
        "research_run_id": built["run"].research_run_id,
        "dataset_ref": dataset["dataset_ref"],
        "bars": len(bars),
        "oos_points": len(points),
        "net_edge_bps": float(produced["evidence"].net_edge_bps),
        "ci_low_bps": float(produced["evidence"].ci_low),
        "sample_n": produced["evidence"].sample_count,
        "qualification_status": qualification.qualification_status,
        "candidate": "NOT_CREATED (qualification INSUFFICIENT, spec 10)",
        "evidence_package": "NOT_BUILT (no candidate)",
        "certification": "NOT_RUN (no package)",
        "economic_binding": "NOT_PRODUCIBLE (zero fills, honest)",
    }
    _write_json(run_root / "run_manifest.json", manifest)
    return {"config": config, "bars": bars, "points": points, "run": built,
            "evidence": produced, "artifacts": artifacts,
            "qualification": qualification, "manifest": manifest}














