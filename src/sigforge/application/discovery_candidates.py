"""Owner decisions on weekly discovery candidates (HG-UNIVERSE-DISCOVERY-1105 item 4, CHG-2026-11-023).

Decision ③ 甲: automation stops at "待预注册候选"; the owner preregisters (or declines) one on the research
screening page. Both need the typed candidate id and the approver's name; the API key is enforced by the
``/api`` write rule. Preregistering freezes ``discovered_unit`` spec + lock once (never overwritten) and marks
the candidate PREREGISTERED; declining only records the decision. No model output, signal or order is
involved: the unit's forward evaluation is run by ``run_single_evaluations`` like every other unit.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.research import discovered_unit as du
from sigforge.layer7_evolution.research import weekly_discovery as wd

CANDIDATES_RELPATH = Path("research") / "discovery" / "candidates.json"
WEEKLY_STATUS_RELPATH = Path("research") / "discovery" / "weekly_status.json"
_LOCK = threading.Lock()


class CandidateDecisionError(Exception):
    """``status`` is the HTTP status the bridge returns (404 unknown, 409 wrong state, 422 bad input)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _read(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(path: Path, body: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def candidate_view(data_dir: Path) -> dict[str, Any]:
    """Candidates, the last weekly run and the preregistered discovered units (read-only)."""
    state = _read(data_dir / CANDIDATES_RELPATH) or {}
    candidates = []
    for cid, c in sorted((state.get("candidates") or {}).items()):
        candidates.append({"candidate_id": cid, **{k: c.get(k) for k in (
            "factor", "panel", "direction", "status", "first_batch", "latest", "unit_id", "preregistered_at",
            "decided_by", "decided_at", "decision_note")}, "screens": len(c.get("screens") or [])})
    prereg = []
    for path in sorted((data_dir / du.PREREG_RELDIR).glob(f"{du.UNIT_PREFIX}*.json")):
        if path.name.endswith("-lock.json"):
            continue
        spec = _read(path) or {}
        prereg.append({k: spec.get(k) for k in ("unit_id", "factor", "direction", "forward_start", "approved_by",
                                                 "approved_at", "looks", "gate")})
    return {"candidates": candidates, "candidate_rule": wd.SELECTION_RULE,
            "weekly_discovery": _read(data_dir / WEEKLY_STATUS_RELPATH), "preregistrations": prereg}


def _checked(data_dir: Path, candidate_id: str, confirm: str, approved_by: str) -> tuple[Path, dict, dict]:
    path = data_dir / CANDIDATES_RELPATH
    state = _read(path)
    candidate = ((state or {}).get("candidates") or {}).get(candidate_id)
    if candidate is None:
        raise CandidateDecisionError(404, f"no discovery candidate {candidate_id!r}")
    if str(confirm or "").strip() != candidate_id:
        raise CandidateDecisionError(422, "type the candidate id exactly to confirm")
    if not str(approved_by or "").strip():
        raise CandidateDecisionError(422, "the approver's name is required")
    if candidate.get("status") != wd.STATUS_PENDING:
        raise CandidateDecisionError(409, f"{candidate_id} is {candidate.get('status')}, not {wd.STATUS_PENDING}")
    return path, state, candidate


def preregister_candidate(data_dir: Path, candidate_id: str, *, confirm: str, approved_by: str, note: str = "",
                          now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    with _LOCK:
        path, state, candidate = _checked(data_dir, candidate_id, confirm, approved_by)
        try:
            library = wd.load_factor_library()
        except (OSError, ValueError) as exc:
            raise CandidateDecisionError(422, f"factor library unreadable: {exc}") from exc
        entry = next((e for e in library["entries"] if e["id"] == candidate_id), None)
        if entry is None:
            raise CandidateDecisionError(422, f"{candidate_id} is no longer in the factor library")
        try:
            spec = du.preregistration_spec(candidate, entry, approved_by=approved_by, note=note, now=now,
                                           library_sha256=library["library_sha256"])
            spec_path, lock_path = du.write_preregistration(spec, data_dir)
        except du.PreregistrationError as exc:
            raise CandidateDecisionError(422, str(exc)) from exc
        except FileExistsError as exc:
            raise CandidateDecisionError(409, f"{spec['unit_id']} is already preregistered") from exc
        candidate.update(status=wd.STATUS_PREREGISTERED, unit_id=spec["unit_id"], preregistered_at=now.isoformat(),
                         decided_by=spec["approved_by"], decided_at=now.isoformat(), decision_note=spec["approval_note"])
        _write(path, state)
    return {"ok": True, "unit_id": spec["unit_id"], "forward_start": spec["forward_start"],
            "spec": spec_path.name, "lock": lock_path.name}


def decline_candidate(data_dir: Path, candidate_id: str, *, confirm: str, approved_by: str, note: str = "",
                      now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    with _LOCK:
        path, state, candidate = _checked(data_dir, candidate_id, confirm, approved_by)
        candidate.update(status=wd.STATUS_DECLINED, decided_by=str(approved_by).strip(), decided_at=now.isoformat(),
                         decision_note=str(note or "").strip())
        _write(path, state)
    return {"ok": True, "candidate_id": candidate_id, "status": wd.STATUS_DECLINED}
