"""Read-only preflight for the registered CS-MAPT paired proposal."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.application.research_records import spec_sha256

REPO_ROOT = Path(__file__).resolve().parents[3]

_PROPOSAL = "config/research/cs_mapt_first_pair.json"
_SPEC_SHA = "7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40"


def _digest(path: Path, *, lf: bool) -> str:
    if lf:
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check_registered_pair(root: Path = REPO_ROOT, *, data_root: Path | None = None) -> dict:
    """No queue, write, market series, labels, or path supplied by the browser."""
    draft = json.loads((root / _PROPOSAL).read_bytes())
    fingerprint = spec_sha256(draft)
    if fingerprint != _SPEC_SHA:
        raise ValueError("PAIR_PROPOSAL_FINGERPRINT_MISMATCH")
    refs = draft["bindings"]
    inputs = dict(refs["components_lf_sha256"])
    for role in ("parent", "summary", "matrix"):
        inputs[refs[f"{role}_file"]] = refs[f"{role}_sha256"]

    def check_files(base: Path, manifest: dict, *, lf: bool) -> dict:
        checks = {}
        base = base.resolve(strict=True)
        for name, expected in manifest.items():
            path = (base / name).resolve()
            if not path.is_relative_to(base):
                checks[name] = "OUTSIDE_ROOT"
            elif not path.is_file():
                checks[name] = "MISSING"
            else:
                checks[name] = "MATCH" if _digest(path, lf=lf) == expected else "CHANGED"
        return checks

    repo_files = check_files(root, inputs, lf=True)
    artifacts = check_files(data_root, refs["artifacts"], lf=False) if data_root is not None else None
    return {
        "experiment_id": draft["experiment_id"],
        "revision": draft["revision"],
        "spec_sha256": fingerprint,
        "status": "BLOCKED_PROPOSAL_ONLY",
        "approval": draft["approval"],
        "run_status": "NOT_RUN",
        "configuration_ids": draft["budget"]["plan"],
        "risk_configurations": draft["budget"]["risk_configurations"],
        "trials_consumed": draft["budget"]["consumed"],
        "unbound": sorted(k for k, v in draft["missing_bindings"].items() if v is None),
        "repo_files": repo_files,
        "artifact_status": "NOT_CHECKED" if artifacts is None else
                           "MATCH" if all(v == "MATCH" for v in artifacts.values()) else "BLOCKED",
        "artifact_checks": artifacts,
        "execution_authorized": False,
    }


def inspect_cs_mapt_readiness(root: Path = REPO_ROOT) -> dict:
    """Detailed read-only status of the 17 pair bindings and L1/L2/L3 mode readiness."""
    from sigforge.application import cs_mapt_l1_job as l1j
    from sigforge.application import cs_mapt_pair_job as pairj

    pair = check_registered_pair(root)
    l1_proposal = None
    l1_error = None
    try:
        l1_proposal = l1j.load_l1_proposal(root)
    except (OSError, ValueError) as exc:
        l1_error = str(exc)

    # Classify each of the 17 original pair bindings honestly without modifying cs_mapt_first_pair.json.
    # Formal binding count remains 0/17 until owner signs manifests & external historical evidence is bound.
    engineering_ready = {
        "adapter": "ENGINEERING_READY (TimeVaryingEventAccount + paired_replay + replay_full_pair_folds + cs_mapt_pair_job)",
        "execution": "ENGINEERING_READY (DELAYED_OPEN_IOC/3 + time-varying rules/fees/tiered margin + funding settlement)",
        "model": "ENGINEERING_READY (multiscale_hourly/4 + A00/A02 paired_momentum + primary_statistics theta1..3)",
        "executable": "ENGINEERING_READY (scripts/research/research_run.py cs_mapt_pair / cs_mapt_l1 one-shot subprocess)",
        "single_run_receipt_contract": "ENGINEERING_READY (atomic claim dir + exploration ledger reservation + no-retry)",
    }
    external_evidence_blocked = {
        "pit": "EXTERNAL_EVIDENCE_BLOCKED (no public Binance historical index20 constituent timeline 2025-10-27..2026-09-26)",
        "instrument_identity_and_status": "PARTIAL_EXTERNAL_BLOCKED (FET 2023-01-17T02:30:14.970Z first trade confirmed; 2024 ASI mapping & full 20-symbol historical state transitions unarchived publicly)",
        "bar_vintage": "EXTERNAL_EVIDENCE_BLOCKED (Vision archives carry exchange open/close only, no local receipt timestamps)",
        "calendar": "EXTERNAL_EVIDENCE_BLOCKED (observed funding events verified; independent historical schedule transitions unarchived publicly)",
        "settlement_order_and_publication": "EXTERNAL_EVIDENCE_BLOCKED (observed mark+rate verified; intraminute account order & publication latencies unarchived)",
        "rules": "EXTERNAL_EVIDENCE_BLOCKED (adapter supports time-varying intervals; pre-2026-12-14 historical tick/step/notional snapshots unarchived publicly)",
        "fees": "EXTERNAL_EVIDENCE_BLOCKED (adapter supports per-symbol time-varying taker bps; historical account fee receipts not supplied)",
        "margin": "EXTERNAL_EVIDENCE_BLOCKED (adapter supports tiered maintenance margin & liquidation brackets; historical brackets unarchived publicly)",
        "impact_evidence": "EXTERNAL_EVIDENCE_BLOCKED (3.5 bps proxy requires historical empirical impact calibration or owner sign-off)",
        "stress_inputs": "OWNER_SIGN_OFF_REQUIRED (10% stress / 2% gap / 2x cost / halved capacity implemented; parameters await owner sign-off)",
        "admissible_snapshot": "BLOCKED_BY_UPSTREAM_EVIDENCE (depends on verified PIT roster, bar vintage, and historical rules)",
    }
    owner_gate = {
        "owner_signed_manifest": "OWNER_SIGNATURE_REQUIRED (docs/governance/cs_mapt_first_pair_owner.json absent)",
    }
    all_17 = {**engineering_ready, **external_evidence_blocked, **owner_gate}
    l3_grant = (root / pairj.GRANT).is_file()
    l2_grant = (root / pairj.L2_GRANT).is_file()
    l1_grant = (root / l1j.GRANT_RELPATH).is_file()
    return {
        "pair_proposal": pair,
        "formal_bindings_signed": 0,
        "formal_bindings_total": 17,
        "engineering_ready_bindings": sorted(engineering_ready),
        "external_evidence_blocked_bindings": sorted(external_evidence_blocked),
        "owner_gate_bindings": sorted(owner_gate),
        "bindings_detail": all_17,
        "modes": {
            "L1": {
                "status": "READY_FOR_OWNER_APPROVAL" if (l1_proposal and not l1_grant) else
                          "OWNER_GRANT_PRESENT" if (l1_proposal and l1_grant) else "UNAVAILABLE",
                "result_label": "FACTOR_STATISTICS_ONLY",
                "proposal": l1_proposal,
                "error": l1_error,
                "owner_manifest": l1j.GRANT_RELPATH.as_posix(),
                "owner_manifest_present": l1_grant,
                "trials_consumed": 0,
            },
            "L2": {
                "status": "ENGINEERING_CANDIDATE_OWNER_CONTRACT_REQUIRED" if not l2_grant else "OWNER_GRANT_PRESENT",
                "result_label": "HYPOTHETICAL_COST_EXPLORATION",
                "owner_manifest": pairj.L2_GRANT.as_posix(),
                "owner_manifest_present": l2_grant,
                "promotion_to_l3_forbidden": True,
                "trials_consumed": 0,
            },
            "L3": {
                "status": "DATA_AND_OWNER_GATE_BLOCKED" if not l3_grant else "OWNER_GRANT_PRESENT",
                "result_label": "EXPLORATORY_LEDGER",
                "owner_manifest": pairj.GRANT.as_posix(),
                "owner_manifest_present": l3_grant,
                "trials_consumed": 0,
            },
        },
        "authorizes_orders": False,
        "p5_continuity": "P5_FAIL_CLOSED",
    }
