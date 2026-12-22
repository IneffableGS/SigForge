"""Unified bounded L2 interactive exploration authorization & audit ledger for CS-MAPT workbenches.

Governance contract (Phase B Decision #1 & #2):
  - One unified owner-signed grant file (``docs/governance/cs_mapt_workbench_l2_owner.json``)
    authorizes up to ``max_trials`` (recommended 30) bounded L2 exploratory trials within a
    30-day window across CS-MAPT-CS, CS-MAPT-INTRA, and CS-MAPT-EVT.
  - Engineering code NEVER fabricates an owner signature. Without a valid owner-signed manifest,
    real experiment approval/execution fails closed with ``WORKBENCH_OWNER_MANIFEST_REQUIRED``.
  - Draft creation, version saving, parameter validation, and reading results cost 0 trials.
  - Every approved execution atomically writes a unique claim directory (anti-replay, retries=0),
    appends to the cumulative canonical exploration ledger (never resettable), and records an
    immutable audit trail.
  - Backend ALWAYS verifies the full 64-char ``spec_sha256`` and owner identity; the 8-char
    prefix on the frontend is only a human confirmation aid.
  - L3 formal economic backtesting remains completely gated by 17/17 external evidence bindings
    and can NEVER be promoted from L2.
"""
from __future__ import annotations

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
    STRATEGY_IDS,
)
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

GRANT_SCHEMA = "cs_mapt_workbench_l2_owner/1"
GRANT_RELPATH = Path("docs/governance/cs_mapt_workbench_l2_owner.json")
TEMPLATE_RELPATH = Path("config/research/cs_mapt_workbench_l2_grant_template.json")
WORKBENCH_STATE_RELPATH = Path("research") / "cs_mapt_workbench"
CLAIMS_RELPATH = WORKBENCH_STATE_RELPATH / "claims"
AUDIT_RELPATH = WORKBENCH_STATE_RELPATH / "audit.jsonl"
REVOKED_RELPATH = WORKBENCH_STATE_RELPATH / "REVOKED"


def _parse_iso(ts: Any) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("INVALID_TIMESTAMP")
    dt = datetime.fromisoformat(ts.strip())
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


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


