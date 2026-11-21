"""Factor proposals: how a new entry reaches the factor library (HG-FACTOR-PROPOSAL-1111, CHG-2026-11-069).

A proposal is a library entry defined by a restricted expression (``layer2_factor.expression``) plus a
validation report. Anyone holding the API key may submit one (an AI session included); **only the owner
approves**: the approval asks for the entry id typed again and the approver's name, and appends the entry to
``config/research/discovery/factor_library.json``. Nothing here screens anything: the checks read factor
values only (``factor_proposal_validation``), and the weekly discovery screens the entry once the panels are
rebuilt. Preregistration, qualification, certification and trading authority are untouched.

- **Store.** ``<data>/research/discovery/factor_proposals.json``; a proposal is never deleted, its status goes
  PROPOSED -> APPROVED | DECLINED | WITHDRAWN once, and every step is kept in its ``history``.
- **Library writes.** Append only: the new entry goes after the last one (``append_entry_text``), a retirement
  goes into the top-level ``retired`` list (``append_retired_text``); every existing byte stays where it was.
  The new text must load (``weekly_discovery.load_factor_library``) with the old entries unchanged before it
  replaces the file in one step, under a lock file so two backends cannot interleave.
- **Retiring** an entry keeps it and its records; the weekly discovery stops spending trials on it.
- **Validation** runs ``scripts/research/factor_proposal.py`` in a subprocess with a timeout: no numeric work in
  a request thread of the backend.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.factor_catalog import exploration_ledger_view, noise_benchmark_sharpe, paper_titles
from sigforge.application.research_hypotheses import require_open
from sigforge.application.research_records import RecordError
from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor.expression_panels import FACTOR_ID
from sigforge.layer7_evolution.research import factor_proposal_validation as fpv
from sigforge.layer7_evolution.research import weekly_discovery as wd

REPO_ROOT = Path(__file__).resolve().parents[3]
PROPOSALS_RELPATH = Path("research") / "discovery" / "factor_proposals.json"
LOCK_RELPATH = Path("research") / "discovery" / "factor_library.lock"
VALIDATE_SCRIPT = Path("scripts") / "research" / "factor_proposal.py"
VALIDATE_TIMEOUT_SECONDS = 240
LOCK_WAIT_SECONDS = 10.0
LOCK_STALE_SECONDS = 120.0
STATUS_PROPOSED = "PROPOSED"
STATUS_APPROVED = "APPROVED"
STATUS_DECLINED = "DECLINED"
STATUS_WITHDRAWN = "WITHDRAWN"
DEFAULT_SET = "v1"
EXPRESSION_SETS = ("v1", "v2")  # the operator sets a proposal may use (v2: HG-RESEARCH-AUTHORING-1111)
MAX_ID_CHARS = 40
MAX_TEXT_CHARS = 600
PROPOSAL_ID = re.compile(r"^FP-[0-9]{8}-[0-9]{2,}$")
_THREADS = threading.Lock()

Validator = Callable[[Path, str, str], dict[str, Any]]


def _root(root: Path | str | None) -> Path:
    """The repository root: the argument, or ``REPO_ROOT`` as it is when the call is made."""
    return Path(root) if root is not None else REPO_ROOT


class ProposalError(Exception):
    """``status`` is the HTTP status the bridge returns; ``code`` is stable; ``report`` is the validation
    report when the refusal comes from it."""

    def __init__(self, status: int, code: str, message: str, *, report: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.report = status, code, dict(report) if report is not None else None


# --- the language, for the form ----------------------------------------------------------------------------------

def language(set_version: str = DEFAULT_SET) -> dict[str, Any]:
    """Fields, functions and limits of an operator set (what the proposal form lists next to the input)."""
    ops = ex.load_operator_set(set_version)
    return {
        "expression_set": ops.version,
        "fields": [{"name": name, "family": f.family, "description": f.description} for name, f in ops.fields.items()],
        "functions": [{"name": name, "kind": f.kind, "description": f.description} for name, f in ops.functions.items()],
        "operators": ["+", "-", "*", "/", "unary -"],
        "limits": {"max_chars": ex.MAX_CHARS, "max_nodes": ex.MAX_NODES, "max_depth": ex.MAX_DEPTH,
                   "max_window": ex.MAX_WINDOW},
        "family_start": {f: d.isoformat() for f, d in wd.FAMILY_START.items()},
        "window_start": {f: wd.window_start(f).isoformat() for f in wd.FAMILY_START},
        "panel": wd.EXPRESSION_PANEL,
    }


# --- validation in a subprocess -----------------------------------------------------------------------------------

def run_validation(data_dir: Path, expression: str, set_version: str, *, root: Path | None = None,
                   timeout: float = VALIDATE_TIMEOUT_SECONDS) -> dict[str, Any]:
    """The report of ``scripts/research/factor_proposal.py validate``; ``ValidationUnavailable`` if it cannot run."""
    root = _root(root)
    command = [sys.executable, str(root / VALIDATE_SCRIPT), "validate", "--stdin", "--data-dir",
               str(Path(data_dir).resolve())]
    try:
        done = subprocess.run(command, cwd=root, input=json.dumps({"expression": expression,  # noqa: S603
                                                                  "expression_set": set_version}),
                              capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise fpv.ValidationUnavailable(f"the checks did not finish within {timeout:g} s") from exc
    except OSError as exc:
        raise fpv.ValidationUnavailable(f"the checks could not start: {exc}") from exc
    try:
        body = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise fpv.ValidationUnavailable(f"the checks exited {done.returncode}: {done.stderr.strip()[-300:]}") from exc
    if done.returncode != 0 or "unavailable" in body:
        raise fpv.ValidationUnavailable(str(body.get("unavailable") or f"the checks exited {done.returncode}"))
    return body


# --- the store ----------------------------------------------------------------------------------------------------

def _read_store(data_dir: Path) -> dict[str, Any]:
    path = Path(data_dir) / PROPOSALS_RELPATH
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"proposals": []}
    except (OSError, ValueError) as exc:  # never start a fresh store over one that cannot be read
        raise ProposalError(500, "STORE_UNREADABLE", f"{PROPOSALS_RELPATH.as_posix()} is unreadable: {exc}") from exc
    if not isinstance(body, dict) or not isinstance(body.get("proposals"), list):
        raise ProposalError(500, "STORE_UNREADABLE", f"{PROPOSALS_RELPATH.as_posix()} is not a proposal store")
    return body


def _write_store(data_dir: Path, store: Mapping[str, Any], now: datetime) -> None:
    path = Path(data_dir) / PROPOSALS_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({**store, "updated_at": now.isoformat()}, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _next_id(store: Mapping[str, Any], now: datetime) -> str:
    prefix = f"FP-{now.astimezone(timezone.utc):%Y%m%d}-"
    taken = [int(p["proposal_id"][len(prefix):]) for p in store["proposals"]
             if str(p.get("proposal_id", "")).startswith(prefix)]
    return f"{prefix}{max(taken, default=0) + 1:02d}"


def _text(value: Any, limit: int = MAX_TEXT_CHARS) -> str:
    return str(value).strip()[:limit] if isinstance(value, str) else ""


# --- static checks of a proposal -----------------------------------------------------------------------------------

def _reference(payload: Mapping[str, Any], root: Path) -> tuple[dict[str, str] | None, dict[str, str] | None]:
    ref = payload.get("reference") if isinstance(payload.get("reference"), Mapping) else {}
    paper, record = _text(ref.get("literature"), 120), _text(ref.get("record"), 200)
    if not paper and not record:
        return {}, None
    if paper and record:
        return None, fpv.problem("REFERENCE", "give at most one source: a literature registry id or a file in the repository")
    if paper:
        if paper not in paper_titles(Path(root)):
            return None, fpv.problem("REFERENCE", f"{paper!r} is not in the literature registry")
        return {"literature": paper}, None
    target = (Path(root) / record)
    try:
        inside = target.resolve().is_relative_to(Path(root).resolve())
    except OSError:
        inside = False
    if Path(record).is_absolute() or not inside or not target.is_file():
        return None, fpv.problem("REFERENCE", f"{record!r} is not a file in the repository")
    return {"record": Path(record).as_posix()}, None


def draft_entry(payload: Mapping[str, Any], library: Mapping[str, Any], pending: list[Mapping[str, Any]], *,
                root: Path) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    """The library entry a proposal asks for, or the problems that stop it (ids, expression, source)."""
    problems: list[dict[str, str]] = []
    entry_id, factor = _text(payload.get("entry_id"), 80), _text(payload.get("factor_id"), 80)
    entries = library["entries"]
    if not wd.ENTRY_ID.match(entry_id) or len(entry_id) > MAX_ID_CHARS:
        problems.append(fpv.problem("ENTRY_ID", f"the entry id matches {wd.ENTRY_ID.pattern}, at most {MAX_ID_CHARS} characters"))
    elif any(e["id"] == entry_id for e in entries):
        problems.append(fpv.problem("ENTRY_ID_TAKEN", f"{entry_id} is already in the factor library"))
    elif any(p["entry"]["id"] == entry_id for p in pending):
        problems.append(fpv.problem("ENTRY_ID_TAKEN", f"{entry_id} is already proposed"))
    if not FACTOR_ID.match(factor):
        problems.append(fpv.problem("FACTOR_ID", f"the factor id matches {FACTOR_ID.pattern}"))
    if payload.get("direction") not in ("long", "short"):
        problems.append(fpv.problem("DIRECTION", "the direction is long or short"))
    rationale = _text(payload.get("rationale"))
    if not rationale:
        problems.append(fpv.problem("RATIONALE", "a rationale is required"))
    reference, bad_reference = _reference(payload, root)
    if bad_reference:
        problems.append(bad_reference)
    set_version = _text(payload.get("expression_set"), 20) or DEFAULT_SET
    try:
        parsed = ex.parse(payload.get("expression"), set_version=set_version)
    except ex.ExpressionError as exc:
        return None, [*problems, fpv.problem(exc.code, str(exc))]
    same = [e["id"] for e in entries if e.get("expression_sha256") == parsed.sha256]
    if same:
        problems.append(fpv.problem("DUPLICATE_EXPRESSION", f"the expression is already in the library as {same[0]}"))
    elif any(p["entry"]["expression_sha256"] == parsed.sha256 for p in pending):
        problems.append(fpv.problem("DUPLICATE_EXPRESSION", "the expression is already proposed"))
    if FACTOR_ID.match(factor) and (any(e["factor"] == factor for e in entries)
                                    or any(p["entry"]["factor"] == factor for p in pending)):
        problems.append(fpv.problem("FACTOR_ID_TAKEN", f"factor id {factor} already names another expression"))
    if problems:
        return None, problems
    return {"id": entry_id, "factor": factor, "family": ex.derive_family(parsed.families), "panel": wd.EXPRESSION_PANEL,
            "direction": payload["direction"], "expression": parsed.canonical, "expression_set": parsed.set_version,
            "expression_sha256": parsed.sha256, "families": list(parsed.families),
            "lookback_days": parsed.lookback_days, "rationale": rationale, "reference": reference}, []


# --- appending to the library file ----------------------------------------------------------------------------------

def _skip(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def _top_level_spans(text: str) -> dict[str, tuple[int, int]]:
    """key -> (start, end) of each top-level value of the JSON object ``text`` (``text[start:end]`` is the value)."""
    decoder = json.JSONDecoder()
    i = _skip(text, 0)
    if text[i:i + 1] != "{":
        raise ValueError("the library file is not a JSON object")
    spans: dict[str, tuple[int, int]] = {}
    i = _skip(text, i + 1)
    while text[i:i + 1] != "}":
        key, i = decoder.raw_decode(text, i)
        i = _skip(text, i)
        if not isinstance(key, str) or text[i:i + 1] != ":":
            raise ValueError("the library file is not a JSON object")
        start = _skip(text, i + 1)
        _, end = decoder.raw_decode(text, start)
        spans[key] = (start, end)
        i = _skip(text, end)
        if text[i:i + 1] == ",":
            i = _skip(text, i + 1)
    return spans


def _last_item_end(text: str, span: tuple[int, int]) -> int | None:
    """Index just after the last element of the array at ``span``; ``None`` when the array is empty."""
    start, end = span
    if text[start] != "[" or text[end - 1] != "]":
        raise ValueError("expected a JSON array")
    i = end - 2
    while i > start and text[i] in " \t\r\n":
        i -= 1
    return None if i == start else i + 1


def _newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def entry_text(entry: Mapping[str, Any], *, newline: str = "\n") -> str:
    """One entry in the library file's layout: an object over a few lines, keys in a fixed order."""
    groups = (("id", "factor", "family", "panel", "direction"),
              ("expression", "expression_set", "expression_sha256", "families", "lookback_days"),
              ("rationale", "reference"), ("proposal",))
    known = {k for group in groups for k in group}
    if set(entry) - known:
        raise ValueError(f"unexpected entry keys: {sorted(set(entry) - known)}")
    lines = [json.dumps({k: entry[k] for k in group if k in entry}, ensure_ascii=False)[1:-1] for group in groups]
    return "    {" + f",{newline}     ".join(line for line in lines if line) + "}"


