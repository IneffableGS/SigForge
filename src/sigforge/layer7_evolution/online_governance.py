"""Sprint 22: Online Learning governance (ADR-0303 formalization).

Governance ONLY: policy snapshots, read-only adaptation ticks, and human
resolved proposals. Never auto-accepts proposals, never auto-adjusts optimizer
weights, never touches trading. Ticks are only recorded under an explicit
dry_run policy (fail-closed otherwise).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def _fingerprint(core: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(core).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class OnlinePolicy:
    policy_id: str
    enabled: bool
    mode: str
    scope: str
    config_fingerprint: str
    operator: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "enabled": self.enabled,
            "mode": self.mode,
            "scope": self.scope,
            "config_fingerprint": self.config_fingerprint,
            "operator": self.operator,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


@dataclass(frozen=True)
class AdaptationTick:
    tick_id: str
    model_ids: tuple[str, ...]
    decay_metrics: dict[str, Any]
    operator: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tick_id": self.tick_id,
            "model_ids": list(self.model_ids),
            "decay_metrics": dict(self.decay_metrics),
            "operator": self.operator,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


@dataclass(frozen=True)
class OnlineProposal:
    proposal_id: str
    model_id: str
    patch_fingerprint: str
    operator: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "model_id": self.model_id,
            "patch_fingerprint": self.patch_fingerprint,
            "operator": self.operator,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


@dataclass(frozen=True)
class ProposalResolution:
    proposal_id: str
    status: str
    operator: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "status": self.status,
            "operator": self.operator,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


class OnlineLearningGovernanceRegistry:
    """Append-only governance ledger (INSERT + SELECT only)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS online_policies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    policy_id TEXT NOT NULL, enabled INTEGER NOT NULL,
                    mode TEXT NOT NULL, scope TEXT NOT NULL,
                    config_fingerprint TEXT NOT NULL, operator TEXT NOT NULL,
                    created_at TEXT NOT NULL, receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS adaptation_ticks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tick_id TEXT NOT NULL, model_ids TEXT NOT NULL,
                    decay_metrics TEXT NOT NULL, operator TEXT NOT NULL,
                    created_at TEXT NOT NULL, receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS online_proposals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL, model_id TEXT NOT NULL,
                    patch_fingerprint TEXT NOT NULL, operator TEXT NOT NULL,
                    created_at TEXT NOT NULL, receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS proposal_resolutions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL, status TEXT NOT NULL,
                    operator TEXT NOT NULL, created_at TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def register_policy(
        self,
        *,
        enabled: bool,
        mode: str,
        scope: str,
        config_fingerprint: str,
        operator: str,
        created_at: str | None = None,
    ) -> OnlinePolicy:
        policy_id = f"policy_{_fingerprint({'scope': scope, 'config_fingerprint': config_fingerprint, 'created_at': created_at or datetime.now(timezone.utc).isoformat()})[:12]}"
        core = {
            "policy_id": policy_id,
            "enabled": bool(enabled),
            "mode": mode,
            "scope": scope,
            "config_fingerprint": config_fingerprint,
            "operator": operator,
        }
        policy = OnlinePolicy(
            policy_id=policy_id,
            enabled=bool(enabled),
            mode=mode,
            scope=scope,
            config_fingerprint=config_fingerprint,
            operator=operator,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=_fingerprint(core),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO online_policies
                    (policy_id, enabled, mode, scope, config_fingerprint,
                     operator, created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    policy.policy_id,
                    1 if policy.enabled else 0,
                    policy.mode,
                    policy.scope,
                    policy.config_fingerprint,
                    policy.operator,
                    policy.created_at,
                    policy.receipt_hash,
                ),
            )
            conn.commit()
        return policy

    def history_policies(self) -> list[OnlinePolicy]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM online_policies ORDER BY id ASC"
            ).fetchall()
        return [
            OnlinePolicy(
                policy_id=r["policy_id"],
                enabled=bool(r["enabled"]),
                mode=r["mode"],
                scope=r["scope"],
                config_fingerprint=r["config_fingerprint"],
                operator=r["operator"],
                created_at=r["created_at"],
                receipt_hash=r["receipt_hash"],
            )
            for r in rows
        ]

    def effective_policy(self) -> OnlinePolicy | None:
        policies = self.history_policies()
        return policies[-1] if policies else None

    def record_tick(
        self,
        *,
        model_ids: list[str] | tuple[str, ...],
        decay_metrics: dict[str, Any],
        operator: str,
        created_at: str | None = None,
    ) -> AdaptationTick:
        policy = self.effective_policy()
        if policy is None:
            raise ValueError("online learning policy missing (fail-closed)")
        if policy.enabled or policy.mode != "dry_run":
            raise ValueError(
                "tick denied: policy must be disabled + dry_run (fail-closed)"
            )
        tick_id = f"tick_{_fingerprint({'model_ids': sorted(model_ids), 'created_at': created_at or datetime.now(timezone.utc).isoformat()})[:12]}"
        core = {
            "tick_id": tick_id,
            "model_ids": sorted(model_ids),
            "decay_metrics": decay_metrics,
            "operator": operator,
        }
        tick = AdaptationTick(
            tick_id=tick_id,
            model_ids=tuple(sorted(model_ids)),
            decay_metrics=dict(decay_metrics),
            operator=operator,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=_fingerprint(core),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO adaptation_ticks
                    (tick_id, model_ids, decay_metrics, operator, created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    tick.tick_id,
                    json.dumps(list(tick.model_ids)),
                    json.dumps(tick.decay_metrics, sort_keys=True),
                    tick.operator,
                    tick.created_at,
                    tick.receipt_hash,
                ),
            )
            conn.commit()
        return tick

    def history_ticks(self) -> list[AdaptationTick]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM adaptation_ticks ORDER BY id ASC"
            ).fetchall()
        return [
            AdaptationTick(
                tick_id=r["tick_id"],
                model_ids=tuple(json.loads(r["model_ids"])),
                decay_metrics=dict(json.loads(r["decay_metrics"])),
                operator=r["operator"],
                created_at=r["created_at"],
                receipt_hash=r["receipt_hash"],
            )
            for r in rows
        ]

    def submit_proposal(
        self,
        *,
        model_id: str,
        patch_fingerprint: str,
        operator: str,
        created_at: str | None = None,
    ) -> OnlineProposal:
        proposal_id = f"prop_{_fingerprint({'model_id': model_id, 'patch_fingerprint': patch_fingerprint, 'created_at': created_at or datetime.now(timezone.utc).isoformat()})[:12]}"
        core = {
            "proposal_id": proposal_id,
            "model_id": model_id,
            "patch_fingerprint": patch_fingerprint,
            "operator": operator,
        }
        proposal = OnlineProposal(
            proposal_id=proposal_id,
            model_id=model_id,
            patch_fingerprint=patch_fingerprint,
            operator=operator,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=_fingerprint(core),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO online_proposals
                    (proposal_id, model_id, patch_fingerprint, operator,
                     created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal.proposal_id,
                    proposal.model_id,
                    proposal.patch_fingerprint,
                    proposal.operator,
                    proposal.created_at,
                    proposal.receipt_hash,
                ),
            )
            conn.commit()
        return proposal

    def resolve_proposal(
        self,
        proposal_id: str,
        *,
        status: str,
        operator: str,
        created_at: str | None = None,
    ) -> ProposalResolution:
        if status not in {"accepted", "declined"}:
            raise ValueError(f"invalid resolution status: {status}")
        core = {
            "proposal_id": proposal_id,
            "status": status,
            "operator": operator,
        }
        resolution = ProposalResolution(
            proposal_id=proposal_id,
            status=status,
            operator=operator,
            created_at=created_at or datetime.now(timezone.utc).isoformat(),
            receipt_hash=_fingerprint(core),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO proposal_resolutions
                    (proposal_id, status, operator, created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    resolution.proposal_id,
                    resolution.status,
                    resolution.operator,
                    resolution.created_at,
                    resolution.receipt_hash,
                ),
            )
            conn.commit()
        return resolution

    def history_proposals(self) -> list[OnlineProposal]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM online_proposals ORDER BY id ASC"
            ).fetchall()
        return [
            OnlineProposal(
                proposal_id=r["proposal_id"],
                model_id=r["model_id"],
                patch_fingerprint=r["patch_fingerprint"],
                operator=r["operator"],
                created_at=r["created_at"],
                receipt_hash=r["receipt_hash"],
            )
            for r in rows
        ]

    def history_resolutions(self, proposal_id: str) -> list[ProposalResolution]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM proposal_resolutions WHERE proposal_id = ? "
                "ORDER BY id ASC",
                (proposal_id,),
            ).fetchall()
        return [
            ProposalResolution(
                proposal_id=r["proposal_id"],
                status=r["status"],
                operator=r["operator"],
                created_at=r["created_at"],
                receipt_hash=r["receipt_hash"],
            )
            for r in rows
        ]

    def effective_proposal_status(self, proposal_id: str) -> str:
        resolutions = self.history_resolutions(proposal_id)
        return resolutions[-1].status if resolutions else "proposed"


