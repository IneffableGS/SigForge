"""One-shot governed Python adapter for L1 CS-MAPT cross-sectional factor statistics."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.research_records import RecordError, claim, spec_sha256
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer2_factor.cs_mapt_l1 import (
    ALL_SUPPORTED_FACTORS,
    FoldSpec,
    build_causal_frames,
    build_forward_labels,
    evaluate_l1_study,
    resample_minutes_to_hourly,
)
from sigforge.layer2_factor.multiscale import SectorMembership

KIND = "cs_mapt_l1"
PROPOSAL_RELPATH = Path("config/research/cs_mapt_l1_first_batch.json")
GRANT_RELPATH = Path("docs/governance/cs_mapt_l1_owner.json")
CLAIM_RELPATH = Path("research/cs_mapt_l1/attempt")
CODE_FILES = (
    "src/sigforge/layer2_factor/cs_mapt_l1.py",
    "src/sigforge/application/cs_mapt_l1_job.py",
    "src/sigforge/application/research_authoring.py",
    "src/sigforge/application/research_records.py",
    "src/sigforge/application/research_runs.py",
    "scripts/research/research_run.py",
)
HOLDOUT_CUTOFF_UTC = "2026-12-01"


def _digest(path: Path, *, lf: bool) -> str:
    if lf:
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _ms(day_iso: str) -> int:
    return int(datetime.fromisoformat(day_iso).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _check_file_hash(base: Path, relative: str, expected_sha: str, *, lf: bool = False) -> Path:
    base_res = base.resolve(strict=True)
    p = (base_res / relative).resolve(strict=True)
    if (Path(relative).is_absolute() or not p.is_relative_to(base_res) or not p.is_file()
            or not re.fullmatch(r"[0-9a-f]{64}", expected_sha) or _digest(p, lf=lf) != expected_sha):
        raise ValueError("L1_SOURCE_FINGERPRINT_MISMATCH")
    return p


def load_l1_proposal(root: Path) -> dict[str, Any]:
    """Read-only preflight view of the registered L1 first-batch contract."""
    path = root / PROPOSAL_RELPATH
    if not path.is_file():
        raise FileNotFoundError(str(path))
    raw = json.loads(path.read_bytes())
    canonical = dict(raw["canonical_spec"])
    computed_sha = spec_sha256(canonical)
    if raw.get("canonical_spec_sha256") != computed_sha:
        raise ValueError("L1_PROPOSAL_SHA_MISMATCH")
    grant_present = (root / GRANT_RELPATH).is_file()
    return {
        "experiment_id": raw["experiment_id"],
        "mode": "L1",
        "result_label": raw["result_label"],
        "stage": raw["stage"],
        "approval": raw["approval"],
        "effective": bool(raw.get("effective", False)),
        "canonical_spec_sha256": computed_sha,
        "proposal_lf_sha256": _digest(path, lf=True),
        "factors": list(canonical["factors"]),
        "blocked_factors": list(raw.get("blocked_factors", [])),
        "horizons_h": list(canonical["horizons_h"]),
        "sample_window_utc": list(canonical["window_utc"]),
        "universe_disclosure": canonical["universe_disclosure"],
        "clock_disclosure": canonical["clock_disclosure"],
        "trial_budget": dict(raw["budget"]),
        "data_fingerprints": dict(canonical["data_fingerprints"]),
        "owner_grant_present": grant_present,
        "owner_grant_path": GRANT_RELPATH.as_posix(),
        "authorizes_orders": False,
        "holdout": False,
    }


def _contract(data_dir: Path, root: Path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    root = root.resolve()
    data = data_dir.resolve()
    grant_path = root / GRANT_RELPATH
    if not grant_path.is_file():
        raise RecordError(409, "L1_OWNER_MANIFEST_REQUIRED", "L1 research requires an owner-signed governance manifest")
    try:
        grant = json.loads(grant_path.read_bytes())
        proposal = json.loads((root / PROPOSAL_RELPATH).read_bytes())
        canonical = dict(proposal["canonical_spec"])
        computed_proposal_sha = spec_sha256(canonical)
        if proposal.get("canonical_spec_sha256") != computed_proposal_sha:
            raise ValueError("L1_PROPOSAL_DRIFT")
        now = datetime.now(timezone.utc)
        if (grant["schema"] != "cs_mapt_l1_owner/1"
                or grant["mode"] != "L1"
                or grant["scope"] != "L1_FACTOR_STATISTICS_ONLY"
                or grant["holdout"] is not False
                or grant["authorizes_orders"] is not False
                or grant["economic_claims_permitted"] is not False
                or not Path(grant["workspace"]).is_absolute()
                or Path(grant["workspace"]).resolve() != data
                or grant["proposal_spec_sha256"] != computed_proposal_sha
                or not str(grant["owner"]).strip()
                or not datetime.fromisoformat(grant["not_before"]) <= now < datetime.fromisoformat(grant["expires"])
                or (data / "research/cs_mapt_l1/REVOKED").exists()):
            raise ValueError("L1_AUTHORITY_SCOPE")
        budget = grant["budget"]
        if (budget != proposal["budget"]
                or budget.get("attempts") != 1
                or budget.get("retries") != 0
                or int(budget.get("trial_units", 0)) < 1):
            raise ValueError("L1_BUDGET_MISMATCH")
        if set(grant["code_sha256"]) != set(CODE_FILES):
            raise ValueError("L1_CODE_BINDINGS")
        for rel, sha in grant["code_sha256"].items():
            _check_file_hash(root, rel, sha, lf=True)
        # Validate window never touches holdout
        start_iso, end_iso = canonical["window_utc"]
        if _ms(end_iso) > _ms(HOLDOUT_CUTOFF_UTC) or _ms(start_iso) >= _ms(end_iso):
            raise ValueError("L1_WINDOW_HOLDOUT_VIOLATION")
        if any(f not in ALL_SUPPORTED_FACTORS for f in canonical["factors"]):
            raise ValueError("L1_UNSUPPORTED_FACTOR")
        # Verify data root and manifest sha256 WITHOUT reading returns
        data_root = Path(grant["data_root"]).resolve(strict=True)
        manifest_rel = canonical["data_manifest_relpath"]
        manifest_sha = canonical["data_fingerprints"]["minutes_manifest_sha256"]
        manifest_path = _check_file_hash(data_root, manifest_rel, manifest_sha, lf=False)
        return grant, canonical, manifest_path
    except RecordError:
        raise
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        reason = str(exc) if re.fullmatch(r"L1_[A-Z0-9_]+", str(exc)) else type(exc).__name__
        raise RecordError(409, "L1_BINDINGS_INVALID", "L1 input or authority preflight failed",
                          report={"reason": reason}) from exc


def check(data_dir: Path, payload: dict[str, Any], root: Path, _today: date) -> tuple[dict[str, Any], dict[str, Any]]:
    if payload.get("mode", "L1") != "L1":
        raise RecordError(409, "L1_MODE_MISMATCH", "cs_mapt_l1 only admits mode L1")
    grant, canonical, _ = _contract(data_dir, root)
    spec = {
        "mode": "L1",
        "result_label": "FACTOR_STATISTICS_ONLY",
        "grant_sha256": spec_sha256(grant),
        "proposal_spec_sha256": spec_sha256(canonical),
        "factors": list(canonical["factors"]),
        "horizons_h": list(canonical["horizons_h"]),
        "window_utc": list(canonical["window_utc"]),
        "budget": dict(grant["budget"]),
    }
    claim_dir = data_dir / CLAIM_RELPATH / spec_sha256(spec)[:16]
    if claim_dir.exists():
        raise RecordError(409, "L1_ATTEMPT_CONSUMED", "this L1 fixed specification has already been claimed")
    return spec, {
        "status": "OWNER_CONFIRMATION_REQUIRED",
        "mode": "L1",
        "result_label": "FACTOR_STATISTICS_ONLY",
        "research_only": True,
        "authorizes_orders": False,
        "economic_claims_permitted": False,
    }


def form(data_dir: Path, root: Path, _today: date) -> dict[str, Any]:
    reason = None
    proposal_view = None
    try:
        proposal_view = load_l1_proposal(root)
    except (OSError, ValueError):
        reason = "L1_PROPOSAL_UNAVAILABLE"
    if reason is None and not (root / GRANT_RELPATH).is_file():
        reason = "L1_OWNER_MANIFEST_REQUIRED"
    return {
        "status": "BLOCKED" if reason else "PREFLIGHT_REQUIRED",
        "reason": reason,
        "mode": "L1",
        "result_label": "FACTOR_STATISTICS_ONLY",
        "proposal": proposal_view,
        "research_only": True,
        "authorizes_orders": False,
    }


def confirm_spec(data_dir: Path, root: Path, record: dict[str, Any], owner: str, confirmation: str | None) -> None:
    spec, _ = check(data_dir, record["spec"], root, datetime.now(timezone.utc).date())
    grant = json.loads((root / GRANT_RELPATH).read_bytes())
    if (spec != record["spec"]
            or confirmation != spec_sha256(spec)
            or spec["grant_sha256"] != spec_sha256(grant)
            or owner != grant["owner"]):
        raise RecordError(409, "L1_APPROVAL_SCOPE", "record, owner, and spec digest must match the active L1 grant")


def reserve(data_dir: Path, record: dict[str, Any], now: datetime) -> None:
    from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
    from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

    ledger = data_dir / DEFAULT_LEDGER_RELPATH
    if ledger.with_name("lock.json").exists():
        raise RecordError(409, "L1_EXPLORATION_LOCKED", "the exploration ledger is locked")
    digest = record["spec_sha256"]
    budget = record["spec"]["budget"]
    trials = int(budget["trial_units"])
    payload = {
        "record_id": record["record_id"],
        "l1_spec_sha256": digest,
        "budget": budget,
        "at_utc": now.isoformat(),
    }
    target = data_dir / CLAIM_RELPATH / digest[:16]
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        claim(target, payload)
    except FileExistsError as exc:
        raise RecordError(409, "L1_ATTEMPT_CONSUMED", "the L1 attempt has already been claimed") from exc
    append_exploration(
        ExplorationRecord(
            record["record_id"] + "-L1-BATCH",
            record["record_id"],
            now.date().isoformat(),
            "CS-MAPT L1 factor statistics batch reservation",
            "RECORDED",
            trials,
            {**payload, "kind": KIND, "mode": "L1", "reservation": "ONE_SHOT_BOUND_BEFORE_EVALUATION"},
        ),
        ledger,
    )


def _load_real_minute_panels(
    manifest_path: Path,
    symbols: Sequence[str],
    start_ms: int,
    end_ms: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    manifest = json.loads(manifest_path.read_bytes())
    base = manifest_path.parent
    by_sym: dict[str, list[tuple[Path, str]]] = {}
    for part in manifest["parts"]:
        sym = part["symbol"]
        if sym in symbols:
            by_sym.setdefault(sym, []).append((base / part["file"], part["sha256"]))
    if set(by_sym) != set(symbols):
        raise ValueError("L1_MISSING_SYMBOL_PARTITIONS")

    hourly_by_symbol = {}
    min_ts_by_symbol = {}
    min_open_by_symbol = {}
    cols = ["ts", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume"]
    for sym in sorted(symbols):
        tables = []
        for fpath, expected_sha in sorted(by_sym[sym]):
            if _digest(fpath, lf=False) != expected_sha:
                raise ValueError(f"L1_PARTITION_SHA_MISMATCH:{sym}")
            tables.append(pq.read_table(fpath, columns=cols))
        tbl = pa.concat_tables(tables)
        ts = tbl["ts"].to_numpy()
        order = np.argsort(ts)
        ts = ts[order]
        mask = (ts >= start_ms) & (ts < end_ms)
        ts = ts[mask]
        _, uniq = np.unique(ts, return_index=True)
        ts = ts[uniq]
        o = tbl["open"].to_numpy()[order][mask][uniq]
        h = tbl["high"].to_numpy()[order][mask][uniq]
        l = tbl["low"].to_numpy()[order][mask][uniq]
        c = tbl["close"].to_numpy()[order][mask][uniq]
        v = tbl["volume"].to_numpy()[order][mask][uniq]
        qv = tbl["quote_volume"].to_numpy()[order][mask][uniq]
        tbv = tbl["taker_buy_volume"].to_numpy()[order][mask][uniq]
        hourly_by_symbol[sym] = resample_minutes_to_hourly(ts, o, h, l, c, v, qv, tbv)
        min_ts_by_symbol[sym] = ts
        min_open_by_symbol[sym] = o
    return hourly_by_symbol, min_ts_by_symbol, min_open_by_symbol


def run(data_dir: Path, record: dict[str, Any], directory: Path, root: Path) -> tuple[dict[str, Any], list]:
    from sigforge.layer7_evolution.research.exploration_accounting import _read_all
    from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

    data = data_dir.resolve()
    grant, canonical, manifest_path = _contract(data, root)
    digest = spec_sha256(record["spec"])
    claim_dir = data / CLAIM_RELPATH / digest[:16]
    payload = json.loads((claim_dir / "claim.json").read_bytes())
    if (record["status"] != "APPROVED"
            or record["decided_by"] != grant["owner"]
            or digest != record["spec_sha256"]
            or digest != record.get("confirmed_l1_sha256")
            or spec_sha256(grant) != record["spec"]["grant_sha256"]
            or payload["record_id"] != record["record_id"]
            or payload["l1_spec_sha256"] != digest
            or (directory / "result.json").exists()):
        raise ValueError("L1_GRANT_OR_RESERVATION_CHANGED")
    ledger = data / DEFAULT_LEDGER_RELPATH
    reserved = [r for r in _read_all(ledger) if r["exploration_id"] == record["record_id"] + "-L1-BATCH"]
    if (ledger.with_name("lock.json").exists()
            or len(reserved) != 1
            or reserved[0]["tests_conducted"] != int(grant["budget"]["trial_units"])
            or reserved[0]["parameters"].get("l1_spec_sha256") != digest):
        raise ValueError("L1_RESERVATION_NOT_RECONCILED")
    (claim_dir / "started").mkdir(exist_ok=False)

    start_ms = _ms(canonical["window_utc"][0])
    end_ms = _ms(canonical["window_utc"][1])
    first_decision_ms = _ms(canonical["first_decision_utc"])
    hourly, min_ts, min_open = _load_real_minute_panels(manifest_path, canonical["symbols"], start_ms, end_ms)
    decision_days = list(range(first_decision_ms, end_ms, DAY_MS))
    sectors: list[SectorMembership] = []
    if canonical.get("sector_file"):
        sec_path = _check_file_hash(
            Path(grant["data_root"]),
            canonical["sector_file"],
            canonical["data_fingerprints"]["sector_sha256"],
            lf=False,
        )
        sectors = [SectorMembership(**row) for row in json.loads(sec_path.read_bytes())]
    frames = build_causal_frames(
        hourly,
        decision_days,
        benchmark=canonical.get("benchmark", "BTCUSDT"),
        sectors=sectors,
        standardization=canonical.get("standardization", "rank"),
    )
    labels = build_forward_labels(
        frames,
        min_ts,
        min_open,
        horizons_h=canonical["horizons_h"],
        entry_delay_minutes=int(canonical.get("entry_delay_minutes", 1)),
        evaluated_at_ms=end_ms,
    )
    folds = [
        FoldSpec(name=f["name"], start_ms=_ms(f["start_utc"]), end_ms=_ms(f["end_utc"]))
        for f in canonical.get("folds", [])
    ]
    report = evaluate_l1_study(
        frames,
        labels,
        factors=canonical["factors"],
        horizons_h=canonical["horizons_h"],
        folds=folds,
        evaluated_at_ms=end_ms,
        entry_delay_minutes=int(canonical.get("entry_delay_minutes", 1)),
        primary_horizon_h=int(canonical.get("primary_horizon_h", 168)),
        block_days=int(canonical["bootstrap"]["block_days"]),
        draws=int(canonical["bootstrap"]["draws"]),
        seed=int(canonical["bootstrap"]["seed"]),
        fdr_alpha=float(canonical.get("fdr_alpha", 0.10)),
        universe_disclosure=canonical["universe_disclosure"],
        clock_disclosure=canonical["clock_disclosure"],
    )
    stats_tmp = directory / "factor_stats.json.tmp"
    stats_tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    stats_tmp.replace(directory / "factor_stats.json")
    return {
        **report,
        **payload,
        "proposal_spec_sha256": spec_sha256(canonical),
        "data_fingerprints": dict(canonical["data_fingerprints"]),
        "authorizes_orders": False,
    }, []
