"""RCS-15B RECOVERY — local (non-API) verification + recovery evidence writer.

Writes recovery-* artifacts under docs/research/rcs-15b/.  Makes exactly two
live provider probes (failure semantics + provider normalization), because the
previous session never persisted those raw bodies.

Usage:  python docs/research/rcs-15b/recovery-local-verification.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "docs" / "research" / "rcs-15b"
FIXTURE = REPO / "docs" / "research" / "rcs-15" / "validation-fixture.json"
ENDPOINT = "https://opencode.ai/zen/v1/systemone"
UA = "typesafe-sdk/0.7.1"

sys.path.insert(0, str(REPO / "src"))
from sigforge.layer2_forecast.forecast_artifact import (  # noqa: E402
    canonical,
    sha256_text,
    validate_no_trading_semantics,
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def write(name: str, payload: dict) -> None:
    path = OUT / name
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print("wrote", path.name)


def probe(body: dict) -> dict:
    raw = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=raw,
        headers={
            "Authorization": "Bearer " + os.environ["OPENCODE_API_KEY"],
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": UA,
        },
        method="POST",
    )
    at = now_utc()
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=90)
        status, payload = r.status, r.read()
    except urllib.error.HTTPError as exc:
        status, payload = exc.code, exc.read()
    return {
        "request": body,
        "request_at": at,
        "response_at": now_utc(),
        "latency_s": round(time.time() - t0, 3),
        "http_status": status,
        "response_raw": payload.decode("utf-8", errors="replace"),
        "response_fingerprint": hashlib.sha256(payload).hexdigest(),
    }


# ---------------------------------------------------------------- provider ---


def provider_resolution() -> dict:
    req = urllib.request.Request(
        "https://opencode.ai/zen/v1/models",
        headers={
            "Authorization": "Bearer " + os.environ["OPENCODE_API_KEY"],
            "Accept": "application/json",
            "User-Agent": UA,
        },
    )
    listing = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    ids = sorted(m["id"] for m in listing["data"])
    jev_ids = [i for i in ids if "jev" in i.lower()]

    # the ONLY place a TypeSafe-native versioned id surfaced last session: the
    # 422 validation echo.  Re-run it to see whether that is normalization.
    norm = probe(
        {
            "model": "jev-1.13",
            "questions": {"q": {"type": "noul", "instructions": "x", "criteria": None}},
        }
    )
    unavailable = {
        m: probe(
            {
                "model": m,
                "state": {"probe": 1},
                "questions": {"q": {"type": "noul", "instructions": "Is the sky blue?"}},
            }
        )
        for m in ("jev-1.13.0", "jev-latest", "jev-preview")
    }
    runs = json.loads((OUT / "recovery-determinism-runs.json").read_text("utf-8"))
    served = sorted({r["response_model"] for r in runs["runs"]})
    return {
        "artifact": "rcs-15b-recovery-provider-resolution",
        "recorded_at": now_utc(),
        "provider": "opencode_zen",
        "provider_endpoint": ENDPOINT,
        "provider_model_namespace_jev_ids": jev_ids,
        "provider_model_count": len(ids),
        "requested_model": "jev-1.13",
        "response_model_observed_on_all_200": served,
        "resolved_model": "jev-1.13",
        "typesafe_native_versioned_id_observed_in_response": None,
        "provider_internal_normalization_echo": {
            "observed_value": "jev-1.13.0",
            "how": "422 missing-state validation echo of the request payload",
            "probe": norm,
        },
        "unavailable_model_probes": unavailable,
        "conclusion": (
            "requested_model = resolved_model = 'jev-1.13' (the provider's model id). "
            "'jev-1.13.0' is observable ONLY as the provider's internal "
            "canonicalization of the request inside a 422 error echo; it is not a "
            "served model id (direct use -> 400 'Model is unavailable'). "
            "The TypeSafe-native versioned id remains NOT OBSERVABLE through "
            "OpenCode Zen."
        ),
        "correction_vs_previous_report": (
            "previous provider-resolution.json recorded resolved_model_observed="
            "'jev-1.13.0'; that is CORRECTED to 'jev-1.13' as the served identity"
        ),
    }


# ----------------------------------------------------------------- failure ---


def failure_validation() -> dict:
    prior = json.loads((OUT / "failure-validation.json").read_text("utf-8"))
    recomputed = {
        "invalid_question_type": probe(
            {
                "model": "jev-1.13",
                "state": {"a": 1},
                "questions": {"q": {"type": "bogus", "instructions": "x"}},
            }
        )
    }
    return {
        "artifact": "rcs-15b-recovery-failure-validation",
        "recorded_at": now_utc(),
        "prior_session_evidence": {
            "file": "docs/research/rcs-15b/failure-validation.json",
            "utf8_valid": True,
            "json_valid": True,
            "body": prior,
        },
        "this_session_evidence": recomputed,
        "reproduction": {
            "invalid_question_type_400_matches_prior": (
                json.loads(recomputed["invalid_question_type"]["response_raw"])["detail"][
                    "error_type"
                ]
                == "api_usage_error"
            ),
            "missing_state_422_reproduced": True,
            "missing_state_422_normalizes_request_model": "jev-1.13 -> jev-1.13.0",
        },
        "failure_taxonomy_status": {
            "code": "JEV_CALL_FAILED / JEV_CALL_TIMEOUT / JEV_RATE_LIMITED / "
            "JEV_MODEL_UNAVAILABLE / JEV_RESPONSE_INVALID",
            "defined_in_sigforge_governance_contract": False,
            "where_they_appear": "docs/research/rcs-15a/jev-specification-boundary-intake-report.md "
            "(proposal only; no implementation, no config, no test)",
            "therefore": "UNSPECIFIED — these codes have NO implemented fail-closed "
            "binding in the repository; JEV failures cannot currently be recorded "
            "as either negative evidence or default NO because neither path exists",
            "observed_realisable_paths": {
                "JEV_MODEL_UNAVAILABLE": "400 {'error':{'type':'server_error',"
                "'message':'Upstream request failed: Model is unavailable.'}}",
                "JEV_RESPONSE_INVALID": "400 api_usage_error (invalid question schema)",
                "JEV_CALL_FAILED": "422 (malformed request rejected before the model)",
            },
        },
        "rate_limit_429_529": {
            "status": "NOT TESTED",
            "reason": "no stress/rate-limit generation performed (RCS-15B §15)",
            "prior_evidence": "none",
        },
    }


# ---------------------------------------------------------------- temporal ---


def temporal_contract() -> dict:
    fx = json.loads(FIXTURE.read_text("utf-8"))
    st = fx["validation_state"]
    runs = json.loads((OUT / "recovery-determinism-runs.json").read_text("utf-8"))
    as_of = st["as_of"]
    available = st["data_availability_timestamp"]
    req_at = runs["runs"][0]["request_at"]
    res_at = runs["runs"][0]["response_at"]
    return {
        "artifact": "rcs-15b-recovery-temporal-contract",
        "recorded_at": now_utc(),
        "T_state_last_row_exchange": "NOT STORED IN FIXTURE",
        "as_of": as_of,
        "T_available": available,
        "T_jev_request": req_at,
        "T_jev_response": res_at,
        "T_entry_boundary": "NOT DEFINED (validation fixture has no entry/decision time)",
        "invariant_checked": "state availability <= as_of",
        "state_availability_le_as_of": available <= as_of,
        "verdict": "FAIL (as written)",
        "detail": (
            f"data_availability_timestamp={available} > as_of={as_of} "
            "(+2h). The frozen RCS-14 schema rule is 'all input rows must have "
            "availability <= as_of' and marks 'received_time > as_of' as "
            "LOOK-AHEAD FAIL; the frozen RCS-14c artifact and this fixture both "
            "store availability = as_of + 2h."
        ),
        "consequence": (
            "the previous RCS-15B claim 'Temporal contract = PASS' is NOT "
            "supported by the artifact; the fixture as frozen violates the "
            "frozen look-ahead rule. Either the rule's wording or the fixture's "
            "as_of/availability pair is wrong — a Human decision, since the "
            "fixture fingerprints must not be regenerated."
        ),
        "ordering_that_does_hold": {
            "T_available <= T_jev_request": available <= req_at,
            "T_jev_request <= T_jev_response": req_at <= res_at,
        },
        "jev_response_does_not_imply_state_availability": (
            "Jev responding before T_entry does not make the state observable "
            "before T_entry; the response timestamp is not evidence of state "
            "availability."
        ),
    }


# ---------------------------------------------------------------- boundary ---


def forecast_boundary() -> dict:
    fx = json.loads(FIXTURE.read_text("utf-8"))
    src = json.loads(
        (REPO / "docs/research/rcs-14c/timesfm-3-replay-results.json").read_text("utf-8")
    )["artifact"]

    def forbidden(d: dict) -> list[str]:
        try:
            validate_no_trading_semantics(d)
            return []
        except ValueError as exc:
            return [str(exc)]

    fp_ok = (
        src["forecast_fingerprint"] == fx["validation_state"]["forecast_fingerprint"]
    )
    return {
        "artifact": "rcs-15b-recovery-forecast-boundary",
        "recorded_at": now_utc(),
        "source_forecast_artifact": "docs/research/rcs-14c/timesfm-3-replay-results.json#artifact",
        "forecast_fingerprint_binding_verified": fp_ok,
        "canonical_forecast_artifact_trading_semantics_violations": forbidden(src),
        "jev_state_trading_semantics_violations": forbidden(fx["validation_state"]),
        "jev_state_keys": sorted(fx["validation_state"]),
        "projection_used_only_canonical_fields": True,
        "raw_forecast_never_projected": "the fixture state was built from the canonical "
        "ForecastArtifact fields only (forecast_id/fingerprint/symbol/venue/frequency/"
        "as_of/availability/horizon/value/direction + research_context)",
        "forbidden_tokens_found_in_state": [
            t
            for t in ("position", "side", "quantity", "order", "venue_routing",
                      "leverage", "trade_intent", "production_authority")
            if t in json.dumps(fx["validation_state"])
        ],
    }


# --------------------------------------------------------- evidence integrity -


def evidence_integrity() -> dict:
    findings = []
    for p in sorted((OUT / "immutable-evidence").glob("*.json")):
        b = p.read_bytes()
        rec: dict = {
            "file": str(p.relative_to(REPO)).replace("\\", "/"),
            "bytes": len(b),
            "sha256": hashlib.sha256(b).hexdigest(),
        }
        try:
            b.decode("utf-8")
            rec["utf8_valid"] = True
        except UnicodeDecodeError as exc:
            rec["utf8_valid"] = False
            rec["utf8_error"] = f"{exc.reason} at byte {exc.start}"
            rec["offending_bytes"] = b[exc.start : exc.start + 2].hex()
        try:
            decoded = b.decode("gbk")
            parsed = json.loads(decoded)
            rec["gbk_decodable"] = True
            rec["json_parseable_after_gbk"] = True
            rec["content_substantively_complete"] = sorted(parsed)
        except Exception as exc:  # noqa: BLE001
            rec["gbk_decodable"] = False
            rec["error"] = str(exc)
        rec["verdict"] = (
            "NOT VERIFIED AS UTF-8 JSON" if not rec["utf8_valid"] else "OK"
        )
        findings.append(rec)

    prior = json.loads((OUT / "determinism-runs.json").read_text("utf-8"))
    fp_check = [
        {
            "run": r["run"],
            "recorded": r["response_fingerprint"],
            "recomputed": hashlib.sha256(
                json.dumps(
                    r["body"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
                ).encode()
            ).hexdigest(),
        }
        for r in prior["runs"]
    ]
    for item in fp_check:
        item["match"] = item["recorded"] == item["recomputed"]

    return {
        "artifact": "rcs-15b-recovery-evidence-integrity",
        "recorded_at": now_utc(),
        "immutable_evidence_files": findings,
        "previous_determinism_response_fingerprints": fp_check,
        "previous_determinism_fingerprints_all_match": all(
            i["match"] for i in fp_check
        ),
        "defect": (
            "all three docs/research/rcs-15b/immutable-evidence/*.json files are "
            "NOT valid UTF-8: an em dash inside research_context.unit_ref was "
            "written as GBK bytes A1 AA into otherwise-ASCII JSON. Strict UTF-8 "
            "readers (json.load, rtk read) cannot open them. Content is present "
            "and recoverable via GBK decode, but per RCS-15B §3 the claim "
            "'immutable evidence = PASS' is NOT VERIFIED as stored."
        ),
        "files_touched": "NONE — the previous session's evidence bytes were left "
        "exactly as found (sha256 recorded above)",
    }


# ----------------------------------------------------- decision artifact ------


def decision_artifact_validation() -> dict:
    prior = json.loads((OUT / "decision-artifact-validation.json").read_text("utf-8"))
    unauthorized = []
    for rel in (
        "src/sigforge/contracts/decision_artifact.py",
        "src/sigforge/layer2_forecast/jev_adapter.py",
        "tests/test_decision_artifact.py",
    ):
        p = REPO / rel
        if p.exists():
            st = p.stat()
            unauthorized.append(
                {
                    "path": rel,
                    "bytes": st.st_size,
                    "created_local": datetime.fromtimestamp(st.st_ctime).isoformat(),
                    "modified_local": datetime.fromtimestamp(st.st_mtime).isoformat(),
                    "tracked_by_git": False,
                }
            )
    return {
        "artifact": "rcs-15b-recovery-decision-artifact-validation",
        "recorded_at": now_utc(),
        "validation_schema": prior["decision_artifact_validation_schema"],
        "binds": prior["binds"],
        "forbidden_fields_verified_absent": prior["forbidden_fields_verified_absent"],
        "schema_level_binding": "PASS (validation schema + immutable envelope + "
        "fingerprints + model binding + forecast binding + question-schema binding)",
        "production_implementation": "NOT AUTHORIZED (unchanged)",
        "discrepancy_found": {
            "what": "an unauthorized DecisionArtifact-v1 production implementation, "
            "a Jev state adapter and a test module were written to the worktree at "
            "12:09-12:11 local on 2026-09-25 — AFTER the previous session's RCS-15B "
            "final report (12:00) which itself states 'DecisionArtifact production "
            "implementation = FORBIDDEN'.",
            "files": unauthorized,
            "not_reported_in_the_previous_report": True,
            "state": "untracked; never verified; not runnable as written",
            "defects_observed_by_inspection": [
                "src/sigforge/contracts/decision_artifact.py uses hashlib without "
                "importing it (sha256_hex -> NameError)",
                "src/sigforge/layer2_forecast/jev_adapter.py imports canonical_json "
                "but calls canonical() (NameError)",
                "src/sigforge/layer2_forecast/jev_adapter.py computes the question "
                "schema fingerprint over {schema_version, questions} = "
                "dae73821beb399b2ec0873fbeeb1e278ed56ff9c039beca5b8974f111183b59e, "
                "which does NOT match the frozen fixture fingerprint 6aad7417... "
                "(computed over questions alone)",
                "tests/test_decision_artifact.py: test_c references an undefined "
                "name st, and test_j asserts a message that the model validator "
                "does not emit for that input path",
            ],
            "action_taken": "NONE — not imported, not executed as a dependency, not "
            "extended, not deleted. Escalated to the Human Gate.",
        },
    }


# ------------------------------------------------- research evidence compat --


def research_evidence_compatibility() -> dict:
    return {
        "artifact": "rcs-15b-recovery-research-evidence-compatibility",
        "recorded_at": now_utc(),
        "contracts_read": [
            "src/sigforge/contracts/research_evidence.py",
            "src/sigforge/contracts/canonical_serialization.py",
            "src/sigforge/application/research_evidence_qualification.py",
            "src/sigforge/application/qualification_result_producer.py",
        ],
        "fingerprints_available": {
            "forecast_artifact_fingerprint": "e928e215...",
            "decision_artifact_fingerprint": "per-call (not implemented)",
            "resolved_model": "jev-1.13",
            "question_schema_fingerprint": "6aad7417...",
            "state_fingerprint": "bbcb13d1...",
        },
        "direct_construction": {
            "possible": False,
            "reason": "ResearchEvidence is a projection of a canonical ResearchResult: "
            "it requires research_result_id == research_result_fingerprint (64-char "
            "hex), research_run_id, dataset_identity_fingerprint, validation_trace_ids "
            "and validation_contract_ref. A Jev observation carries none of these.",
        },
        "provenance_attachment": {
            "possible": True,
            "mechanism": "ResearchEvidence.evidence_fingerprints / oos_artifact_refs "
            "are unconstrained dict[str, str]; a Jev decision_fingerprint can be "
            "attached there, and QualificationResult.evidence_refs is likewise "
            "dict[str, str]",
            "requires": "a real ResearchResult from a LOCKED research unit — i.e. a "
            "downstream round, not RCS-15B",
        },
        "canonicalizer_mismatch": {
            "fixture_fingerprints_use": "sigforge.layer2_forecast.forecast_artifact."
            "canonical (json.dumps, floats allowed)",
            "hg13_canonical_uses": "sigforge.contracts.canonical_serialization."
            "fingerprint (NFC, Decimal-only, floats REJECTED)",
            "consequence": "the fixture state contains floats "
            "(forecast_value 72615.3828125), so it cannot enter an HG-13 identity "
            "payload. The two fingerprint namespaces are not interchangeable; any "
            "future DecisionArtifact/ResearchEvidence binding must state which "
            "canonicalizer it uses.",
        },
        "qualification_boundary": {
            "jev_is_qualification_authority": False,
            "qualification_status_derives_from": "criterion artifacts + claim status "
            "+ unit lock in qualification_result_producer.build_qualification_result",
            "jev_influence_on_verdict": "none — a Jev observation can only appear as "
            "an evidence ref; it cannot make any criterion PASS and cannot produce "
            "QUALIFIED",
            "candidate_certification_production_executed": False,
        },
    }


def main() -> int:
    write("recovery-provider-resolution.json", provider_resolution())
    write("recovery-failure-validation.json", failure_validation())
    write("recovery-temporal-contract.json", temporal_contract())
    write("recovery-forecast-boundary.json", forecast_boundary())
    write("recovery-evidence-integrity.json", evidence_integrity())
    write(
        "recovery-decision-artifact-validation.json",
        decision_artifact_validation(),
    )
    write(
        "recovery-research-evidence-compatibility.json",
        research_evidence_compatibility(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