def append_entry_text(text: str, entry: Mapping[str, Any]) -> str:
    """``text`` with ``entry`` after the last library entry; every existing character keeps its place."""
    at = _last_item_end(text, _top_level_spans(text)["entries"])
    if at is None:
        raise ValueError("the library has no entries")
    nl = _newline(text)
    return f"{text[:at]},{nl}{entry_text(entry, newline=nl)}{text[at:]}"


def append_retired_text(text: str, record: Mapping[str, Any]) -> str:
    """``text`` with ``record`` at the end of the top-level ``retired`` list (created after ``entries`` if absent)."""
    spans = _top_level_spans(text)
    nl = _newline(text)
    line = "    " + json.dumps(dict(record), ensure_ascii=False)
    if "retired" not in spans:
        at = spans["entries"][1]
        return f'{text[:at]},{nl}  "retired": [{nl}{line}{nl}  ]{text[at:]}'
    at = _last_item_end(text, spans["retired"])
    if at is None:
        start = spans["retired"][0]
        return f"{text[:start + 1]}{nl}{line}{nl}  {text[spans['retired'][1] - 1:]}"
    return f"{text[:at]},{nl}{line}{text[at:]}"


@contextmanager
def _library_lock(data_dir: Path):
    """One writer of the library file at a time, across processes (two backends may serve the same workspace)."""
    path = Path(data_dir) / LOCK_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            with suppress(OSError):
                if time.time() - path.stat().st_mtime > LOCK_STALE_SECONDS:  # a writer that died mid-way
                    path.unlink()
                    continue
            if time.monotonic() > deadline:
                raise ProposalError(409, "LIBRARY_BUSY", "another change of the factor library is in progress") from None
            time.sleep(0.05)
    try:
        os.close(fd)
        yield
    finally:
        with suppress(OSError):
            path.unlink()


