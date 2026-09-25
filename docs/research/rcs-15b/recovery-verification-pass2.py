"""RCS-15B recovery — independent verification pass 2 (read-only, NO API calls).

Re-derives every claim the recovery session wrote to docs/research/rcs-15b/ from the
bytes on disk. It never contacts the provider, never imports product code except the
frozen canonicalizer, and writes exactly one new artifact:

    docs/research/rcs-15b/recovery-verification-pass2.json

Usage:  python docs/research/rcs-15b/recovery-verification-pass2.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RCS15 = REPO / "docs" / "research" / "rcs-15"
RCS14C = REPO / "docs" / "research" / "rcs-14c"
OUT = REPO / "docs" / "research" / "rcs-15b"
EVID = OUT / "immutable-evidence"
REVID = OUT / "recovery-immutable-evidence"

sys.path.insert(0, str(REPO / "src"))
from sigforge.layer2_forecast.forecast_artifact import (  # noqa: E402
    FORBIDDEN_FIELDS,
    canonical,
    sha256_text,
)

CHECK: dict = {"artifact": "rcs-15b-recovery-verification-pass2", "findings": {}}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_fixture() -> dict:
    fx = read_json(RCS15 / "validation-fixture.json")
    state, questions = fx["validation_state"], fx["questions"]
    state_fp, qsfp = sha256_text(canonical(state)), sha256_text(canonical(questions))
    art = read_json(RCS14C / "timesfm-3-replay-results.json")["artifact"]
    forbidden_in_state = sorted(FORBIDDEN_FIELDS & set(state))
    out = {
        "state_fingerprint_match": state_fp == fx["state_fingerprint"],
        "question_schema_fingerprint_match": qsfp == fx["question_schema_fingerprint"],
        "forecast_fingerprint_binding_match": (
            art["forecast_fingerprint"] == state["forecast_fingerprint"]
        ),
        "canonicalizer": "sigforge.layer2_forecast.forecast_artifact.canonical",
        "forbidden_fields_in_state": forbidden_in_state,
        "temporal": {
            "artifact_as_of": art["as_of"],
            "artifact_data_availability_timestamp": art["data_availability_timestamp"],
            "fixture_as_of": state["as_of"],
            "fixture_data_availability_timestamp": state["data_availability_timestamp"],
            "availability_le_as_of": (
                state["data_availability_timestamp"] <= state["as_of"]
                and art["data_availability_timestamp"] <= art["as_of"]
            ),
        },
    }
    return out


def check_previous_evidence() -> dict:
    """The previous session's immutable evidence: are the bytes readable evidence?"""
    files: dict = {}
    for name in ("choice-validation.json", "score-validation.json", "noul-smoke.json"):
        raw = (EVID / name).read_bytes()
        rec = {"bytes": len(raw), "sha256": sha256_bytes(raw)}
        rec["utf8_valid"] = True
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            rec["utf8_valid"] = False
            rec["utf8_error"] = f"{exc.reason} at byte {exc.start}"
            rec["offending_bytes_hex"] = raw[exc.start:exc.start + 2].hex()
            rec["gbk_decodable"] = True
            try:
                parsed = json.loads(raw.decode("gbk"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc2:
                rec["gbk_decodable"] = False
                rec["gbk_error"] = str(exc2)
                parsed = None
            if isinstance(parsed, dict):
                rec["json_parseable_after_gbk"] = True
                rec["recoverable_keys"] = sorted(parsed)
                rec["body_http_status"] = parsed.get("http_status")
                rec["body_model"] = (parsed.get("response") or {}).get("model")
        files[name] = rec
    return {"verdict": "NOT VERIFIED AS UTF-8 JSON" if any(
        not f["utf8_valid"] for f in files.values()
    ) else "VERIFIED", "files": files}


REQUIRED_ENVELOPE_KEYS = (
    "provider", "provider_endpoint", "requested_model", "response_model",
    "resolved_model", "request", "state", "state_fingerprint", "questions",
    "question_schema_fingerprint", "request_fingerprint", "request_at",
    "response_at", "http_status", "latency_s", "response_raw",
    "response_fingerprint",
)


def check_recovery_evidence() -> dict:
    fx = read_json(RCS15 / "validation-fixture.json")
    recorded = {
        r["run"]: r
        for r in read_json(OUT / "recovery-determinism-runs.json")["runs"]
    }
    runs: dict = {}
    for tag in ("A", "B", "C"):
        env = read_json(REVID / f"{tag}.json")
        raw = env["response_raw"].encode("utf-8")
        parsed = json.loads(env["response_raw"])
        obs = env.get("observations") or {}
        probs = [
            (k, v["probability_sum"], v["probability_normalized"])
            for k, v in obs.items() if "probability_sum" in v
        ]
        runs[tag] = {
            "missing_required_keys": [k for k in REQUIRED_ENVELOPE_KEYS if k not in env],
            "response_fingerprint_recomputed": sha256_bytes(raw),
            "response_fingerprint_recorded": env["response_fingerprint"],
            "response_fingerprint_match": sha256_bytes(raw) == env["response_fingerprint"],
            "http_status": env["http_status"],
            "response_model": parsed.get("model"),
            "state_fingerprint_match": env["state_fingerprint"] == fx["state_fingerprint"],
            "question_schema_fingerprint_match": (
                env["question_schema_fingerprint"] == fx["question_schema_fingerprint"]
            ),
            "request_questions_equal_frozen_schema": env["questions"] == fx["questions"],
            "request_state_equal_frozen_state": env["state"] == fx["validation_state"],
            "observations": {
                k: {kk: vv for kk, vv in v.items() if kk != "probabilities"}
                for k, v in obs.items()
            },
            "probability_sums": probs,
            "matches_determinism_record": (
                recorded[tag]["response_fingerprint"] == env["response_fingerprint"]
                and recorded[tag]["http_status"] == env["http_status"]
            ),
        }
    identical = len({r["response_fingerprint_recomputed"] for r in runs.values()}) == 1
    return {
        "response_fingerprints_identical": identical,
        "classification": (
            "A DETERMINISTIC REPLAY GUARANTEED" if identical
            else "B REPLAY POSSIBLE BUT NON-DETERMINISTIC"
        ),
        "runs": runs,
    }


def check_unauthorized_files() -> dict:
    paths = {
        "decision_artifact": REPO / "src" / "sigforge" / "contracts" / "decision_artifact.py",
        "jev_adapter": REPO / "src" / "sigforge" / "layer2_forecast" / "jev_adapter.py",
        "test_decision_artifact": REPO / "tests" / "test_decision_artifact.py",
    }
    out: dict = {}
    for name, path in paths.items():
        text = path.read_text(encoding="utf-8")
        rec = {"path": str(path.relative_to(REPO)).replace("\\", "/"),
               "bytes": len(text.encode("utf-8"))}
        if name == "decision_artifact":
            rec["imports_hashlib"] = "import hashlib" in text
            rec["uses_hashlib"] = "hashlib." in text
        if name == "jev_adapter":
            rec["imports_canonical_name"] = "canonical," in text or " canonical\n" in text
            rec["calls_canonical_but_may_only_import_canonical_json"] = (
                "canonical_json" in text and "canonical(" in text
            )
        if name == "test_decision_artifact":
            rec["mentions_undefined_st"] = "st." in text
            rec["binds_st"] = "\nst = " in text or " st = " in text
        out[name] = rec
    return out


def main() -> int:
    CHECK["findings"]["fixture"] = check_fixture()
    CHECK["findings"]["previous_immutable_evidence"] = check_previous_evidence()
    CHECK["findings"]["recovery_immutable_evidence"] = check_recovery_evidence()
    CHECK["findings"]["unauthorized_worktree_files"] = check_unauthorized_files()
    (OUT / "recovery-verification-pass2.json").write_text(
        json.dumps(CHECK, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    f = CHECK["findings"]
    print("fixture fp:", f["fixture"]["state_fingerprint_match"],
          f["fixture"]["question_schema_fingerprint_match"],
          "| forecast binding:", f["fixture"]["forecast_fingerprint_binding_match"])
    print("fixture availability<=as_of:", f["fixture"]["temporal"]["availability_le_as_of"])
    print("previous evidence verdict:", f["previous_immutable_evidence"]["verdict"])
    print("recovery A/B/C fingerprints identical:",
          f["recovery_immutable_evidence"]["response_fingerprints_identical"])
    print("wrote recovery-verification-pass2.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
