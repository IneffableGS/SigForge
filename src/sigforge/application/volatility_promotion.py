"""Single prospective evaluation of the HAR volatility model and its paper promotion.

Owner decision 2026-10-26 ("允许运行前瞻检验，并按结果推进到 paper 一级"):

* while fewer than ``MIN_PROSPECTIVE_DAYS`` post-cutoff days exist per symbol,
  a run only reports EVIDENCE MISSING and writes nothing;
* the first run with enough days evaluates **once**: the verdict (PASS / FAIL)
  is written to ``prospective_verdict.json`` and every later run returns it
  unchanged, so the test cannot be repeated until it passes;
* PASS writes the paper-stage evidence (the backtest disclosure frozen at fit
  time + ``oos_ic``) and promotes through the canonical gate; FAIL promotes
  nothing. A refused promotion is recorded with the gate's reasons.

Paper is an evidence stage; nothing here wires the forecast into sizing.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer2_forecast.training.manifest import load_run_manifests
from sigforge.layer7_evolution.promotion import FileEvidenceProvider, PromotionRegistry, promote

MODEL_DIR = Path("models") / "volatility" / "har_rv"
EVIDENCE_ROOT = Path("promotion") / "evidence"
REGISTRY = Path("promotion") / "promotion_registry.db"
VERDICT_FILE = "prospective_verdict.json"
PROMOTED_BY = "scheduled vol_model_qualify advance (owner-approved 2026-10-26)"


def _manifest(data_dir: Path):
    manifests = load_run_manifests(data_dir / MODEL_DIR)
    if len(manifests) != 1:
        raise RuntimeError(f"expected exactly one HAR manifest in {data_dir / MODEL_DIR}, found {len(manifests)}")
    return manifests[0]


def advance(
    data_dir: str | Path,
    closes_by_symbol: dict[str, list[float]],
    ts_by_symbol: dict[str, list[str]],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    data_dir = Path(data_dir)
    verdict_path = data_dir / MODEL_DIR / VERDICT_FILE
    if verdict_path.is_file():
        return {"action": "already_evaluated", **json.loads(verdict_path.read_text(encoding="utf-8"))}

    manifest = _manifest(data_dir)
    artifact = json.loads((data_dir / MODEL_DIR / q.ARTIFACT_NAME).read_text(encoding="utf-8"))
    result = q.prospective_oos(artifact, closes_by_symbol, ts_by_symbol)
    if result["verdict"] == "EVIDENCE MISSING":
        return {"action": "waiting", "verdict": result["verdict"], "min_days_observed": result["min_days_observed"],
                "min_days": result["min_days"]}

    record: dict[str, Any] = {
        "model_id": manifest.model_id, "manifest_fingerprint": manifest.manifest_fingerprint,
        "evaluated_at": (now or datetime.now(timezone.utc)).isoformat(), "oos": result,
        "verdict": result["verdict"], "promotion": None,
    }
    if result["verdict"] == "PASS":
        frozen = json.loads((q.stage_dir(data_dir / EVIDENCE_ROOT, manifest.model_id, "backtest")
                             / "backtest_disclosure.json").read_text(encoding="utf-8"))
        paper_dir = q.write_stage_evidence(data_dir / EVIDENCE_ROOT, manifest, "paper",
                                           {"backtest_disclosure": frozen["data"], "oos_ic": result})
        verdict, receipt = promote(
            manifest.model_id, "paper",
            registry=PromotionRegistry(data_dir / REGISTRY),
            evidence_provider=FileEvidenceProvider(paper_dir),
            promoted_by=PROMOTED_BY,
            manifest_fingerprint=manifest.manifest_fingerprint,
        )
        record["promotion"] = {"allowed": verdict.allowed, "reasons": list(verdict.reasons),
                               "receipt_hash": getattr(receipt, "receipt_hash", None)}
    # Written last and only once: the single evaluation is final.
    verdict_path.write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    return {"action": "evaluated", **record}
