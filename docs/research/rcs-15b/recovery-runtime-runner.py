"""RCS-15B RECOVERY — Jev runtime validation runner (read-only w.r.t. product code).

Reuses the FROZEN fixture docs/research/rcs-15/validation-fixture.json and the
authorized OpenCode Zen provider.  Writes ONLY recovery-* artifacts under
docs/research/rcs-15b/.  No product code is imported except the canonical
serializer used by the fixture itself (layer2_forecast.forecast_artifact).

Immutable-observation storage policy (Human Decision D-JEV-11 = APPROVE-PROPOSAL,
2026-09-25): every successful call is stored at

    recovery-immutable-evidence/<request_fingerprint>/<response_fingerprint>.json

created with exclusive-create semantics, so a rerun can only ADD an observation and
can never replace one.  The retired fixed names {A,B,C}.json must not be used as an
observation identity again.  Request/response fingerprint definitions follow
D-JEV-10 = APPROVE-PROPOSAL (request = A, response = B); see
docs/research/rcs-15b/rcs-15b-decision-record-2026-09-25.md.

Usage:  python docs/research/rcs-15b/recovery-runtime-runner.py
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
EVID = OUT / "recovery-immutable-evidence"
FIXTURE = REPO / "docs" / "research" / "rcs-15" / "validation-fixture.json"

PROVIDER = "opencode_zen"
ENDPOINT = "https://opencode.ai/zen/v1/systemone"
REQUESTED_MODEL = "jev-1.13"  # provider model id (/v1/models); NOT an alias
UA = "typesafe-sdk/0.7.1"

sys.path.insert(0, str(REPO / "src"))
from sigforge.layer2_forecast.forecast_artifact import (  # noqa: E402
    canonical,
    sha256_text,
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer " + os.environ["OPENCODE_API_KEY"],
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": UA,
    }


def post(body: dict, *, url: str = ENDPOINT, timeout: int = 90) -> dict:
    raw = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=raw, headers=_headers(), method="POST")
    request_at = now_utc()
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        status, payload = r.status, r.read()
    except urllib.error.HTTPError as exc:
        status, payload = exc.code, exc.read()
    latency = round(time.time() - t0, 3)
    return {
        "status": status,
        "latency_s": latency,
        "request_at": request_at,
        "response_at": now_utc(),
        "raw": payload.decode("utf-8", errors="replace"),
        "raw_sha256": sha256_bytes(payload),
    }


def answers_digest(body: dict) -> dict:
    """Extract the primitive observations + probability/confidence checks."""
    out: dict = {}
    for name, a in (body.get("answers") or {}).items():
        rec = {"type": a.get("type")}
        for key in ("choice", "score", "noul"):
            if key in a:
                rec[key] = a[key]
        probs = a.get("probabilities")
        if isinstance(probs, dict):
            rec["probabilities"] = probs
            vals = [float(v) for v in probs.values()]
            rec["probability_sum"] = round(sum(vals), 6)
            rec["probability_normalized"] = abs(sum(vals) - 1.0) < 1e-6
        if "confidence" in a:
            rec["confidence"] = a["confidence"]
        else:
            rec["confidence"] = None  # noul carries none (RCS-15A P0 fact)
        out[name] = rec
    return out


def observation_path(request_fingerprint: str, response_fingerprint: str) -> Path:
    """Identity-derived observation path (D-JEV-11): rerun can only add, never replace."""
    return EVID / request_fingerprint / f"{response_fingerprint}.json"


def main() -> int:
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = fx["validation_state"]
    questions = fx["questions"]

    state_fp = sha256_text(canonical(state))
    qsfp = sha256_text(canonical(questions))
    fingerprint_check = {
        "state_fingerprint_recomputed": state_fp,
        "state_fingerprint_fixture": fx["state_fingerprint"],
        "state_fingerprint_match": state_fp == fx["state_fingerprint"],
        "question_schema_fingerprint_recomputed": qsfp,
        "question_schema_fingerprint_fixture": fx["question_schema_fingerprint"],
        "question_schema_fingerprint_match": qsfp == fx["question_schema_fingerprint"],
        "canonicalizer": "sigforge.layer2_forecast.forecast_artifact.canonical",
    }

    EVID.mkdir(parents=True, exist_ok=True)
    runs = []
    request_fingerprint = ""
    for tag in ("A", "B", "C"):
        body = {"model": REQUESTED_MODEL, "state": state, "questions": questions}
        req_fp = sha256_text(canonical(body))
        request_fingerprint = req_fp
        call = post(body)
        envelope = {
            "artifact": "recovery-immutable-observation",
            "run": tag,
            "provider": PROVIDER,
            "provider_endpoint": ENDPOINT,
            "provider_user_agent": UA,
            "requested_model": REQUESTED_MODEL,
            "http_status": call["status"],
            "latency_s": call["latency_s"],
            "request_at": call["request_at"],
            "response_at": call["response_at"],
            "request": body,
            "request_fingerprint": req_fp,
            "state": state,
            "state_fingerprint": state_fp,
            "questions": questions,
            "question_schema_fingerprint": qsfp,
            "response_raw": call["raw"],
            "response_fingerprint": call["raw_sha256"],
            "response_fingerprint_definition": "sha256 over the verbatim response body bytes",
        }
        try:
            parsed = json.loads(call["raw"])
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            envelope["response_model"] = parsed.get("model")
            envelope["resolved_model"] = parsed.get("model")
            envelope["resolved_model_definition"] = (
                "the model id reported by the provider in the successful response "
                "body; for OpenCode Zen this is the provider's model id"
            )
            envelope["usage"] = parsed.get("usage")
            envelope["observations"] = answers_digest(parsed)
        path = observation_path(req_fp, call["raw_sha256"])
        envelope["observation_path"] = (
            str(path.relative_to(REPO)).replace("\\", "/")
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as handle:  # exclusive create
                handle.write(
                    json.dumps(envelope, ensure_ascii=False, indent=1) + "\n"
                )
            written = True
        except FileExistsError:
            # Same request+response identity already stored: keep the existing bytes.
            written = False
        runs.append(
            {
                "run": tag,
                "http_status": call["status"],
                "latency_s": call["latency_s"],
                "request_at": call["request_at"],
                "response_at": call["response_at"],
                "response_model": envelope.get("response_model"),
                "response_fingerprint": call["raw_sha256"],
                "response_fingerprint_definition": "sha256 over the verbatim response bytes (definition B)",
                "observations": envelope.get("observations"),
                "evidence_file": str(path.relative_to(REPO)).replace("\\", "/"),
                "evidence_written": written,
            }
        )
        print(f"run {tag}: {call['status']} model={envelope.get('response_model')} "
              f"fp={call['raw_sha256'][:16]} stored={written}")

    identical = len({r["response_fingerprint"] for r in runs}) == 1
    determinism = {
        "artifact": "rcs-15b-recovery-determinism-runs",
        "recorded_at": now_utc(),
        "provider": PROVIDER,
        "provider_endpoint": ENDPOINT,
        "requested_model": REQUESTED_MODEL,
        "state_fingerprint": state_fp,
        "question_schema_fingerprint": qsfp,
        "request_fingerprint": request_fingerprint,
        "condition": "same state + same question schema + same requested model + same provider",
        "run_count": len(runs),
        "response_fingerprints_identical": identical,
        "classification": (
            "A DETERMINISTIC REPLAY GUARANTEED"
            if identical
            else "B REPLAY POSSIBLE BUT NON-DETERMINISTIC"
        ),
        "immutable_evidence_strategy": "C HISTORICAL RESPONSE CAN BE IMMUTABLY PRESERVED",
        "runs": runs,
    }
    (OUT / "recovery-determinism-runs.json").write_text(
        json.dumps(determinism, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    (OUT / "recovery-fingerprint-verification.json").write_text(
        json.dumps(fingerprint_check, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print("identical:", identical, "| fingerprint match:",
          fingerprint_check["state_fingerprint_match"],
          fingerprint_check["question_schema_fingerprint_match"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
