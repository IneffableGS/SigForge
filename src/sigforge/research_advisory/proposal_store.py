"""Append-only advisory decision log with proposal fingerprint integrity."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    is_expired,
    proposal_fingerprint,
)


class AdvisoryProposalStore:
    def __init__(self, ledger_path: str | Path) -> None:
        self.path = Path(ledger_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, event: dict) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, sort_keys=True) + "\n")

    def create(self, proposal: ResearchSignalProposal) -> None:
        existing = self.get(proposal.proposal_id)
        if existing is not None:
            raise ValueError("duplicate proposal_id")
        self._append(
            {
                "event": "created",
                "proposal_id": proposal.proposal_id,
                "proposal_fingerprint": proposal_fingerprint(proposal),
                "version": proposal.version,
                "ts_utc": proposal.generated_at_utc.isoformat(),
                "proposal": proposal.model_dump(mode="json"),
                "approver": None,
            }
        )

    def _lines(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            line = json.loads(raw)
            fp = line.get("proposal_fingerprint")
            if not fp or len(fp) != 64:
                raise ValueError("integrity: invalid proposal_fingerprint")
            if "proposal" in line:
                try:
                    proposal = ResearchSignalProposal.model_validate(line["proposal"])
                except Exception as exc:  # noqa: BLE001 - fail closed on any parse error
                    raise ValueError("integrity: proposal content invalid") from exc
                if proposal_fingerprint(proposal) != fp:
                    raise ValueError("integrity: fingerprint mismatch")
            out.append(line)
        return out

    def list(self) -> list[dict]:
        return self._lines()

    def get(self, proposal_id: str) -> dict | None:
        for line in self._lines():
            if line["proposal_id"] == proposal_id and line["event"] == "created":
                return line
        return None

    def _decide(self, proposal_id: str, *, event: str, approver: str) -> dict:
        created = [
            line
            for line in self._lines()
            if line["proposal_id"] == proposal_id and line["event"] == "created"
        ]
        if not created:
            raise ValueError("missing proposal")
        for line in self._lines():
            if line["proposal_id"] == proposal_id and line["event"] in {
                "approved",
                "rejected",
            }:
                raise ValueError("already decided")
        rec = {
            "event": event,
            "proposal_id": proposal_id,
            "proposal_fingerprint": created[0]["proposal_fingerprint"],
            "version": created[0]["version"],
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "approver": approver,
        }
        self._append(rec)
        return rec

    def approve(
        self,
        proposal: ResearchSignalProposal,
        *,
        approver: str,
        now: datetime | None = None,
    ) -> dict:
        if is_expired(proposal, now):
            raise ValueError("expired proposal")
        return self._decide(proposal.proposal_id, event="approved", approver=approver)

    def reject(self, proposal_id: str, *, approver: str) -> dict:
        return self._decide(proposal_id, event="rejected", approver=approver)

    def approval_for(self, proposal_id: str) -> dict | None:
        decided = [
            line
            for line in self._lines()
            if line["proposal_id"] == proposal_id and line["event"] == "approved"
        ]
        return decided[-1] if decided else None