@dataclass(frozen=True)
class OnlineGovernanceStatus:
    guarded: bool
    policy: OnlinePolicy | None
    tick_count: int
    proposal_count: int
    accepted_count: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "guarded": self.guarded,
            "policy": self.policy.to_dict() if self.policy is not None else None,
            "tick_count": self.tick_count,
            "proposal_count": self.proposal_count,
            "accepted_count": self.accepted_count,
            "reasons": list(self.reasons),
        }


def build_online_governance_status(
    registry: OnlineLearningGovernanceRegistry,
) -> OnlineGovernanceStatus:
    policy = registry.effective_policy()
    reasons: list[str] = []
    guarded = policy is not None and not policy.enabled and policy.mode == "dry_run"
    if policy is None:
        reasons.append("no policy (ticks fail-closed)")
    elif not guarded:
        reasons.append("policy not dry_run (ticks fail-closed)")
    proposals = registry.history_proposals()
    accepted = sum(
        1 for p in proposals
        if registry.effective_proposal_status(p.proposal_id) == "accepted"
    )
    return OnlineGovernanceStatus(
        guarded=guarded,
        policy=policy,
        tick_count=len(registry.history_ticks()),
        proposal_count=len(proposals),
        accepted_count=accepted,
        reasons=tuple(reasons),
    )