def inspect_workbench_grant(
    data_dir: Path,
    root: Path,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read-only inspection of the unified L2 workbench authorization status."""
    now = now or datetime.now(timezone.utc)
    grant_path = root / GRANT_RELPATH
    template_path = root / TEMPLATE_RELPATH
    revoked = (data_dir / REVOKED_RELPATH).exists()
    ledger_info = exploration_summary(data_dir / DEFAULT_LEDGER_RELPATH)

    if not grant_path.is_file():
        return {
            "status": "UNSIGNED_MANIFEST_REQUIRED",
            "grant_present": False,
            "grant_path": GRANT_RELPATH.as_posix(),
            "template_path": TEMPLATE_RELPATH.as_posix(),
            "template_present": template_path.is_file(),
            "revoked": revoked,
            "owner": None,
            "max_trials": 30,
            "used_trials": 0,
            "remaining_trials": 0,
            "valid_from": None,
            "expires": None,
            "allowed_strategies": list(STRATEGY_IDS),
            "allowed_modes": ["L1", "L1_RISK_CALIBRATION", "L2"],
            "promotion_to_l3_forbidden": True,
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
            "reason_zh": "尚未检测到所有者正式签署的统一 L2 研究授权清单（docs/governance/cs_mapt_workbench_l2_owner.json）；参数草案编辑与校验开放，真实回测执行处于待签发阻塞态。",
        }

    try:
        grant = json.loads(grant_path.read_bytes())
        grant_sha = spec_sha256(grant)
        valid_from = _parse_iso(grant["not_before"])
        expires = _parse_iso(grant["expires"])
        budget = grant["budget"]
        max_trials = int(budget["max_trials"])
        used = grant_trials_used(data_dir, grant_sha)
        remaining = max(0, max_trials - used)
        active = (
            not revoked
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
        status = "REVOKED" if revoked else ("ACTIVE" if active else "EXPIRED_OR_INVALID")
        return {
            "status": status,
            "grant_present": True,
            "grant_path": GRANT_RELPATH.as_posix(),
            "grant_sha256": grant_sha,
            "grant_id": grant.get("grant_id"),
            "owner": grant.get("owner"),
            "revoked": revoked,
            "valid_from": grant.get("not_before"),
            "expires": grant.get("expires"),
            "max_trials": max_trials,
            "used_trials": used,
            "remaining_trials": remaining,
            "allowed_strategies": list(grant.get("allowed_strategies") or []),
            "allowed_modes": list(grant.get("allowed_modes") or []),
            "allowed_window_utc": list(grant.get("allowed_window_utc") or []),
            "assumptions": dict(grant.get("assumptions") or {}),
            "promotion_to_l3_forbidden": bool(grant.get("promotion_to_l3_forbidden", True)),
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {
            "status": "INVALID_GRANT_FILE",
            "grant_present": True,
            "grant_path": GRANT_RELPATH.as_posix(),
            "error": str(exc),
            "remaining_trials": 0,
            "live_eligible": False,
            "authorizes_orders": False,
            "cumulative_exploration_ledger": ledger_info,
        }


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
    """Strictly verify owner-signed workbench grant before proposing or approving execution.

    Returns ``(grant_dict, grant_sha256, remaining_trials_before_run)``.
    Raises ``RecordError(409, ...)`` on any missing/expired/tampered/exhausted condition.
    """
    now = now or datetime.now(timezone.utc)
    if mode == "L3":
        raise RecordError(
            409,
            "L3_PROMOTION_FORBIDDEN",
            "L3 formal economic backtesting requires 17/17 external historical bindings and separate L3 sign-off",
        )
    if (data_dir / REVOKED_RELPATH).exists():
        raise RecordError(409, "WORKBENCH_GRANT_REVOKED", "the workbench L2 authorization has been revoked")

    grant_path = root / GRANT_RELPATH
    if not grant_path.is_file():
        raise RecordError(
            409,
            "WORKBENCH_OWNER_MANIFEST_REQUIRED",
            f"owner-signed authorization manifest required at {GRANT_RELPATH.as_posix()}",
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
        or not str(grant.get("owner") or "").strip()
        or grant.get("authorizes_orders") is not False
        or grant.get("live_eligible") is not False
        or grant.get("promotion_to_l3_forbidden") is not True
        or grant.get("holdout") is not False
        or int(budget.get("retries", -1)) != 0
        or budget.get("single_process") is not True
    ):
        raise RecordError(409, "WORKBENCH_GRANT_SCOPE_INVALID", "grant failed immutable safety scope verification")

    if not (valid_from <= now < expires):
        raise RecordError(409, "WORKBENCH_GRANT_EXPIRED", "workbench authorization is outside its valid time window")

    ws = grant.get("workspace")
    if ws and Path(ws).resolve() != data_dir.resolve():
        raise RecordError(409, "WORKBENCH_WORKSPACE_MISMATCH", "grant workspace does not match active data directory")

    if owner is not None and owner.strip() != str(grant["owner"]).strip():
        raise RecordError(409, "WORKBENCH_OWNER_MISMATCH", "approver identity does not match grant owner")

    if strategy_id not in (grant.get("allowed_strategies") or []):
        raise RecordError(409, "WORKBENCH_STRATEGY_NOT_ALLOWED", f"strategy {strategy_id} not in grant scope")

    if mode not in (grant.get("allowed_modes") or []):
        raise RecordError(409, "WORKBENCH_MODE_NOT_ALLOWED", f"mode {mode} not in grant scope")

    params = spec.get("params") or {}
    end_utc = str(params.get("window.end_utc") or "")
    start_utc = str(params.get("window.start_utc") or "")
    allowed_win = grant.get("allowed_window_utc") or [None, HOLDOUT_CUTOFF_UTC]
    if end_utc > HOLDOUT_CUTOFF_UTC or (allowed_win[1] and end_utc > str(allowed_win[1])):
        raise RecordError(409, "WORKBENCH_HOLDOUT_VIOLATION", "requested window exceeds authorized or holdout cutoff")
    if allowed_win[0] and start_utc < str(allowed_win[0]):
        raise RecordError(409, "WORKBENCH_WINDOW_VIOLATION", "requested start precedes authorized data window")

    if params.get("cost.funding_mode") == "L2_CONTRACT_PROXY":
        assumptions = grant.get("assumptions") or {}
        if not assumptions.get("allow_funding_proxy") or assumptions.get("funding_proxy_rate_8h") is None:
            raise RecordError(
                409,
                "WORKBENCH_FUNDING_PROXY_UNAUTHORIZED",
                "funding proxy requires explicit approval & rate in the L2 authorization contract",
            )

    used = grant_trials_used(data_dir, grant_sha)
    remaining = max_trials - used
    if required_trials < 1 or required_trials > remaining:
        raise RecordError(
            409,
            "WORKBENCH_BUDGET_EXHAUSTED",
            f"required {required_trials} trial(s) exceeds remaining grant budget ({max(0, remaining)}/{max_trials})",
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
) -> dict[str, Any]:
    """Atomically claim spec_sha256 (anti-replay) and append cumulative exploration trials."""
    ledger = data_dir / DEFAULT_LEDGER_RELPATH
    if ledger.with_name("lock.json").exists():
        raise RecordError(409, "WORKBENCH_EXPLORATION_LOCKED", "the exploration ledger is locked")

    digest = str(record["spec_sha256"])
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RecordError(409, "WORKBENCH_INVALID_SHA", "invalid spec_sha256")

    claim_dir = data_dir / CLAIMS_RELPATH / digest[:16]
    payload = {
        "record_id": record["record_id"],
        "kind": kind,
        "strategy_id": (record.get("spec") or {}).get("strategy_id"),
        "mode": (record.get("spec") or {}).get("mode"),
        "spec_sha256": digest,
        "grant_sha256": grant_sha,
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
