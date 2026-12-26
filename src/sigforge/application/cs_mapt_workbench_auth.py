"""Unified bounded L2 interactive exploration authorization & audit ledger for CS-MAPT workbenches.

Hardened governance contract (Final Acceptance):
  1. Unified L2 interactive exploration grant (``docs/governance/cs_mapt_workbench_l2_owner.json``)
     strictly covers ``mode == "L2"`` ONLY (30 trials, 30-day validity, <= 9 grid points/batch,
     single-process, retries=0, Holdout < 2026-12-01 UTC, live_eligible=False, L3 forbidden).
  2. Independent mode separation:
     - ``mode == "L1"`` (CS-MAPT-CS factor statistics) CANNOT piggyback on the L2 grant; it
       requires an active, independent owner-signed L1 manifest (``docs/governance/cs_mapt_l1_owner.json``).
     - ``mode == "L1_RISK_CALIBRATION"`` (CS-MAPT-EVT 1h EVT calibration) CANNOT piggyback on
       the L2 grant; it requires an active, independent owner-signed EVT manifest
       (``docs/governance/cs_mapt_evt_risk_owner.json``).
     - ``mode == "L3"`` remains permanently blocked until 17/17 external historical bindings exist.
  3. Cryptographic owner authority verification (anti-spoofing):
     - Editing ``owner`` or setting ``signature_status = "OWNER_SIGNED"`` alone NEVER passes.
     - Backend computes canonical ``payload_sha256`` over the unsigned grant body, verifies
       ``code_sha256`` against the live repo files, verifies ``data_fingerprints`` when bound,
       and verifies an out-of-band HMAC-SHA256 ``owner_attestation`` using the owner-controlled
       signing key (``SIGFORGE_OWNER_SIGNING_KEY`` env var or ``SIGFORGE_OWNER_KEY_FILE`` outside
       the repo — never stored in Git or in the manifest JSON).
  4. Strict trial accounting & anti-replay:
     - Draft editing, version saving, validation, and reading results cost 0 trials.
     - Approval verifies full 64-char ``spec_sha256``, atomically creates a one-shot ``claim.json``,
       appends to the cumulative ``exploration_ledger.jsonl`` (never resettable), and logs audit.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.research_records import RecordError, claim, spec_sha256
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    HOLDOUT_CUTOFF_UTC,
    MAX_SENSITIVITY_POINTS,
    STRATEGY_IDS,
)
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

GRANT_SCHEMA = "cs_mapt_workbench_l2_owner/1"
ATTESTATION_SCHEME = "HMAC_SHA256_OWNER_KEY_V1"
GRANT_RELPATH = Path("docs/governance/cs_mapt_workbench_l2_owner.json")
L1_GRANT_RELPATH = Path("docs/governance/cs_mapt_l1_owner.json")
EVT_GRANT_RELPATH = Path("docs/governance/cs_mapt_evt_risk_owner.json")
TEMPLATE_RELPATH = Path("config/research/cs_mapt_workbench_l2_grant_template.json")
WORKBENCH_STATE_RELPATH = Path("research") / "cs_mapt_workbench"
CLAIMS_RELPATH = WORKBENCH_STATE_RELPATH / "claims"
AUDIT_RELPATH = WORKBENCH_STATE_RELPATH / "audit.jsonl"
REVOKED_RELPATH = WORKBENCH_STATE_RELPATH / "REVOKED"
BUDGET_FROZEN_RELPATH = WORKBENCH_STATE_RELPATH / "BUDGET_FROZEN.json"
FREEZE_GATE_TRIALS = 15

OWNER_KEY_ENV = "SIGFORGE_OWNER_SIGNING_KEY"
OWNER_KEY_FILE_ENV = "SIGFORGE_OWNER_KEY_FILE"
BUDGET_FREEZE_ENV_SENTINEL = "SIGFORGE_BUDGET_FREEZE_SENTINEL"
SYSTEM_FREEZE_SENTINEL_PATHS = (
    Path("/etc/sigforge-governance/research_budget_frozen.json"),
    Path("/etc/sigforge/research_budget_frozen.json"),
)
CAMPAIGN_TRIAL_CAP = 30

GRANT_CODE_FILES = (
    "src/sigforge/application/cs_mapt_workbench_auth.py",
    "src/sigforge/application/cs_mapt_workbench_service.py",
    "src/sigforge/layer2_factor/cs_mapt_l1.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_metrics.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py",
    "src/sigforge/layer7_evolution/research/cs_mapt_suite.py",
    "src/sigforge/layer7_evolution/research/intraday_structure_timing.py",
    "src/sigforge/layer7_evolution/research/tail_risk.py",
    "src/sigforge/layer7_evolution/research/planned_risk.py",
)


def _parse_iso(ts: Any) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("INVALID_TIMESTAMP")
    dt = datetime.fromisoformat(ts.strip())
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _file_sha256_streaming(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _file_lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def compute_code_fingerprints(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in GRANT_CODE_FILES:
        p = root / rel
        if p.is_file():
            out[rel] = _file_lf_sha256(p)
    return out


def compute_code_bundle_sha256(grant: Mapping[str, Any], fallback_sha: str) -> str:
    """Canonical SHA-256 over bound ``code_sha256`` map (stable across re-signing on identical code)."""
    code_hashes = grant.get("code_sha256")
    if isinstance(code_hashes, Mapping) and code_hashes:
        return spec_sha256({str(k): str(v) for k, v in code_hashes.items()})
    return fallback_sha


def _verify_bound_code_hashes(root: Path, code_hashes: Any) -> tuple[bool, str]:
    if not isinstance(code_hashes, Mapping) or not code_hashes:
        return True, "OK"
    for rel, expected in code_hashes.items():
        p = (root / str(rel)).resolve()
        if not p.is_file() or _file_lf_sha256(p) != str(expected):
            return False, f"bound code file drifted: {rel}"
    live_required = compute_code_fingerprints(root)
    missing = [rel for rel in live_required if rel not in code_hashes]
    if missing:
        return False, f"bound code_sha256 missing required module(s): {', '.join(missing)}"
    return True, "OK"


def canonical_grant_payload(grant: Mapping[str, Any]) -> dict[str, Any]:
    """Return the signable grant payload excluding the detached ``owner_attestation`` block."""
    return {k: v for k, v in grant.items() if k != "owner_attestation"}


def compute_grant_payload_sha256(grant: Mapping[str, Any]) -> str:
    return spec_sha256(canonical_grant_payload(grant))


def compute_owner_hmac(payload_sha256: str, signing_key: str) -> str:
    if not signing_key or not signing_key.strip():
        raise ValueError("EMPTY_OWNER_SIGNING_KEY")
    return hmac.new(
        signing_key.strip().encode("utf-8"),
        payload_sha256.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def resolve_owner_signing_key() -> str | None:
    """Resolve out-of-band owner signing secret from host env or external file (never in repo)."""
    direct = os.getenv(OWNER_KEY_ENV, "").strip()
    if direct:
        return direct
    key_file = os.getenv(OWNER_KEY_FILE_ENV, "").strip()
    if key_file:
        p = Path(key_file)
        if p.is_file():
            val = p.read_text(encoding="utf-8-sig").strip()
            if val:
                return val
    return None


def verify_owner_attestation(grant: Mapping[str, Any], *, signing_key: str | None = None) -> tuple[bool, str]:
    """Cryptographically verify that ``owner_attestation`` matches canonical payload & owner key."""
    att = grant.get("owner_attestation")
    if not isinstance(att, Mapping):
        return False, "WORKBENCH_ATTESTATION_MISSING"
    if att.get("scheme") != ATTESTATION_SCHEME:
        return False, "WORKBENCH_ATTESTATION_SCHEME_INVALID"
    recorded_payload_sha = str(att.get("payload_sha256") or "").strip().lower()
    provided_hmac = str(att.get("hmac_sha256") or "").strip().lower()
    if (
        grant.get("signature_status") != "OWNER_SIGNED"
        or not recorded_payload_sha
        or not provided_hmac
    ):
        return False, "WORKBENCH_UNSIGNED_TEMPLATE"
    payload_sha = compute_grant_payload_sha256(grant)
    if recorded_payload_sha != payload_sha:
        return False, "WORKBENCH_ATTESTATION_PAYLOAD_DRIFT"
    if not re.fullmatch(r"[0-9a-f]{64}", provided_hmac):
        return False, "WORKBENCH_ATTESTATION_FORMAT_INVALID"
    key = signing_key if signing_key is not None else resolve_owner_signing_key()
    if not key:
        return False, "WORKBENCH_OWNER_SIGNING_KEY_UNAVAILABLE"
    expected_hmac = compute_owner_hmac(payload_sha, key)
    if not hmac.compare_digest(provided_hmac, expected_hmac):
        return False, "WORKBENCH_SIGNATURE_INVALID"
    return True, "OK"


def read_workbench_audit(data_dir: Path) -> list[dict[str, Any]]:
    path = data_dir / AUDIT_RELPATH
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except ValueError:
            continue
    return rows


def append_workbench_audit(data_dir: Path, entry: Mapping[str, Any]) -> None:
    path = data_dir / AUDIT_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(entry), sort_keys=True, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def grant_trials_used(data_dir: Path, grant_sha: str) -> int:
    """Count cumulative trials reserved under this grant (never resets across sessions)."""
    return sum(
        int(row.get("trials_reserved", 0))
        for row in read_workbench_audit(data_dir)
        if row.get("event") == "RESERVE" and row.get("grant_sha256") == grant_sha
    )


def campaign_trials_used(data_dir: Path) -> int:
    """Count total trials reserved across ALL grants in this workspace (never resets on re-sign or rollback)."""
    return sum(
        int(row.get("trials_reserved", 0))
        for row in read_workbench_audit(data_dir)
        if row.get("event") == "RESERVE"
    )


def _compute_budget_usage(data_dir: Path, grant: Mapping[str, Any], grant_sha: str) -> dict[str, int]:
    budget = grant["budget"]
    max_trials = int(budget["max_trials"])
    prior_used = max(0, int(grant.get("prior_trials_consumed") or 0))
    raw_cap = int(grant.get("total_campaign_cap") or (prior_used + max_trials))
    total_cap = min(raw_cap, CAMPAIGN_TRIAL_CAP)
    used_this_grant = grant_trials_used(data_dir, grant_sha)
    all_audit_used = campaign_trials_used(data_dir)
    cumulative_used = max(prior_used + used_this_grant, all_audit_used)
    remaining = max(0, min(max_trials - used_this_grant, total_cap - cumulative_used))
    return {
        "max_trials": max_trials,
        "prior_trials_consumed": prior_used,
        "used_trials": used_this_grant,
        "campaign_audit_trials_used": all_audit_used,
        "cumulative_used_trials": cumulative_used,
        "total_campaign_cap": total_cap,
        "remaining_trials": remaining,
    }


def claim_dir_for(data_dir: Path, spec_sha: str, scope_sha: str) -> Path:
    """Return code-bundle/grant-scoped anti-replay claim directory preserving immutable legacy claims."""
    return data_dir / CLAIMS_RELPATH / f"{spec_sha[:16]}-{scope_sha[:8]}"


def is_spec_claimed_for_grant(
    data_dir: Path,
    spec_sha: str,
    grant_sha: str,
    code_bundle_sha: str | None = None,
) -> bool:
    """Check whether ``spec_sha`` was already claimed under this ``grant_sha`` or identical ``code_bundle_sha``.

    Keying on ``code_bundle_sha`` guarantees re-signing a grant on identical code (which changes
    ``grant_sha`` via ``not_before``) can NEVER bypass anti-replay, while a verified bugfix amendment
    with a distinct ``code_bundle_sha`` allows a single post-bugfix re-verification without deleting
    historical claims.
    """
    scope_sha = code_bundle_sha or grant_sha
    if claim_dir_for(data_dir, spec_sha, scope_sha).exists():
        return True
    if code_bundle_sha and code_bundle_sha != grant_sha and claim_dir_for(data_dir, spec_sha, grant_sha).exists():
        return True

    claims_root = data_dir / CLAIMS_RELPATH
    legacy = claims_root / spec_sha[:16]
    if legacy.exists():
        cfile = legacy / "claim.json"
        if not cfile.is_file():
            return True
        try:
            doc = json.loads(cfile.read_bytes())
        except (OSError, ValueError):
            return True
        if str(doc.get("grant_sha256") or "") == grant_sha:
            return True
        if code_bundle_sha and str(doc.get("code_bundle_sha256") or "") == code_bundle_sha:
            return True

    if claims_root.is_dir():
        prefix = f"{spec_sha[:16]}-"
        for cand in claims_root.iterdir():
            if not cand.is_dir() or not cand.name.startswith(prefix):
                continue
            cfile = cand / "claim.json"
            if not cfile.is_file():
                continue
            try:
                doc = json.loads(cfile.read_bytes())
            except (OSError, ValueError):
                continue
            if str(doc.get("grant_sha256") or "") == grant_sha:
                return True
            if code_bundle_sha and str(doc.get("code_bundle_sha256") or "") == code_bundle_sha:
                return True
    return False


def _read_freeze_sentinel_file(path: Path, rel_label: str) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {"raw": str(raw)}
    except (OSError, ValueError) as exc:
        return {
            "frozen": True,
            "reason_code": "BUDGET_FREEZE_SENTINEL_CORRUPT_FAIL_CLOSED",
            "detail": str(exc),
            "path": rel_label,
        }
    return {
        "frozen": True,
        "reason_code": str(raw.get("reason_code") or "DSR_STOP_GATE_15_TRIALS"),
        "frozen_at_utc": raw.get("frozen_at_utc"),
        "cumulative_trials_at_freeze": raw.get("cumulative_trials_at_freeze"),
        "dsr_threshold": raw.get("dsr_threshold"),
        "best_observed_dsr": raw.get("best_observed_dsr"),
        "grant_id": raw.get("grant_id"),
        "unfreeze_requires": raw.get("unfreeze_requires") or "EXPLICIT_OWNER_DECISION_AND_NEW_PROTOCOL",
        "note_zh": raw.get("note_zh") or "累计试次触发停止门禁，剩余研究额度已正式冻结。",
        "path": rel_label,
    }


def _inspect_freeze_sentinels(data_dir: Path) -> dict[str, Any] | None:
    """Layer 1 external/root-owned freeze sentinels (workspace, env var, or host /etc)."""
    ws_sentinel = _read_freeze_sentinel_file(data_dir / BUDGET_FROZEN_RELPATH, BUDGET_FROZEN_RELPATH.as_posix())
    if ws_sentinel is not None:
        return ws_sentinel

    env_path_raw = os.getenv(BUDGET_FREEZE_ENV_SENTINEL, "").strip()
    if env_path_raw:
        env_sentinel = _read_freeze_sentinel_file(Path(env_path_raw), "ENV_FREEZE_SENTINEL")
        if env_sentinel is not None:
            return env_sentinel
    elif os.name == "posix":
        for sys_path in SYSTEM_FREEZE_SENTINEL_PATHS:
            if sys_path.exists():
                sys_sentinel = _read_freeze_sentinel_file(sys_path, "HOST_FREEZE_SENTINEL")
                if sys_sentinel is not None:
                    return sys_sentinel
    return None


def inspect_budget_freeze(
    data_dir: Path,
    *,
    grant: Mapping[str, Any] | None = None,
    cumulative_used: int | None = None,
    attestation_verified: bool = False,
) -> dict[str, Any] | None:
    """Dual-layer fail-closed budget freeze check (sentinel + intrinsic 15-trial stop gate).

    Layer 1 (external/root-owned sentinels):
      - Workspace sentinel ``research/cs_mapt_workbench/BUDGET_FROZEN.json``
      - Optional host-level read-only sentinel (``SIGFORGE_BUDGET_FREEZE_SENTINEL`` env var, or
        ``/etc/sigforge-governance/research_budget_frozen.json`` on Linux hosts where ``sf`` has no write access).
      Corrupt or unreadable sentinel files ALWAYS fail closed as frozen.
    Layer 2 (intrinsic anti-deletion stop gate):
      - Even if a sentinel file is deleted, whenever ``cumulative_used >= FREEZE_GATE_TRIALS (15)``
        and the cryptographically verified owner grant does NOT explicitly set
        ``freeze_override_approved: true``, the remaining budget stays fail-closed frozen.
    """
    sentinel = _inspect_freeze_sentinels(data_dir)
    if sentinel is not None:
        return sentinel

    used_total = cumulative_used if cumulative_used is not None else campaign_trials_used(data_dir)
    if used_total >= FREEZE_GATE_TRIALS:
        override_ok = bool(
            attestation_verified
            and isinstance(grant, Mapping)
            and grant.get("freeze_override_approved") is True
        )
        if not override_ok:
            return {
                "frozen": True,
                "reason_code": "INTRINSIC_15_TRIAL_FREEZE_GATE_ACTIVE",
                "frozen_at_utc": None,
                "cumulative_trials_at_freeze": int(used_total),
                "dsr_threshold": 0.95,
                "best_observed_dsr": None,
                "grant_id": grant.get("grant_id") if isinstance(grant, Mapping) else None,
                "unfreeze_requires": "OWNER_HMAC_SIGNED_FREEZE_OVERRIDE_OR_NEW_PROTOCOL",
                "note_zh": (
                    f"累计试次已达 {used_total}/{CAMPAIGN_TRIAL_CAP}（>= {FREEZE_GATE_TRIALS} 次硬冻结门禁）"
                    "且无经所有者 HMAC 签署的显式解冻授权，剩余额度强制 fail-closed 冻结。"
                ),
                "path": "INTRINSIC_CUMULATIVE_LEDGER_GATE",
            }
    return None


def assert_workbench_not_frozen(
    data_dir: Path,
    root: Path | None = None,
    *,
    record_id: str | None = None,
) -> None:
    """Defense-in-depth execution guard invoked by propose, approve, reserve, and child runner."""
    grant: Mapping[str, Any] | None = None
    att_ok = False
    if root is not None:
        gp = root / GRANT_RELPATH
        if gp.is_file():
            try:
                grant = json.loads(gp.read_bytes())
                att_ok, _ = verify_owner_attestation(grant)
            except (OSError, ValueError, TypeError):
                grant = None
                att_ok = False
    cum_used = campaign_trials_used(data_dir)
    if isinstance(grant, Mapping):
        cum_used = max(cum_used, int(grant.get("prior_trials_consumed") or 0))
    freeze_info = inspect_budget_freeze(
        data_dir,
        grant=grant,
        cumulative_used=cum_used,
        attestation_verified=att_ok,
    )
    if freeze_info is not None:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_FROZEN",
            f"remaining L2 campaign trials are formally frozen ({freeze_info['reason_code']}); "
            f"execution blocked{f' for {record_id}' if record_id else ''}",
            report={"budget_freeze": freeze_info},
        )


def _inspect_independent_manifest(path: Path, now: datetime) -> dict[str, Any]:
    if not path.is_file():
        return {"present": False, "active": False, "status": "MISSING", "path": path.as_posix()}
    try:
        doc = json.loads(path.read_bytes())
        v0 = _parse_iso(doc["not_before"])
        v1 = _parse_iso(doc["expires"])
        active = v0 <= now < v1
        return {
            "present": True,
            "active": active,
            "status": "ACTIVE" if active else "EXPIRED_HISTORICAL_ARCHIVE",
            "experiment_id": doc.get("experiment_id"),
            "owner": doc.get("owner"),
            "expires": doc.get("expires"),
            "path": path.as_posix(),
        }
    except (OSError, ValueError, KeyError) as exc:
        return {"present": True, "active": False, "status": f"INVALID:{exc}", "path": path.as_posix()}


def inspect_workbench_grant(
    data_dir: Path,
    root: Path,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read-only inspection of the unified L2 workbench authorization and independent L1/EVT grants."""
    now = now or datetime.now(timezone.utc)
    grant_path = root / GRANT_RELPATH
    template_path = root / TEMPLATE_RELPATH
    revoked = (data_dir / REVOKED_RELPATH).exists()
    audit_used = campaign_trials_used(data_dir)
    freeze_info = inspect_budget_freeze(data_dir, cumulative_used=audit_used)
    budget_frozen = freeze_info is not None
    ledger_info = exploration_summary(data_dir / DEFAULT_LEDGER_RELPATH)
    independent_grants = {
        "L1_factor_statistics": _inspect_independent_manifest(root / L1_GRANT_RELPATH, now),
        "L1_evt_risk_calibration": _inspect_independent_manifest(root / EVT_GRANT_RELPATH, now),
    }

    if not grant_path.is_file():
        return {
            "status": "UNSIGNED_MANIFEST_REQUIRED",
            "contract_status": "UNSIGNED_MANIFEST_REQUIRED",
            "budget_frozen": budget_frozen,
            "budget_freeze": freeze_info,
            "grant_present": False,
            "grant_path": GRANT_RELPATH.as_posix(),
            "template_path": TEMPLATE_RELPATH.as_posix(),
            "template_present": template_path.is_file(),
            "attestation_scheme": ATTESTATION_SCHEME,
            "attestation_verified": False,
            "code_fingerprints_ok": None,
            "signing_key_configured": resolve_owner_signing_key() is not None,
            "revoked": revoked,
            "owner": None,
            "max_trials": CAMPAIGN_TRIAL_CAP,
            "prior_trials_consumed": 0,
            "used_trials": 0,
            "campaign_audit_trials_used": audit_used,
            "cumulative_used_trials": audit_used,
            "total_campaign_cap": CAMPAIGN_TRIAL_CAP,
            "remaining_trials": 0,
            "effective_remaining_trials": 0,
            "allowed_strategies": list(STRATEGY_IDS),
            "allowed_modes": ["L2"],
            "independent_grants": independent_grants,
            "promotion_to_l3_forbidden": True,
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
            "reason_zh": (
                "累计研究试次已触发硬冻结门禁且未检测到有效所有者 L2 授权清单；历史结果可读、草案编辑开放，全部执行入口阻断。"
                if budget_frozen
                else "尚未检测到经真实所有者密钥签名的统一 L2 研究授权清单（docs/governance/cs_mapt_workbench_l2_owner.json）；参数草案编辑与校验开放，真实 L2/L1/EVT 执行处于待签发阻塞态。"
            ),
        }

    try:
        grant = json.loads(grant_path.read_bytes())
        grant_sha = spec_sha256(grant)
        code_bundle_sha = compute_code_bundle_sha256(grant, grant_sha)
        valid_from = _parse_iso(grant["not_before"])
        expires = _parse_iso(grant["expires"])
        budget = grant["budget"]
        usage = _compute_budget_usage(data_dir, grant, grant_sha)
        att_ok, att_reason = verify_owner_attestation(grant)
        code_ok, code_reason = _verify_bound_code_hashes(root, grant.get("code_sha256"))
        freeze_info = inspect_budget_freeze(
            data_dir,
            grant=grant,
            cumulative_used=usage["cumulative_used_trials"],
            attestation_verified=att_ok,
        )
        budget_frozen = freeze_info is not None
        modes_ok = list(grant.get("allowed_modes") or []) == ["L2"]
        cap_ok = (
            usage["max_trials"] <= CAMPAIGN_TRIAL_CAP
            and int(grant.get("total_campaign_cap") or CAMPAIGN_TRIAL_CAP) <= CAMPAIGN_TRIAL_CAP
        )
        active = (
            not revoked
            and att_ok
            and code_ok
            and modes_ok
            and cap_ok
            and grant.get("schema") == GRANT_SCHEMA
            and grant.get("signature_status") == "OWNER_SIGNED"
            and bool(str(grant.get("owner") or "").strip())
            and grant.get("authorizes_orders") is False
            and grant.get("live_eligible") is False
            and grant.get("promotion_to_l3_forbidden") is True
            and grant.get("holdout") is False
            and int(budget.get("retries", -1)) == 0
            and budget.get("single_process") is True
            and valid_from <= now < expires
        )
        if revoked:
            contract_status = "REVOKED"
        elif not att_ok:
            contract_status = att_reason
        elif not code_ok:
            contract_status = "WORKBENCH_CODE_FINGERPRINT_MISMATCH"
        elif not modes_ok:
            contract_status = "INVALID_MODE_SCOPE_L2_ONLY"
        elif not cap_ok:
            contract_status = "WORKBENCH_CAMPAIGN_CAP_EXCEEDED"
        elif active:
            contract_status = "ACTIVE"
        else:
            contract_status = "EXPIRED_OR_INVALID"
        status = "BUDGET_FROZEN" if (contract_status == "ACTIVE" and budget_frozen) else contract_status
        effective_remaining = 0 if (budget_frozen or contract_status != "ACTIVE") else usage["remaining_trials"]
        return {
            "status": status,
            "contract_status": contract_status,
            "budget_frozen": budget_frozen,
            "budget_freeze": freeze_info,
            "grant_present": True,
            "grant_path": GRANT_RELPATH.as_posix(),
            "grant_sha256": grant_sha,
            "code_bundle_sha256": code_bundle_sha,
            "code_fingerprints_ok": code_ok,
            "code_fingerprints_reason": code_reason,
            "grant_id": grant.get("grant_id"),
            "owner": grant.get("owner"),
            "attestation_scheme": ATTESTATION_SCHEME,
            "attestation_verified": att_ok,
            "attestation_reason": att_reason,
            "revoked": revoked,
            "valid_from": grant.get("not_before"),
            "expires": grant.get("expires"),
            "max_trials": usage["max_trials"],
            "prior_trials_consumed": usage["prior_trials_consumed"],
            "used_trials": usage["used_trials"],
            "campaign_audit_trials_used": usage["campaign_audit_trials_used"],
            "cumulative_used_trials": usage["cumulative_used_trials"],
            "total_campaign_cap": usage["total_campaign_cap"],
            "remaining_trials": usage["remaining_trials"],
            "effective_remaining_trials": effective_remaining,
            "allowed_strategies": list(grant.get("allowed_strategies") or []),
            "allowed_modes": list(grant.get("allowed_modes") or []),
            "allowed_window_utc": list(grant.get("allowed_window_utc") or []),
            "assumptions": dict(grant.get("assumptions") or {}),
            "independent_grants": independent_grants,
            "promotion_to_l3_forbidden": bool(grant.get("promotion_to_l3_forbidden", True)),
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {
            "status": "INVALID_GRANT_FILE",
            "contract_status": "INVALID_GRANT_FILE",
            "budget_frozen": budget_frozen,
            "budget_freeze": freeze_info,
            "grant_present": True,
            "grant_path": GRANT_RELPATH.as_posix(),
            "attestation_verified": False,
            "code_fingerprints_ok": False,
            "revoked": revoked,
            "owner": None,
            "error": str(exc),
            "max_trials": CAMPAIGN_TRIAL_CAP,
            "prior_trials_consumed": 0,
            "used_trials": 0,
            "campaign_audit_trials_used": audit_used,
            "cumulative_used_trials": audit_used,
            "total_campaign_cap": CAMPAIGN_TRIAL_CAP,
            "remaining_trials": 0,
            "effective_remaining_trials": 0,
            "independent_grants": independent_grants,
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
        }


def _verify_independent_l1_or_evt_grant(
    mode: str,
    root: Path,
    now: datetime,
    owner: str | None,
) -> tuple[dict[str, Any], str, int]:
    """Enforce separate independent owner-signed manifests for L1 factor stats and EVT calibration."""
    if mode == "L1":
        path = root / L1_GRANT_RELPATH
        err_code = "L1_INDEPENDENT_OWNER_GRANT_REQUIRED"
        expected_schema = "cs_mapt_l1_owner/1"
    else:
        path = root / EVT_GRANT_RELPATH
        err_code = "EVT_INDEPENDENT_OWNER_GRANT_REQUIRED"
        expected_schema = "cs_mapt_evt_risk_owner/1"

    if not path.is_file():
        raise RecordError(409, err_code, f"{mode} requires a dedicated active owner grant at {path.as_posix()}")
    try:
        doc = json.loads(path.read_bytes())
        v0 = _parse_iso(doc["not_before"])
        v1 = _parse_iso(doc["expires"])
    except (OSError, ValueError, KeyError) as exc:
        raise RecordError(409, err_code, f"invalid independent {mode} grant: {exc}") from exc

    if doc.get("schema") != expected_schema or not (v0 <= now < v1):
        raise RecordError(
            409,
            err_code,
            f"independent {mode} grant at {path.as_posix()} is expired or schema-mismatched; unified L2 grant cannot authorize {mode}",
        )
    att_ok, att_reason = verify_owner_attestation(doc)
    if not att_ok:
        raise RecordError(409, att_reason, f"independent {mode} grant lacks verified owner attestation ({att_reason})")
    if owner is not None and owner.strip() != str(doc.get("owner") or "").strip():
        raise RecordError(409, "WORKBENCH_OWNER_MISMATCH", "approver identity does not match independent grant owner")
    budget = doc.get("budget") or {}
    cap = int(budget.get("trial_units") or budget.get("risk_configurations") or 1)
    return doc, spec_sha256(doc), cap


def verify_workbench_grant(
    data_dir: Path,
    root: Path,
    *,
    strategy_id: str,
    mode: str,
    spec: Mapping[str, Any],
    required_trials: int,
    owner: str | None = None,
    now: datetime | None = None,
) -> tuple[dict[str, Any], str, int]:
    """Strictly verify owner-signed authorization before proposing or approving execution.

    Enforces:
      - L3 permanently forbidden under workbench grants;
      - L1 & L1_RISK_CALIBRATION require independent active signed manifests (never L2 grant);
      - L2 requires cryptographically verified ``owner_attestation`` (HMAC-SHA256 via host secret),
        valid time window, code_sha256 match (when bound), data_fingerprints match (when bound),
        parameter safety ceilings, funding proxy contract, and remaining trial budget.
    """
    now = now or datetime.now(timezone.utc)
    if mode == "L3":
        raise RecordError(
            409,
            "L3_PROMOTION_FORBIDDEN",
            "L3 formal economic backtesting requires 17/17 external historical bindings and separate L3 sign-off",
        )
    if (data_dir / REVOKED_RELPATH).exists():
        raise RecordError(409, "WORKBENCH_GRANT_REVOKED", "the workbench authorization has been revoked")

    # Layer 1 freeze sentinel always fails closed across all modes (L1 / L1_RISK_CALIBRATION / L2)
    sentinel_freeze = _inspect_freeze_sentinels(data_dir)
    if sentinel_freeze is not None:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_FROZEN",
            f"remaining campaign trials are formally frozen ({sentinel_freeze['reason_code']}); no new propose/approve allowed for mode {mode}",
            report={"budget_freeze": sentinel_freeze},
        )
    if mode in ("L1", "L1_RISK_CALIBRATION"):
        # Independent L1/EVT grants also respect the intrinsic 15-trial campaign freeze unless separately unfrozen
        intrinsic_freeze = inspect_budget_freeze(data_dir)
        if intrinsic_freeze is not None:
            raise RecordError(
                409,
                "WORKBENCH_BUDGET_FROZEN",
                f"remaining campaign trials are formally frozen ({intrinsic_freeze['reason_code']}); independent {mode} blocked",
                report={"budget_freeze": intrinsic_freeze},
            )
        return _verify_independent_l1_or_evt_grant(mode, root, now, owner)
    if mode != "L2":
        raise RecordError(409, "WORKBENCH_MODE_NOT_ALLOWED", f"unsupported mode {mode!r}")

    grant_path = root / GRANT_RELPATH
    if not grant_path.is_file():
        raise RecordError(
            409,
            "WORKBENCH_OWNER_MANIFEST_REQUIRED",
            f"owner-signed L2 authorization manifest required at {GRANT_RELPATH.as_posix()}",
        )
    try:
        grant = json.loads(grant_path.read_bytes())
        grant_sha = spec_sha256(grant)
        valid_from = _parse_iso(grant["not_before"])
        expires = _parse_iso(grant["expires"])
        budget = grant["budget"]
        max_trials = int(budget["max_trials"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RecordError(409, "WORKBENCH_GRANT_INVALID", f"malformed workbench grant: {exc}") from exc

    if (
        grant.get("schema") != GRANT_SCHEMA
        or grant.get("signature_status") != "OWNER_SIGNED"
        or list(grant.get("allowed_modes") or []) != ["L2"]
        or not str(grant.get("owner") or "").strip()
        or grant.get("authorizes_orders") is not False
        or grant.get("live_eligible") is not False
        or grant.get("promotion_to_l3_forbidden") is not True
        or grant.get("holdout") is not False
        or int(budget.get("retries", -1)) != 0
        or budget.get("single_process") is not True
        or int(budget.get("max_sensitivity_points_per_batch", MAX_SENSITIVITY_POINTS)) > MAX_SENSITIVITY_POINTS
    ):
        raise RecordError(409, "WORKBENCH_GRANT_SCOPE_INVALID", "grant failed immutable L2 safety scope verification")

    # Cryptographic owner attestation check (rejects forged signature_status / owner / payload edits)
    att_ok, att_reason = verify_owner_attestation(grant)
    if not att_ok:
        raise RecordError(
            409,
            att_reason,
            f"owner cryptographic attestation failed ({att_reason}); editing JSON fields alone does not grant authority",
        )

    if max_trials > CAMPAIGN_TRIAL_CAP or int(grant.get("total_campaign_cap") or CAMPAIGN_TRIAL_CAP) > CAMPAIGN_TRIAL_CAP:
        raise RecordError(409, "WORKBENCH_CAMPAIGN_CAP_EXCEEDED", f"grant exceeds immutable campaign trial cap ({CAMPAIGN_TRIAL_CAP})")

    if not (valid_from <= now < expires):
        raise RecordError(409, "WORKBENCH_GRANT_EXPIRED", "workbench authorization is outside its valid time window")

    # Optional code_sha256 verification when bound in grant
    code_ok, code_reason = _verify_bound_code_hashes(root, grant.get("code_sha256"))
    if not code_ok:
        raise RecordError(409, "WORKBENCH_CODE_FINGERPRINT_MISMATCH", code_reason)

    # Optional data_fingerprints verification when bound with data_root
    data_fps = grant.get("data_fingerprints")
    data_root = grant.get("data_root")
    if isinstance(data_fps, Mapping) and data_fps and data_root:
        dr = Path(str(data_root))
        for rel, expected in data_fps.items():
            fp = Path(rel) if Path(rel).is_absolute() else (dr / str(rel))
            if not fp.is_file():
                raise RecordError(409, "WORKBENCH_DATA_FINGERPRINT_MISSING", f"bound data manifest missing: {rel}")
            actual = _file_sha256_streaming(fp)
            if actual != str(expected):
                raise RecordError(409, "WORKBENCH_DATA_FINGERPRINT_MISMATCH", f"bound data manifest drifted: {rel}")

    ws = grant.get("workspace")
    if ws and Path(ws).resolve() != data_dir.resolve():
        raise RecordError(409, "WORKBENCH_WORKSPACE_MISMATCH", "grant workspace does not match active data directory")

    if owner is not None and owner.strip() != str(grant["owner"]).strip():
        raise RecordError(409, "WORKBENCH_OWNER_MISMATCH", "approver identity does not match grant owner")

    if strategy_id not in (grant.get("allowed_strategies") or []):
        raise RecordError(409, "WORKBENCH_STRATEGY_NOT_ALLOWED", f"strategy {strategy_id} not in grant scope")

    params = spec.get("params") or {}
    end_utc = str(params.get("window.end_utc") or "")
    start_utc = str(params.get("window.start_utc") or "")
    allowed_win = grant.get("allowed_window_utc") or [None, HOLDOUT_CUTOFF_UTC]
    if end_utc > HOLDOUT_CUTOFF_UTC or (allowed_win[1] and end_utc > str(allowed_win[1])):
        raise RecordError(409, "WORKBENCH_HOLDOUT_VIOLATION", "requested window exceeds authorized or holdout cutoff")
    if allowed_win[0] and start_utc < str(allowed_win[0]):
        raise RecordError(409, "WORKBENCH_WINDOW_VIOLATION", "requested start precedes authorized data window")

    # Parameter safety ceilings enforced at grant level
    if float(params.get("evt.tail.single_symbol_es_budget", 0.01)) > 0.01:
        raise RecordError(409, "WORKBENCH_PARAM_BOUND_VIOLATION", "single_symbol_es_budget exceeds 0.01 ceiling")
    if float(params.get("evt.tail.max_leverage_cap", 1.0)) > 1.0 or float(params.get("risk.max_gross_leverage", 1.0)) > 1.0:
        raise RecordError(409, "WORKBENCH_PARAM_BOUND_VIOLATION", "leverage exceeds 1.0x ceiling")

    if params.get("cost.funding_mode") == "L2_CONTRACT_PROXY":
        assumptions = grant.get("assumptions") or {}
        if not assumptions.get("allow_funding_proxy") or assumptions.get("funding_proxy_rate_8h") is None:
            raise RecordError(
                409,
                "WORKBENCH_FUNDING_PROXY_UNAUTHORIZED",
                "funding proxy requires explicit approval & rate in the L2 authorization contract",
            )

    usage = _compute_budget_usage(data_dir, grant, grant_sha)
    freeze_after_usage = inspect_budget_freeze(
        data_dir,
        grant=grant,
        cumulative_used=usage["cumulative_used_trials"],
        attestation_verified=True,
    )
    if freeze_after_usage is not None:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_FROZEN",
            f"remaining L2 campaign trials are formally frozen ({freeze_after_usage['reason_code']}); no new propose/approve allowed",
            report={"budget_freeze": freeze_after_usage},
        )
    remaining = usage["remaining_trials"]
    if required_trials < 1 or required_trials > remaining:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_EXHAUSTED",
            f"required {required_trials} trial(s) exceeds remaining campaign budget ({remaining}/{usage['total_campaign_cap']}, cumulative_used={usage['cumulative_used_trials']})",
        )
    return grant, grant_sha, remaining