def _replace_library(root: Path, old: bytes, new_text: str, *, added: Mapping[str, Any] | None,
                     retired: Mapping[str, Any] | None) -> str:
    """Check ``new_text`` against the file as read (``old``) and put it in place in one step; the new library hash.

    The new text must load as a library whose entries are the old ones (plus ``added`` at the end) and whose
    other keys are unchanged (plus ``retired`` at the end of the retired list)."""
    path = Path(root) / wd.LIBRARY_PATH
    before = json.loads(old)
    after = json.loads(new_text)
    want_entries = [*before["entries"], dict(added)] if added is not None else before["entries"]
    want_retired = [*(before.get("retired") or []), dict(retired)] if retired is not None else before.get("retired")
    rest = lambda body: {k: v for k, v in body.items() if k not in ("entries", "retired")}  # noqa: E731
    if after["entries"] != want_entries or after.get("retired") != want_retired or rest(after) != rest(before):
        raise ProposalError(500, "LIBRARY_WRITE", "the appended library text does not parse to the intended change")
    fd, name = tempfile.mkstemp(prefix="factor_library.", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(new_text.encode("utf-8"))
        try:
            loaded = wd.load_factor_library(tmp, root=root)
        except (OSError, ValueError) as exc:
            raise ProposalError(409, "ENTRY_INVALID", f"the factor library would not load: {exc}") from exc
        if path.read_bytes() != old:
            raise ProposalError(409, "LIBRARY_CHANGED", "the factor library changed while the change was prepared")
        os.replace(tmp, path)
    finally:
        with suppress(OSError):
            tmp.unlink()
    return loaded["library_sha256"]


def _load_library(root: Path) -> tuple[bytes, dict[str, Any]]:
    path = Path(root) / wd.LIBRARY_PATH
    try:
        raw = path.read_bytes()
        return raw, wd.load_factor_library(path, root=root)
    except (OSError, ValueError) as exc:
        raise ProposalError(409, "LIBRARY_UNREADABLE", f"factor library unreadable: {exc}") from exc


# --- submit, decide, retire -----------------------------------------------------------------------------------------

def _pending(store: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [p for p in store["proposals"] if p.get("status") == STATUS_PROPOSED]


def check_proposal(data_dir: Path, payload: Mapping[str, Any], *, root: Path | None = None,
                   validator: Validator | None = None) -> dict[str, Any]:
    """The validation report of a proposal that is not saved (the form's "check" button)."""
    with _THREADS:
        _, library = _load_library(_root(root))
        pending = _pending(_read_store(Path(data_dir)))
    return _report(Path(data_dir), payload, library, pending, root=_root(root), validator=validator)[1]


def _report(data_dir: Path, payload: Mapping[str, Any], library: Mapping[str, Any], pending: list, *, root: Path,
            validator: Validator | None) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    entry, problems = draft_entry(payload, library, pending, root=root)
    empty = {"static": None, "coverage": None, "degenerate": None, "similarity": None, "truncation": None,
             "warnings": [], "note": fpv.NOTE}
    if entry is None and not any(p["code"] in _EXPRESSION_CODES for p in problems):
        with suppress(ex.ExpressionError):  # the expression itself is fine: still show what it parses to
            parsed = ex.parse(payload.get("expression"), set_version=_text(payload.get("expression_set"), 20) or DEFAULT_SET)
            empty["static"] = fpv.static_facts(parsed)
    if entry is None:
        return None, {**empty, "problems": problems, "ok": False}
    run = validator or (lambda d, text, version: run_validation(d, text, version, root=root))
    try:
        report = run(data_dir, entry["expression"], entry["expression_set"])
    except fpv.ValidationUnavailable as exc:
        return None, {**empty, "static": fpv.static_facts(ex.parse(entry["expression"], set_version=entry["expression_set"])),
                      "problems": [fpv.problem("VALIDATION_UNAVAILABLE", str(exc))], "ok": False}
    return (entry if not report["problems"] else None), {**report, "ok": not report["problems"]}


_EXPRESSION_CODES = frozenset({"SYNTAX", "NOT_ALLOWED", "UNKNOWN_NAME", "BAD_ARGUMENT", "TOO_LONG", "TOO_COMPLEX",
                               "NO_FIELD", "UNKNOWN_SET"})


def submit_proposal(data_dir: Path, payload: Mapping[str, Any], *, now: datetime | None = None,
                    root: Path | None = None, validator: Validator | None = None) -> dict[str, Any]:
    """Validate and save a proposal; ``ProposalError`` 422 with the report when it has problems."""
    data_dir, root = Path(data_dir), _root(root)
    now = now or datetime.now(timezone.utc)
    submitted_by = _text(payload.get("submitted_by"), 80)
    if not submitted_by:
        raise ProposalError(422, "SUBMITTED_BY", "the submitter's name is required")
    try:  # the hypothesis record this proposal quantifies, if one was named (research_hypotheses)
        hypothesis_id = require_open(data_dir, payload.get("hypothesis_id"))
    except RecordError as exc:
        raise ProposalError(exc.status if exc.status != 404 else 422, "HYPOTHESIS", str(exc)) from exc
    with _THREADS:
        _, library = _load_library(root)
        pending = _pending(_read_store(data_dir))
    entry, report = _report(data_dir, payload, library, pending, root=root, validator=validator)  # may take a while
    if entry is None:
        raise ProposalError(422, "PROPOSAL_INVALID", "; ".join(p["message"] for p in report["problems"]), report=report)
    with _THREADS:
        store = _read_store(data_dir)
        _, problems = draft_entry(payload, _load_library(root)[1], _pending(store), root=root)  # ids taken meanwhile
        if problems:
            raise ProposalError(409, problems[0]["code"], problems[0]["message"], report={**report, "problems": problems,
                                                                                         "ok": False})
        proposal = {"proposal_id": _next_id(store, now), "status": STATUS_PROPOSED, "submitted_by": submitted_by,
                    "submitted_at": now.isoformat(), "hypothesis_id": hypothesis_id, "entry": entry,
                    "validation": report,
                    "library_sha256": library["library_sha256"], "decided_by": None, "decided_at": None,
                    "decision_note": None,
                    "history": [{"at": now.isoformat(), "by": submitted_by, "action": STATUS_PROPOSED, "note": ""}]}
        store["proposals"].append(proposal)
        _write_store(data_dir, store, now)
    return proposal


def _open(store: Mapping[str, Any], proposal_id: str) -> dict[str, Any]:
    proposal = next((p for p in store["proposals"] if p.get("proposal_id") == proposal_id), None)
    if proposal is None:
        raise ProposalError(404, "UNKNOWN_PROPOSAL", f"no factor proposal {proposal_id!r}")
    return proposal


def _confirmed(proposal: Mapping[str, Any], confirm: Any, name: Any) -> str:
    if _text(confirm, 80) != proposal["entry"]["id"]:
        raise ProposalError(422, "CONFIRM", "type the entry id exactly to confirm")
    who = _text(name, 80)
    if not who:
        raise ProposalError(422, "DECIDED_BY", "the name of who decides is required")
    if proposal.get("status") != STATUS_PROPOSED:
        raise ProposalError(409, "NOT_PROPOSED", f"{proposal['proposal_id']} is {proposal.get('status')}, not {STATUS_PROPOSED}")
    return who


def _decide(proposal: dict[str, Any], status: str, who: str, note: Any, now: datetime) -> None:
    proposal.update(status=status, decided_by=who, decided_at=now.isoformat(), decision_note=_text(note))
    proposal["history"] = [*proposal.get("history", []),
                           {"at": now.isoformat(), "by": who, "action": status, "note": _text(note)}]


def approve_proposal(data_dir: Path, proposal_id: str, *, confirm: str, approved_by: str, note: str = "",
                     now: datetime | None = None, root: Path | None = None) -> dict[str, Any]:
    """The owner's approval: append the entry to the library file, then mark the proposal APPROVED."""
    data_dir, root = Path(data_dir), _root(root)
    now = now or datetime.now(timezone.utc)
    with _THREADS, _library_lock(data_dir):
        store = _read_store(data_dir)
        proposal = _open(store, proposal_id)
        who = _confirmed(proposal, confirm, approved_by)
        raw, library = _load_library(root)
        entry = {**proposal["entry"], "proposal": {"id": proposal_id, "approved_by": who, "approved_at": now.isoformat()}}
        taken = [e["id"] for e in library["entries"]
                 if e["id"] == entry["id"] or e["factor"] == entry["factor"]
                 or e.get("expression_sha256") == entry["expression_sha256"]]
        if taken:
            raise ProposalError(409, "LIBRARY_CONFLICT", f"the library now has {taken[0]} with this id, factor or expression")
        try:
            new_text = append_entry_text(raw.decode("utf-8"), entry)
        except (ValueError, KeyError, UnicodeDecodeError) as exc:
            raise ProposalError(409, "LIBRARY_UNREADABLE", f"cannot append to the factor library: {exc}") from exc
        sha = _replace_library(root, raw, new_text, added=entry, retired=None)
        _decide(proposal, STATUS_APPROVED, who, note, now)
        proposal["library_sha256_after"] = sha
        _write_store(data_dir, store, now)
    return {"ok": True, "proposal_id": proposal_id, "status": STATUS_APPROVED, "entry_id": entry["id"],
            "library": wd.LIBRARY_PATH.as_posix(), "library_sha256": sha,
            "next": ["python scripts/research/build_research_panels.py", "python scripts/research/weekly_discovery.py"]}


def decline_proposal(data_dir: Path, proposal_id: str, *, confirm: str, approved_by: str, note: str = "",
                     now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    with _THREADS:
        store = _read_store(Path(data_dir))
        proposal = _open(store, proposal_id)
        _decide(proposal, STATUS_DECLINED, _confirmed(proposal, confirm, approved_by), note, now)
        _write_store(Path(data_dir), store, now)
    return {"ok": True, "proposal_id": proposal_id, "status": STATUS_DECLINED}


def withdraw_proposal(data_dir: Path, proposal_id: str, *, by: str, note: str = "",
                      now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    with _THREADS:
        store = _read_store(Path(data_dir))
        proposal = _open(store, proposal_id)
        who = _confirmed(proposal, proposal["entry"]["id"], by)
        _decide(proposal, STATUS_WITHDRAWN, who, note, now)
        _write_store(Path(data_dir), store, now)
    return {"ok": True, "proposal_id": proposal_id, "status": STATUS_WITHDRAWN}


def retire_entry(data_dir: Path, entry_id: str, *, confirm: str, decided_by: str, reason: str,
                 now: datetime | None = None, root: Path | None = None) -> dict[str, Any]:
    """The owner's decision to stop screening a library entry; the entry and its records stay."""
    data_dir, root = Path(data_dir), _root(root)
    now = now or datetime.now(timezone.utc)
    with _THREADS, _library_lock(data_dir):
        raw, library = _load_library(root)
        if not any(e["id"] == entry_id for e in library["entries"]):
            raise ProposalError(404, "UNKNOWN_FACTOR_ENTRY", f"no factor library entry {entry_id!r}")
        if _text(confirm, 80) != entry_id:
            raise ProposalError(422, "CONFIRM", "type the entry id exactly to confirm")
        who, why = _text(decided_by, 80), _text(reason)
        if not who or not why:
            raise ProposalError(422, "DECIDED_BY", "the name of who decides and a reason are required")
        if entry_id in wd.retired_ids(library):
            raise ProposalError(409, "ALREADY_RETIRED", f"{entry_id} is already retired")
        record = {"id": entry_id, "at": now.isoformat(), "by": who, "reason": why}
        try:
            new_text = append_retired_text(raw.decode("utf-8"), record)
        except (ValueError, KeyError, UnicodeDecodeError) as exc:
            raise ProposalError(409, "LIBRARY_UNREADABLE", f"cannot append to the factor library: {exc}") from exc
        sha = _replace_library(root, raw, new_text, added=None, retired=record)
    return {"ok": True, "entry_id": entry_id, "retired": record, "library": wd.LIBRARY_PATH.as_posix(),
            "library_sha256": sha}


# --- the read model -------------------------------------------------------------------------------------------------

def pending_summary(data_dir: Path) -> list[dict[str, Any]] | None:
    """Proposals waiting for the owner, oldest first; ``None`` when the store cannot be read."""
    try:
        pending = _pending(_read_store(Path(data_dir)))
    except ProposalError:
        return None
    return [{"proposal_id": p["proposal_id"], "entry_id": p["entry"]["id"], "submitted_by": p.get("submitted_by"),
             "submitted_at": p.get("submitted_at")} for p in pending]


def proposal_view(data_dir: Path, *, root: Path | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Proposals (newest first), the language of the form, and what one more library entry costs."""
    data_dir, root = Path(data_dir), _root(root)
    detail = None
    try:
        proposals = list(reversed(_read_store(data_dir)["proposals"]))
    except ProposalError as exc:
        proposals, detail = [], str(exc)
    ledger = exploration_ledger_view(data_dir, now=now)
    total, sample = int(ledger["total"]), ledger["noise_benchmark"]["sample_periods"]
    try:
        library = wd.load_factor_library(root=root)
        size, retired = len(library["entries"]), len(wd.retired_ids(library))
    except (OSError, ValueError):
        size = retired = None
    return {
        "proposals": proposals, "pending": sum(p.get("status") == STATUS_PROPOSED for p in proposals),
        "detail": detail, "language": language(), "languages": {v: language(v) for v in EXPRESSION_SETS},
        "thresholds": {"reject_above": fpv.REJECT_ABOVE, "warn_above": fpv.WARN_ABOVE, "min_weeks": fpv.MIN_WEEKS,
                       "min_symbols": fpv.MIN_SYMBOLS, "degenerate_share": fpv.DEGENERATE_SHARE},
        "cost": {"trials_now": total, "trials_after": total + 1, "sample_periods": sample,
                 "noise_benchmark_now": noise_benchmark_sharpe(total, sample),
                 "noise_benchmark_after": noise_benchmark_sharpe(total + 1, sample),
                 "library_entries": size, "library_retired": retired,
                 "rescreen": "once per data quarter", "next_full_screen": ledger.get("next_full_screen")},
        "literature": [{"paper_id": pid, "title": title} for pid, title in sorted(paper_titles(root).items())],
        "validation_note": fpv.NOTE, "stat_kind": "EXPLORATORY",
        "source": "factor proposals / factor library / exploration ledger (read-only)",
    }
