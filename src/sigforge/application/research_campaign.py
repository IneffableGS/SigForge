"""Owner-bound research campaigns. No general purpose approval or execution API."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application import research_authoring as ra
from sigforge.layer7_evolution.research import intraday_backtest_job as job
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

REPO = Path(__file__).resolve().parents[3]
RECEIPT = REPO / "docs/governance/2026-12-13-research-campaign.json"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def utc() -> datetime:
    return datetime.now(timezone.utc)


def remaining(grant: dict, root: Path, now: datetime) -> float:
    start = datetime.fromisoformat(grant["not_before"])
    end = datetime.fromisoformat(grant["expires"])
    if (not start <= now < end or (end-start).total_seconds() > grant["limit_seconds"]
            or not 0 < grant["limit_seconds"] <= 28800):
        raise ValueError("CAMPAIGN_WINDOW")
    if (root / "REVOKED").exists():
        raise ValueError("CAMPAIGN_REVOKED")
    return (end-now).total_seconds()


def load_grant(source: Path) -> tuple[dict, Path, dict]:
    # Owner decisions belong to tracked governance, never to submitted payloads.
    grant = json.loads(RECEIPT.read_bytes())
    root = Path(grant["root"])
    if (not root.is_absolute() or root.resolve(strict=True) != root
            or digest(source) != grant["source_sha256"]
            or grant["decision"] != "OWNER_CAMPAIGN_AUTHORIZATION" or grant["version"] != 2
            or grant["scope"] != "EXPLORATORY_ONLY" or grant["authorizes_orders"] is not False):
        raise ValueError("CAMPAIGN_AUTHORITY")
    remaining(grant, root, utc())
    raw = (root / "protocol.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != grant["protocol_sha256"]:
        raise ValueError("PROTOCOL_CHANGED")
    protocol = json.loads(raw)
    for k, v in (("scope", "EXPLORATORY_ONLY"), ("limit_seconds", 28800), ("max_concurrency", 1),
                 ("allow_retries", False)):
        if protocol[k] != v or grant[k] != v:
            raise ValueError("PLAN_LIMITS")
    counts = {k: len(protocol[k]) for k in ("momentum", "har", "pair_controls")}
    counts["screen"] = len(protocol["screen"]["candidates"])
    if counts != grant["planned"] or grant["eligible"] != {**counts, "momentum": len(
        [r for r in protocol["momentum"] if r["status"] == "NEEDS_RECORD"])}:
        raise ValueError("TRIAL_BUDGET")
    return grant, root, protocol


def verify_inputs(grant: dict, root: Path, protocol: dict) -> Path:
    data = root / "data"
    snapshot = data / "research/studies/minute_klines.db"
    if digest(snapshot) != protocol["snapshot"] or any(snapshot.parent.glob(snapshot.name+"-*")):
        raise ValueError("SNAPSHOT_CHANGED")
    if digest(data / "research/intraday_specs.json") != grant["records_sha256"]:
        raise ValueError("RECORDS_CHANGED")
    ledger = data / DEFAULT_LEDGER_RELPATH
    prior = REPO / "data" / DEFAULT_LEDGER_RELPATH
    if (digest(prior) != grant["ledger_prefix_sha256"] or not ledger.read_bytes().startswith(prior.read_bytes())
            or any((p.parent / "lock.json").exists() for p in (ledger, prior))):
        raise ValueError("TRIAL_HISTORY_CHANGED_OR_LOCKED")
    return snapshot


def preflight(grant: dict, data: Path, protocol: dict) -> list[dict]:
    kind = ra.KINDS["intraday_spec"]
    records = kind.store.read(data)[kind.store.key]
    main = kind.store.read(REPO / "data")[kind.store.key]
    used = ra.budget(kind, main, utc().date())
    if used["hard"] and used["used"] + len(records) > used["limit"]:
        raise ValueError("QUARTER_LIMIT")
    seen = {r["spec_sha256"] for r in main}
    metadata = job.available_symbol_coverages(data)
    approved = [x for x in protocol["momentum"] if x["status"] == "NEEDS_RECORD"]
    if len(records) != grant["eligible"]["momentum"] or len(records) != len(approved):
        raise ValueError("COUNT_MISMATCH")
    for planned, record in zip(approved, records, strict=True):
        spec = job.check_spec(planned["payload"], symbols_meta=metadata, today=utc().date())
        sha = ra.spec_sha256(spec)
        if (sha in seen or sha != record["spec_sha256"] or sha != planned["spec_sha256"]
                or spec != record["spec"] or spec["bar_source"] != "1m"
                or record["status"] != ra.PROPOSED or record["kind"] != kind.name):
            raise ValueError("INELIGIBLE_RECORD")
        seen.add(sha)
    return records


def claim(directory: Path, payload: dict) -> None:
    """Unique reservation before any research call. A torn claim never allows a retry."""
    directory.mkdir(exist_ok=False)
    with (directory / "claim.json").open("x", encoding="utf-8") as f:
        json.dump(payload, f, allow_nan=False, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