def reserve_workbench_attempt(
    data_dir: Path,
    *,
    kind: str,
    record: Mapping[str, Any],
    grant_sha: str,
    required_trials: int,
    approved_by: str,
    now: datetime,
    code_bundle_sha: str | None = None,
    grant: Mapping[str, Any] | None = None,
    attestation_verified: bool = False,
) -> dict[str, Any]:
    """Atomically claim spec_sha256 (anti-replay) and append cumulative exploration trials."""
    ledger = data_dir / DEFAULT_LEDGER_RELPATH
    if ledger.with_name("lock.json").exists():
        raise RecordError(409, "WORKBENCH_EXPLORATION_LOCKED", "the exploration ledger is locked")
    freeze_info = inspect_budget_freeze(
        data_dir,
        grant=grant,
        attestation_verified=attestation_verified,
    )
    if freeze_info is not None:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_FROZEN",
            f"remaining L2 campaign trials are formally frozen ({freeze_info['reason_code']}); reservation blocked",
            report={"budget_freeze": freeze_info},
        )

    digest = str(record["spec_sha256"])
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RecordError(409, "WORKBENCH_INVALID_SHA", "invalid spec_sha256")

    scope_sha = code_bundle_sha or grant_sha
    if is_spec_claimed_for_grant(data_dir, digest, grant_sha, code_bundle_sha=scope_sha):
        raise RecordError(
            409,
            "WORKBENCH_ATTEMPT_CONSUMED",
            f"spec {digest[:16]} has already been claimed under this code/grant scope; modify parameters to create a new spec",
        )
    claim_dir = claim_dir_for(data_dir, digest, scope_sha)
    payload = {
        "record_id": record["record_id"],
        "kind": kind,
        "strategy_id": (record.get("spec") or {}).get("strategy_id"),
        "mode": (record.get("spec") or {}).get("mode"),
        "spec_sha256": digest,
        "grant_sha256": grant_sha,
        "code_bundle_sha256": scope_sha,
        "trials_reserved": int(required_trials),
        "approved_by": approved_by,
        "retries": 0,
        "at_utc": now.isoformat(),
    }
    try:
        claim_dir.parent.mkdir(parents=True, exist_ok=True)
        claim(claim_dir, payload)
    except FileExistsError as exc:
        raise RecordError(
            409,
            "WORKBENCH_ATTEMPT_CONSUMED",
            f"spec {digest[:16]} has already been claimed; modify parameters to create a new spec",
        ) from exc

    append_exploration(
        ExplorationRecord(
            f"{record['record_id']}-{kind.upper()}",
            str(record["record_id"]),
            now.date().isoformat(),
            f"CS-MAPT workbench {payload['strategy_id']} {payload['mode']} reservation",
            "RECORDED",
            int(required_trials),
            {**payload, "reservation": "ONE_SHOT_BOUND_BEFORE_EVALUATION"},
        ),
        ledger,
    )
    append_workbench_audit(data_dir, {"event": "RESERVE", **payload})
    return payload
