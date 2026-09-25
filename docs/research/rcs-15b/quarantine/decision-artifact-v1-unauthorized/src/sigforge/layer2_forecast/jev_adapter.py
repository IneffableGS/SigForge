"""ForecastArtifact -> Jev State adapter + Jev request builder (RCS-16).

Canonical boundary: RawForecast NEVER enters Jev; only a canonical
ForecastArtifact (RCS-14b contract) is projected into a Jev State.
Temporal rule: every state row must have availability <= as_of.
PT chain: T_exchange <= T_available <= T_jev_request <= T_jev_response <= T_entry.
"""

from __future__ import annotations

import json
from typing import Any

from sigforge.contracts.decision_artifact import (
    canonical_json,
    sha256_hex,
)

QUESTION_SCHEMA_VERSION = "jev-validation-q-v1"


def build_jev_state(
    *,
    forecast_artifact: dict[str, Any],
    research_context: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    """Project a canonical ForecastArtifact into a Jev state (no trade semantics).

    availability: the ForecastArtifact carries data_availability_timestamp and
    as_of; the caller must guarantee availability <= as_of (fail-closed here).
    """
    avail = str(forecast_artifact.get("data_availability_timestamp", ""))
    as_of = str(forecast_artifact.get("as_of", ""))
    if not avail or not as_of:
        raise ValueError("FORECAST_ARTIFACT_MISSING_TEMPORAL_FIELDS")
    if avail > as_of:
        raise ValueError("LOOK_AHEAD:availability>as_of")
    state = {
        "forecast_artifact_ref": forecast_artifact.get("forecast_id", ""),
        "forecast_fingerprint": forecast_artifact.get("forecast_fingerprint", ""),
        "symbol": forecast_artifact.get("symbol", ""),
        "venue": forecast_artifact.get("venue", ""),
        "frequency": forecast_artifact.get("forecast_frequency", ""),
        "as_of": as_of,
        "data_availability_timestamp": avail,
        "forecast_horizon": forecast_artifact.get("forecast_horizon"),
        "forecast_summary": {
            "forecast_value": forecast_artifact.get("forecast_value"),
            "forecast_direction": forecast_artifact.get("forecast_direction"),
        },
        "research_context": research_context,
    }
    fp = sha256_hex(canonical(state))
    return state, fp


QUESTION_SCHEMA_VERSION_V1 = QUESTION_SCHEMA_VERSION


def build_question_schema() -> tuple[dict[str, Any], str]:
    """Frozen validation question schema (research semantics only)."""
    questions = {
        "evidence_consistency": {
            "type": "score",
            "instructions": "How consistent are the research context fields in this state with each other?",
            "criteria": [
                "Inconsistent or incomplete",
                "Partially consistent",
                "Fully consistent and coherent",
            ],
        },
        "evidence_sufficiency": {
            "type": "noul",
            "instructions": "Does this state contain a forecast artifact reference and sufficient research context for a validation decision?",
        },
        "context_fit": {
            "type": "choice",
            "instructions": "Which category best describes this state?",
            "criteria": {
                "supportive": "Complete forecast artifact with consistent context",
                "neutral": "Forecast present but context minimal",
                "adverse": "Missing or contradictory context",
            },
        },
    }
    schema = {
        "schema_version": QUESTION_SCHEMA_VERSION_V1,
        "questions": questions,
    }
    fp = sha256_hex(canonical(schema))
    return questions, fp


def build_jev_request(
    *,
    model: str,
    state: dict[str, Any],
    questions: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    req = {"model": model, "state": state, "questions": questions}
    return req, sha256_hex(canonical(req))
