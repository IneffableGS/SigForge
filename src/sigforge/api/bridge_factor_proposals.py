"""Factor proposal bridge: propose a library entry defined by an expression; the owner approves, declines or
retires (HG-FACTOR-PROPOSAL-1111, CHG-2026-11-069).

Routes (the read is public like the other ``/api/research`` reads; every write needs the API key, ``api/auth``):

- ``GET  /api/research/factor-proposals``                       proposals, the expression language, the cost of an entry;
- ``POST /api/research/factor-proposals``                       check (``dry_run``) or submit a proposal;
- ``POST /api/research/factor-proposals/{proposal_id}/approve`` the owner's approval: appends the entry to the library file;
- ``POST /api/research/factor-proposals/{proposal_id}/decline`` the owner's refusal (recorded);
- ``POST /api/research/factor-proposals/{proposal_id}/withdraw`` the submitter takes it back;
- ``POST /api/research/factors/{entry_id}/retire``              the owner stops the screening of a library entry.

Approve, decline and retire ask for the entry id typed again and a name, like the preregistration of a
discovery candidate. Nothing here screens, preregisters, qualifies, certifies or authorizes anything: a
proposal's checks read factor values only and run in a subprocess, and an approved entry is screened by the
weekly discovery after the next panel build.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application import factor_proposals as fp

router = APIRouter(prefix="/api", tags=["frontend-bridge-factor-proposals"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


class ProposalReference(BaseModel):
    literature: str | None = Field(default=None, description="a literature registry id")
    record: str | None = Field(default=None, description="or a file in the repository")


class ProposalBody(BaseModel):
    entry_id: str = Field(description="the library entry id, e.g. OICHG-28D-1W")
    factor_id: str = Field(description="the factor id, x_ followed by lowercase letters, digits or _")
    expression: str
    expression_set: str = "v1"
    direction: str = Field(description="long or short")
    rationale: str
    reference: ProposalReference
    submitted_by: str = ""
    hypothesis_id: str | None = Field(default=None, description="the hypothesis record this entry quantifies")
    dry_run: bool = Field(default=False, description="check only: nothing is saved")


class ProposalDecisionBody(BaseModel):
    confirm: str = Field(description="the entry id typed again by the owner")
    approved_by: str = Field(description="the owner's name, recorded with the decision")
    note: str = ""


class ProposalWithdrawBody(BaseModel):
    by: str = Field(description="who withdraws the proposal")
    note: str = ""


class RetireBody(BaseModel):
    confirm: str = Field(description="the entry id typed again by the owner")
    decided_by: str = Field(description="the owner's name, recorded with the decision")
    reason: str


def _refused(exc: fp.ProposalError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail={"code": exc.code, "message": str(exc), "report": exc.report})


@router.get("/research/factor-proposals")
async def bridge_factor_proposals(request: Request) -> dict[str, Any]:
    """Proposals (newest first), the fields and functions of the expression language, and what an entry costs."""
    return await run_in_threadpool(fp.proposal_view, _data(request))


@router.post("/research/factor-proposals")
async def bridge_factor_proposal_submit(request: Request, body: ProposalBody) -> dict[str, Any]:
    """Check a proposal (``dry_run``) or check and save it. The checks never read a forward return."""
    payload = body.model_dump(exclude={"dry_run"})
    try:
        if body.dry_run:
            return {"dry_run": True, "report": await run_in_threadpool(fp.check_proposal, _data(request), payload)}
        return {"dry_run": False, "proposal": await run_in_threadpool(fp.submit_proposal, _data(request), payload)}
    except fp.ProposalError as exc:
        raise _refused(exc) from exc


async def _decide(request: Request, proposal_id: str, body: ProposalDecisionBody, fn) -> dict[str, Any]:
    try:
        return await run_in_threadpool(fn, _data(request), proposal_id, confirm=body.confirm,
                                       approved_by=body.approved_by, note=body.note)
    except fp.ProposalError as exc:
        raise _refused(exc) from exc


@router.post("/research/factor-proposals/{proposal_id}/approve")
async def bridge_factor_proposal_approve(request: Request, proposal_id: str,
                                         body: ProposalDecisionBody) -> dict[str, Any]:
    """Owner approval: the entry is appended to the factor library file; the weekly discovery screens it later."""
    return await _decide(request, proposal_id, body, fp.approve_proposal)


@router.post("/research/factor-proposals/{proposal_id}/decline")
async def bridge_factor_proposal_decline(request: Request, proposal_id: str,
                                         body: ProposalDecisionBody) -> dict[str, Any]:
    """Owner decision not to add the entry (recorded; the proposal is never re-opened)."""
    return await _decide(request, proposal_id, body, fp.decline_proposal)


@router.post("/research/factor-proposals/{proposal_id}/withdraw")
async def bridge_factor_proposal_withdraw(request: Request, proposal_id: str,
                                          body: ProposalWithdrawBody) -> dict[str, Any]:
    """The submitter takes a pending proposal back (recorded)."""
    try:
        return await run_in_threadpool(fp.withdraw_proposal, _data(request), proposal_id, by=body.by, note=body.note)
    except fp.ProposalError as exc:
        raise _refused(exc) from exc


@router.post("/research/factors/{entry_id}/retire")
async def bridge_factor_retire(request: Request, entry_id: str, body: RetireBody) -> dict[str, Any]:
    """Owner decision to stop screening a library entry; the entry and its records stay."""
    try:
        return await run_in_threadpool(fp.retire_entry, _data(request), entry_id, confirm=body.confirm,
                                       decided_by=body.decided_by, reason=body.reason)
    except fp.ProposalError as exc:
        raise _refused(exc) from exc
