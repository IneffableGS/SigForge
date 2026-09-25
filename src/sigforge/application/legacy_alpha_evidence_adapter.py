"""Explicit, lossless compatibility adapter for legacy AlphaEvidence."""

from __future__ import annotations

from typing import Any

from sigforge.contracts.research_evidence import ResearchEvidence


class LegacyAlphaEvidenceMigrationError(RuntimeError):
    """Legacy evidence cannot be losslessly bound to a ResearchResult."""


def adapt_legacy_alpha_evidence(
    evidence: Any,
    *,
    research_result_id: str,
    result_store: Any,
    producer_identity: str,
    produced_at_utc: str = "",
) -> ResearchEvidence:
    if not str(research_result_id or "").strip():
        raise LegacyAlphaEvidenceMigrationError("RESEARCH_RESULT_REF_MISSING")
    try:
        result = result_store.find_by_id(research_result_id)
    except Exception as exc:  # noqa: BLE001
        raise LegacyAlphaEvidenceMigrationError("RESEARCH_RESULT_UNRESOLVED") from exc
    if result.research_result_id != research_result_id:
        raise LegacyAlphaEvidenceMigrationError("RESEARCH_RESULT_ID_MISMATCH")

    if str(getattr(evidence, "hypothesis_id", "")) != result.hypothesis_ref:
        raise LegacyAlphaEvidenceMigrationError("HYPOTHESIS_BINDING_MISMATCH")
    fingerprints = dict(getattr(evidence, "evidence_fingerprints", {}) or {})
    trace = str(fingerprints.get("validation_trace_id") or "")
    if trace and trace not in result.validation_trace_ids:
        raise LegacyAlphaEvidenceMigrationError("VALIDATION_TRACE_MISMATCH")
    if not trace:
        raise LegacyAlphaEvidenceMigrationError("VALIDATION_TRACE_MISSING")
    provenance = dict(getattr(evidence, "provenance", {}) or {})
    source = str(provenance.get("window_returns_source") or "")
    if not source or not result.window_returns_source or source != result.window_returns_source:
        raise LegacyAlphaEvidenceMigrationError("WINDOW_SOURCE_MISMATCH")
    try:
        sample_count = int(getattr(evidence, "sample_count", -1))
    except (TypeError, ValueError) as exc:
        raise LegacyAlphaEvidenceMigrationError("SAMPLE_COUNT_MISMATCH") from exc
    if sample_count != result.sample_count:
        raise LegacyAlphaEvidenceMigrationError("SAMPLE_COUNT_MISMATCH")

    metrics = dict(result.edge_metrics or {})
    for name in ("edge_bps", "gross_edge_bps", "net_edge_bps", "tca_bps"):
        if name in metrics:
            try:
                if float(getattr(evidence, name)) != float(metrics[name]):
                    raise LegacyAlphaEvidenceMigrationError(f"MEASUREMENT_{name.upper()}_MISMATCH")
            except (TypeError, ValueError) as exc:
                raise LegacyAlphaEvidenceMigrationError(
                    f"MEASUREMENT_{name.upper()}_MISMATCH"
                ) from exc
    try:
        return ResearchEvidence.from_research_result(
            result,
            producer_identity=producer_identity,
            produced_at_utc=produced_at_utc,
        )
    except Exception as exc:  # noqa: BLE001
        raise LegacyAlphaEvidenceMigrationError("RESEARCH_EVIDENCE_INVALID") from exc
