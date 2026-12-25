"""Canonical application orchestration service for the CS-MAPT three-strategy research workbenches.

Manages:
  - Strategy Hub catalog (divergence_reversal + CS-MAPT-CS / CS-MAPT-INTRA / CS-MAPT-EVT),
  - Schema delivery & live data qualification overlay,
  - Zero-trial draft & parameter version persistence + diffing,
  - Proposal, full-SHA256 owner double-confirmation approval, atomic trial reservation,
    and child-process execution via canonical ``research_authoring`` & ``research_runs``,
  - Multi-run comparison & dual-alpha fusion attribution readout.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.application import cs_mapt_preflight as preflight
from sigforge.application import cs_mapt_workbench_auth as wb_auth
from sigforge.application import research_runs as runs
from sigforge.application.factor_catalog import exploration_ledger_view, noise_benchmark_sharpe
from sigforge.application.research_records import (
    CS_MAPT_CS,
    CS_MAPT_EVT,
    CS_MAPT_INTRA,
    INTRADAY_SPECS,
    RecordError,
    spec_sha256,
)
from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_spec
from sigforge.layer7_evolution.research.cs_mapt_evt_runner import run_evt_spec
from sigforge.layer7_evolution.research.cs_mapt_intra_runner import run_intra_spec
from sigforge.layer7_evolution.research.cs_mapt_metrics import recompute_persisted_run_metrics
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    FIXED_20_UNIVERSE,
    HOLDOUT_CUTOFF_UTC,
    KIND_STRATEGY_MAP,
    STRATEGY_IDS,
    STRATEGY_KIND_MAP,
    default_params_for,
    diff_param_maps,
    get_strategy_schema,
    validate_strategy_params,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DRAFTS_RELPATH = Path("research") / "cs_mapt_workbench" / "drafts"

STORE_BY_KIND = {
    "cs_mapt_cs": CS_MAPT_CS,
    "cs_mapt_intra": CS_MAPT_INTRA,
    "cs_mapt_evt": CS_MAPT_EVT,
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _draft_dir(data_dir: Path, strategy_id: str) -> Path:
    if strategy_id not in STRATEGY_IDS:
        raise RecordError(404, "UNKNOWN_STRATEGY_ID", f"unknown strategy {strategy_id!r}")
    return data_dir / DRAFTS_RELPATH / strategy_id


def _safe_draft_id(draft_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,80}", draft_id):
        raise RecordError(422, "INVALID_DRAFT_ID", "draft_id must be 3..80 alphanumeric/hyphen/underscore chars")
    return draft_id


def _trial_preview(data_dir: Path, estimated_trials: int) -> dict[str, Any]:
    ledger = exploration_ledger_view(data_dir)
    total = int(ledger["total"])
    sample = ledger["noise_benchmark"].get("sample_periods")
    return {
        "trials_now": total,
        "trials_after": total + estimated_trials,
        "estimated_trials": estimated_trials,
        "sample_periods": sample,
        "noise_benchmark_now": noise_benchmark_sharpe(total, sample),
        "noise_benchmark_after": noise_benchmark_sharpe(total + estimated_trials, sample),
    }


def _count_runs_for_strategy(data_dir: Path, strategy_id: str) -> dict[str, int]:
    store = STORE_BY_KIND[STRATEGY_KIND_MAP[strategy_id]]
    recs = store.records(data_dir) or []
    drafts_path = _draft_dir(data_dir, strategy_id)
    draft_count = len(list(drafts_path.glob("*.json"))) if drafts_path.is_dir() else 0
    done_count = 0
    for r in recs:
        st = runs.status(data_dir, str(r.get("record_id") or ""))
        if st and st.get("state") == runs.DONE:
            done_count += 1
    return {"drafts": draft_count, "records": len(recs), "done": done_count}


# ---------------------------------------------------------------------------
# Catalog & Schema
# ---------------------------------------------------------------------------


def workbench_catalog(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    readiness = preflight.inspect_cs_mapt_readiness(root)
    grant = wb_auth.inspect_workbench_grant(data_dir, root)
    div_records = INTRADAY_SPECS.records(data_dir) or []
    div_count = sum(1 for r in div_records if (r.get("spec") or {}).get("strategy_id") == "divergence_reversal")

    cards: list[dict[str, Any]] = [
        {
            "strategy_id": "divergence_reversal",
            "kind": "intraday_spec",
            "category": "RETAINED_INTRADAY",
            "name_zh": "大背离反转策略 (divergence_reversal v2.0)",
            "name_en": "Divergence Reversal Strategy v2.0",
            "subtitle_zh": "既有保留日内实证基线（Phase 2–3 合同保护），独立路由直达参数配置与回测面板",
            "subtitle_en": "Retained intraday baseline with Phase 2–3 contract protection",
            "route": "#/models/backtests/divergence_reversal",
            "supported_modes": ["INTRADAY_EXPLORATORY"],
            "default_mode": "INTRADAY_EXPLORATORY",
            "data_status": "READY",
            "counts": {"drafts": 0, "records": div_count, "done": div_count},
            "authorizes_orders": False,
            "live_eligible": False,
        }
    ]
    for sid in STRATEGY_IDS:
        sc = get_strategy_schema(sid)
        counts = _count_runs_for_strategy(data_dir, sid)
        cards.append({
            "strategy_id": sid,
            "kind": sc["kind"],
            "category": "CS_MAPT_WORKBENCH",
            "name_zh": sc["name_zh"],
            "name_en": sc["name_en"],
            "subtitle_zh": sc["subtitle_zh"],
            "subtitle_en": sc["subtitle_en"],
            "route": f"#/models/backtests/{sid}",
            "supported_modes": sc["supported_modes"],
            "default_mode": sc["default_mode"],
            "parameter_stats": sc["parameter_stats"],
            "empirical_verdict": sc["empirical_verdict"],
            "data_status": "L2_READY_L3_BLOCKED" if sid != "CS-MAPT-EVT" else "L1_CALIB_READY_L2_READY_L3_BLOCKED",
            "counts": counts,
            "authorizes_orders": False,
            "live_eligible": False,
        })

    return {
        "schema_version": "cs_mapt_workbench_catalog/1",
        "strategies": cards,
        "global_readiness": readiness,
        "authorization": grant,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "active_run": runs.active(data_dir),
        "authorizes_orders": False,
        "live_eligible": False,
    }


def strategy_schema_view(data_dir: Path, strategy_id: str, root: Path = REPO_ROOT) -> dict[str, Any]:
    if strategy_id not in STRATEGY_IDS:
        raise RecordError(404, "UNKNOWN_STRATEGY_ID", f"unknown strategy {strategy_id!r}")
    schema = get_strategy_schema(strategy_id)
    readiness = preflight.inspect_cs_mapt_readiness(root)
    grant = wb_auth.inspect_workbench_grant(data_dir, root)
    schema["authorization"] = grant
    schema["readiness_summary"] = {
        "formal_bindings_signed": readiness["formal_bindings_signed"],
        "formal_bindings_total": readiness["formal_bindings_total"],
        "engineering_ready_count": len(readiness["engineering_ready_bindings"]),
        "external_blocked_count": len(readiness["external_evidence_blocked_bindings"]),
        "external_evidence_blocked_bindings": readiness["external_evidence_blocked_bindings"],
        "pair_repo_files_all_match": all(v == "MATCH" for v in (readiness["pair_proposal"]["repo_files"] or {}).values()),
    }
    return schema


def validate_workbench_payload(
    data_dir: Path,
    *,
    strategy_id: str,
    mode: str,
    params: Mapping[str, Any] | None = None,
    sensitivity_grid: Mapping[str, Any] | None = None,
    root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if strategy_id not in STRATEGY_IDS:
        raise RecordError(404, "UNKNOWN_STRATEGY_ID", f"unknown strategy {strategy_id!r}")
    res = validate_strategy_params(
        strategy_id,
        mode,
        params,
        sensitivity_grid=sensitivity_grid,
        l3_bindings_complete=False,
    )
    res["trial_preview"] = _trial_preview(data_dir, int(res["estimated_trials"]))
    res["authorization"] = wb_auth.inspect_workbench_grant(data_dir, root)
    return res


# ---------------------------------------------------------------------------
# Drafts & Parameter Versioning (0 trials consumed)
# ---------------------------------------------------------------------------


def list_drafts(data_dir: Path, strategy_id: str) -> list[dict[str, Any]]:
    base = _draft_dir(data_dir, strategy_id)
    if not base.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(base.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        versions = body.get("versions") or []
        latest = versions[-1] if versions else {}
        out.append({
            "draft_id": body.get("draft_id"),
            "strategy_id": body.get("strategy_id"),
            "name": body.get("name"),
            "mode": latest.get("mode") or body.get("mode"),
            "latest_version": len(versions),
            "spec_sha256": latest.get("spec_sha256"),
            "spec_sha256_short": str(latest.get("spec_sha256") or "")[:8],
            "updated_at": body.get("updated_at"),
            "versions": versions,
        })
    return out


def save_draft(
    data_dir: Path,
    *,
    strategy_id: str,
    name: str,
    mode: str,
    params: Mapping[str, Any],
    note: str = "",
    draft_id: str | None = None,
    sensitivity_grid: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if strategy_id not in STRATEGY_IDS:
        raise RecordError(404, "UNKNOWN_STRATEGY_ID", f"unknown strategy {strategy_id!r}")
    clean_name = name.strip()[:100]
    if not clean_name:
        raise RecordError(422, "DRAFT_NAME_REQUIRED", "draft name is required")
    val = validate_strategy_params(strategy_id, mode, params, sensitivity_grid=sensitivity_grid)
    if not val["valid"]:
        raise RecordError(422, "DRAFT_VALIDATION_FAILED", "parameter validation failed", report=val)

    base = _draft_dir(data_dir, strategy_id)
    base.mkdir(parents=True, exist_ok=True)
    now = _now()
    if draft_id:
        did = _safe_draft_id(draft_id)
        path = base / f"{did}.json"
        if path.is_file():
            doc = json.loads(path.read_text(encoding="utf-8"))
        else:
            doc = {"draft_id": did, "strategy_id": strategy_id, "name": clean_name, "created_at": now.isoformat(), "versions": []}
    else:
        prefix = f"dr-{strategy_id.lower()}-{now:%Y%m%d%H%M%S}"
        did = prefix
        suffix = 1
        while (base / f"{did}.json").exists():
            suffix += 1
            did = f"{prefix}-{suffix}"
        path = base / f"{did}.json"
        doc = {"draft_id": did, "strategy_id": strategy_id, "name": clean_name, "created_at": now.isoformat(), "versions": []}

    ver_no = len(doc["versions"]) + 1
    version_entry = {
        "version_no": ver_no,
        "mode": mode,
        "params": val["canonical_params"],
        "sensitivity_grid": val["sensitivity_points"],
        "spec_sha256": val["spec_sha256"],
        "estimated_trials": val["estimated_trials"],
        "note": note.strip()[:300],
        "saved_at": now.isoformat(),
    }
    doc["name"] = clean_name
    doc["mode"] = mode
    doc["updated_at"] = now.isoformat()
    doc["versions"].append(version_entry)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return {
        "draft_id": did,
        "strategy_id": strategy_id,
        "name": clean_name,
        "version_no": ver_no,
        "spec_sha256": val["spec_sha256"],
        "trials_consumed": 0,
        "draft": doc,
    }


def diff_drafts(
    data_dir: Path,
    *,
    strategy_id: str,
    draft_id: str,
    base_ref: str,
    target_ref: str,
) -> dict[str, Any]:
    base = _draft_dir(data_dir, strategy_id)
    did = _safe_draft_id(draft_id)
    path = base / f"{did}.json"
    if not path.is_file():
        raise RecordError(404, "DRAFT_NOT_FOUND", f"draft {did!r} not found")
    doc = json.loads(path.read_text(encoding="utf-8"))
    versions = {f"v{v['version_no']}": v["params"] for v in (doc.get("versions") or [])}

    def _resolve(ref: str) -> dict[str, Any]:
        if ref == "default":
            return default_params_for(strategy_id)
        if ref.startswith("preset:"):
            return default_params_for(strategy_id, ref.split(":", 1)[1])
        if ref in versions:
            return dict(versions[ref])
        raise RecordError(404, "DIFF_REF_NOT_FOUND", f"unknown diff reference {ref!r}")

    p_base = _resolve(base_ref)
    p_target = _resolve(target_ref)
    return {
        "strategy_id": strategy_id,
        "draft_id": did,
        "base_ref": base_ref,
        "target_ref": target_ref,
        "diffs": diff_param_maps(strategy_id, p_base, p_target),
    }


# ---------------------------------------------------------------------------
# Canonical research_authoring hooks (check / form / confirm / reserve / run)
# ---------------------------------------------------------------------------


def make_kind_check(strategy_id: str):
    def _check(data_dir: Path, payload: Mapping[str, Any], root: Path, _today: date) -> tuple[dict[str, Any], dict[str, Any]]:
        mode = str(payload.get("mode") or get_strategy_schema(strategy_id)["default_mode"])
        params = payload.get("params") if isinstance(payload.get("params"), Mapping) else {}
        grid = payload.get("sensitivity_grid") if isinstance(payload.get("sensitivity_grid"), Mapping) else None
        val = validate_strategy_params(strategy_id, mode, params, sensitivity_grid=grid, l3_bindings_complete=False)
        if not val["valid"]:
            raise RecordError(422, "PARAM_VALIDATION_FAILED", "parameter validation failed", report=val)
        if not val["executable"]:
            first_code = val["blockers"][0]["code"] if val["blockers"] else "DATA_BLOCKED"
            first_msg = val["blockers"][0]["message_zh"] if val["blockers"] else "blocked by data or governance gate"
            raise RecordError(409, first_code, first_msg, report=val)

        spec = val["canonical_spec"]
        trials = int(val["estimated_trials"])
        # Verify unified owner-signed grant at propose time (fail-closed if unsigned/expired/exhausted)
        grant, grant_sha, remaining = wb_auth.verify_workbench_grant(
            data_dir, root, strategy_id=strategy_id, mode=mode, spec=spec, required_trials=trials,
        )
        code_bundle_sha = wb_auth.compute_code_bundle_sha256(grant, grant_sha)
        # Anti-replay preflight check (code-bundle scoped: re-signing identical code cannot bypass)
        digest = spec_sha256(spec)
        if wb_auth.is_spec_claimed_for_grant(data_dir, digest, grant_sha, code_bundle_sha=code_bundle_sha):
            raise RecordError(409, "WORKBENCH_ATTEMPT_CONSUMED", f"spec {digest[:16]} was already claimed")
        return spec, {
            "status": "OWNER_CONFIRMATION_REQUIRED",
            "strategy_id": strategy_id,
            "mode": mode,
            "grant_sha256": grant_sha,
            "code_bundle_sha256": code_bundle_sha,
            "grant_owner": grant["owner"],
            "remaining_trials_before": remaining,
            "estimated_trials": trials,
            "disclosures": val["disclosures"],
            "derived_values": val["derived_values"],
            "warnings": val["warnings"],
            "research_only": True,
            "authorizes_orders": False,
            "live_eligible": False,
        }

    return _check


def make_kind_form(strategy_id: str):
    def _form(data_dir: Path, root: Path, _today: date) -> dict[str, Any]:
        return strategy_schema_view(data_dir, strategy_id, root)

    return _form


def confirm_and_reserve_workbench(
    kind_name: str,
    data_dir: Path,
    root: Path,
    record: Mapping[str, Any],
    owner: str,
    spec_confirmation: str | None,
    now: datetime,
) -> dict[str, Any]:
    """Verify full 64-char spec_sha256 + owner identity + grant, then atomically claim & reserve."""
    strategy_id = KIND_STRATEGY_MAP[kind_name]
    spec = record["spec"]
    actual_sha = spec_sha256(spec)
    if actual_sha != record["spec_sha256"]:
        raise RecordError(409, "WORKBENCH_SPEC_TAMPERED", "stored spec no longer matches its recorded hash")
    if not spec_confirmation or spec_confirmation.strip().lower() != actual_sha:
        raise RecordError(
            409,
            "WORKBENCH_SPEC_SHA_MISMATCH",
            "full 64-character canonical spec_sha256 confirmation is required",
        )
    mode = str(spec.get("mode") or "")
    val = validate_strategy_params(strategy_id, mode, spec.get("params") or {}, sensitivity_grid=None)
    grid_pts = list(spec.get("sensitivity_grid") or [])
    trials = len(grid_pts) if grid_pts else int(val["estimated_trials"])
    grant, grant_sha, _ = wb_auth.verify_workbench_grant(
        data_dir,
        root,
        strategy_id=strategy_id,
        mode=mode,
        spec=spec,
        required_trials=trials,
        owner=owner,
        now=now,
    )
    code_bundle_sha = wb_auth.compute_code_bundle_sha256(grant, grant_sha)
    return wb_auth.reserve_workbench_attempt(
        data_dir,
        kind=kind_name,
        record=record,
        grant_sha=grant_sha,
        code_bundle_sha=code_bundle_sha,
        required_trials=trials,
        approved_by=owner,
        now=now,
    )


def trials_for_spec(spec: Mapping[str, Any]) -> int:
    grid = spec.get("sensitivity_grid")
    if isinstance(grid, list) and len(grid) > 0:
        return len(grid)
    sid = str(spec.get("strategy_id") or "")
    mode = str(spec.get("mode") or "")
    params = spec.get("params") or {}
    if sid == "CS-MAPT-CS" and mode == "L1":
        return max(1, len([f for f in (params.get("cs.factors.enabled") or []) if f != "F4"]))
    if sid == "CS-MAPT-EVT" and mode == "L1_RISK_CALIBRATION":
        return max(1, len(params.get("evt.scenarios.horizons_h") or [4, 12]))
    return 1


# ---------------------------------------------------------------------------
# Read-only market dataset loader for child-process execution
# ---------------------------------------------------------------------------


def _load_json_fixture_dataset(path: Path) -> tuple[dict[str, OHLCVSeries], dict[str, OHLCVSeries], dict[str, dict[int, float]] | None]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    cutoff_ms = _iso_day_to_ms(HOLDOUT_CUTOFF_UTC)
    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    for sym, row in (raw.get("hourly") or {}).items():
        ts_arr = np.asarray(row["ts"], dtype=np.int64)
        keep = ts_arr < cutoff_ms
        if not np.any(keep):
            continue
        hourly[sym] = OHLCVSeries(
            ts=ts_arr[keep],
            open=np.asarray(row["open"], dtype=np.float64)[keep],
            high=np.asarray(row["high"], dtype=np.float64)[keep],
            low=np.asarray(row["low"], dtype=np.float64)[keep],
            close=np.asarray(row["close"], dtype=np.float64)[keep],
            volume=np.asarray(row["volume"], dtype=np.float64)[keep],
            timeframe_minutes=60,
            quote_volume=np.asarray(row["quote_volume"], dtype=np.float64)[keep] if "quote_volume" in row else None,
            taker_buy_volume=np.asarray(row["taker_buy_volume"], dtype=np.float64)[keep] if "taker_buy_volume" in row else None,
        )
    for sym, row in (raw.get("bars_15m") or {}).items():
        ts_arr = np.asarray(row["ts"], dtype=np.int64)
        keep = ts_arr < cutoff_ms
        if not np.any(keep):
            continue
        bars_15m[sym] = OHLCVSeries(
            ts=ts_arr[keep],
            open=np.asarray(row["open"], dtype=np.float64)[keep],
            high=np.asarray(row["high"], dtype=np.float64)[keep],
            low=np.asarray(row["low"], dtype=np.float64)[keep],
            close=np.asarray(row["close"], dtype=np.float64)[keep],
            volume=np.asarray(row["volume"], dtype=np.float64)[keep],
            timeframe_minutes=15,
            quote_volume=np.asarray(row["quote_volume"], dtype=np.float64)[keep] if "quote_volume" in row else None,
        )
    funding: dict[str, dict[int, float]] | None = None
    if isinstance(raw.get("funding"), Mapping):
        funding = {
            sym: {int(k): float(v) for k, v in fdict.items() if int(k) < cutoff_ms}
            for sym, fdict in raw["funding"].items()
        }
    return hourly, bars_15m, funding


def _load_sqlite_hourly_ro(db_path: Path, symbols: Sequence[str], *, end_ms: int | None = None) -> dict[str, OHLCVSeries]:
    if not db_path.is_file():
        return {}
    cutoff_ms = min(int(end_ms), _iso_day_to_ms(HOLDOUT_CUTOFF_UTC)) if end_ms is not None else _iso_day_to_ms(HOLDOUT_CUTOFF_UTC)
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    out: dict[str, OHLCVSeries] = {}
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "ohlcv" not in tables:
            return {}
        for sym in symbols:
            rows = cur.execute(
                "SELECT ts_ms, open, high, low, close, volume FROM ohlcv "
                "WHERE symbol=? AND timeframe='1h' AND ts_ms < ? ORDER BY ts_ms ASC",
                (sym, cutoff_ms),
            ).fetchall()
            if len(rows) >= 48:
                arr = np.asarray(rows, dtype=np.float64)
                out[sym] = OHLCVSeries(
                    ts=arr[:, 0].astype(np.int64),
                    open=arr[:, 1], high=arr[:, 2], low=arr[:, 3], close=arr[:, 4],
                    volume=arr[:, 5], timeframe_minutes=60, quote_volume=arr[:, 5] * arr[:, 4],
                )
    finally:
        conn.close()
    return out


def _file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _iso_day_to_ms(day_iso: str) -> int:
    return int(datetime.fromisoformat(day_iso[:10]).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _period_bounds_ms(period: str) -> tuple[int, int]:
    day = date.fromisoformat(period + "-01" if len(period) == 7 else period)
    length = calendar.monthrange(day.year, day.month)[1] if len(period) == 7 else 1
    lo = (day - date(1970, 1, 1)).days * DAY_MS
    return lo, lo + length * DAY_MS


def _load_recovered_mapt_dataset(
    data_root: Path,
    symbols: Sequence[str],
    start_ms: int,
    end_ms: int,
    *,
    need_hourly: bool,
    need_15m: bool,
    out_funding_marks: dict[str, dict[int, float]] | None = None,
) -> tuple[
    dict[str, OHLCVSeries],
    dict[str, OHLCVSeries],
    dict[str, dict[int, float]] | None,
    dict[str, list[dict[str, Any]]],
    dict[str, Any],
]:
    """Load verified recovered 1m klines + observed funding from ``data_root`` (read-only).

    - Verifies every loaded parquet partition SHA256 against ``minutes_v1/minutes.json``
      and ``funding_v1/funding.json`` before reading.
    - Excludes zero-trade minutes before strictly causal UTC bucketing (``strict_resample_ohlcv``)
      preserving ``quote_volume`` and ``taker_buy_volume``.
    - Extracts ``unexplained_cadence`` gaps from ``funding_v1/funding.json`` so runners can
      fail-closed under ``OBSERVED_OR_BLOCK`` or apply explicit contract proxy under
      ``L2_CONTRACT_PROXY`` without silent zero-fill.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    minutes_manifest_path = data_root / "minutes_v1" / "minutes.json"
    if not minutes_manifest_path.is_file():
        return {}, {}, None, {}, {}

    # Strict Holdout firewall: exploratory loaders NEVER read timestamps >= HOLDOUT_CUTOFF_UTC.
    end_ms = min(int(end_ms), _iso_day_to_ms(HOLDOUT_CUTOFF_UTC))

    minutes_manifest = json.loads(minutes_manifest_path.read_bytes())
    minutes_base = minutes_manifest_path.parent
    wanted = set(symbols)
    by_sym: dict[str, list[tuple[Path, str]]] = {}
    for part in minutes_manifest.get("parts") or []:
        sym = str(part.get("symbol") or "")
        if sym not in wanted:
            continue
        period = str(part.get("period") or "")
        if period:
            p_lo, p_hi = _period_bounds_ms(period)
            if p_hi <= start_ms or p_lo >= end_ms:
                continue
        by_sym.setdefault(sym, []).append((minutes_base / str(part["file"]), str(part["sha256"])))

    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    cols = ["ts", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume", "trades"]
    for sym in sorted(by_sym):
        tables = []
        for fpath, expected_sha in sorted(by_sym[sym]):
            if not fpath.is_file() or _file_sha256(fpath) != expected_sha:
                raise RecordError(409, "WORKBENCH_DATA_PARTITION_DRIFT", f"minutes partition SHA mismatch: {fpath.name}")
            tables.append(pq.read_table(fpath, columns=cols))
        if not tables:
            continue
        tbl = pa.concat_tables(tables)
        ts = tbl["ts"].to_numpy()
        trades_col = tbl["trades"].to_numpy()
        mask = (ts >= start_ms) & (ts < end_ms) & (trades_col > 0)
        if not np.any(mask):
            continue
        ts_m = ts[mask]
        order = np.argsort(ts_m)
        ts_m = ts_m[order]
        _, uniq = np.unique(ts_m, return_index=True)
        ts_m = ts_m[uniq]

        def _col(name: str, _tbl=tbl, _mask=mask, _order=order, _uniq=uniq) -> np.ndarray:
            return _tbl[name].to_numpy()[_mask][_order][_uniq].astype(np.float64, copy=False)

        s_1m = OHLCVSeries(
            ts=ts_m.astype(np.int64, copy=False),
            open=_col("open"),
            high=_col("high"),
            low=_col("low"),
            close=_col("close"),
            volume=_col("volume"),
            timeframe_minutes=1,
            quote_volume=_col("quote_volume"),
            taker_buy_volume=_col("taker_buy_volume"),
        )
        if need_hourly:
            hourly[sym] = strict_resample_ohlcv(s_1m, 60).series
        if need_15m:
            bars_15m[sym] = strict_resample_ohlcv(s_1m, 15).series
        # Release per-symbol 1m buffers immediately to keep peak RAM low on 2C4G hosts.
        del _col, tables, tbl, ts, trades_col, mask, ts_m, order, uniq, s_1m

    funding_by_symbol: dict[str, dict[int, float]] | None = None
    funding_gap_slots: dict[str, list[dict[str, Any]]] = {}
    funding_manifest_path = data_root / "funding_v1" / "funding.json"
    funding_sha: str | None = None
    if funding_manifest_path.is_file():
        funding_sha = _file_sha256(funding_manifest_path)
        f_manifest = json.loads(funding_manifest_path.read_bytes())
        f_base = funding_manifest_path.parent
        funding_by_symbol = {}
        for part in f_manifest.get("parts") or []:
            sym = str(part.get("symbol") or "")
            if sym not in wanted:
                continue
            fpath = f_base / str(part["file"])
            expected_sha = str(part.get("sha256") or "")
            if not fpath.is_file() or (expected_sha and _file_sha256(fpath) != expected_sha):
                raise RecordError(409, "WORKBENCH_FUNDING_PARTITION_DRIFT", f"funding partition SHA mismatch: {fpath.name}")
            avail_cols = set(pq.read_schema(fpath).names)
            f_cols = [c for c in ("funding_time", "funding_rate", "mark_price") if c in avail_cols]
            ftbl = pq.read_table(fpath, columns=f_cols)
            times = ftbl["funding_time"].to_pylist()
            rates = ftbl["funding_rate"].to_pylist()
            marks = ftbl["mark_price"].to_pylist() if "mark_price" in ftbl.column_names else [None] * len(times)
            sym_map: dict[int, float] = {}
            mark_map: dict[int, float] = {}
            for ft, fr, mp in zip(times, rates, marks, strict=True):
                if ft is None or fr is None or str(fr).strip() == "":
                    continue
                t_i = int(ft)
                if start_ms <= t_i < end_ms:
                    sym_map[t_i] = float(fr)
                    if mp is not None and str(mp).strip() != "":
                        mp_f = float(mp)
                        if mp_f > 0.0:
                            mark_map[t_i] = mp_f
            funding_by_symbol[sym] = sym_map
            if out_funding_marks is not None:
                out_funding_marks[sym] = mark_map
        for gap in f_manifest.get("unexplained_cadence") or []:
            sym = str(gap.get("symbol") or "")
            if sym not in wanted:
                continue
            after_ms = int(gap.get("after_ms", 0))
            arch_h = int(gap.get("archive_hours", 4))
            missing_ts_ms = after_ms + arch_h * 3_600_000
            if start_ms <= missing_ts_ms < end_ms:
                funding_gap_slots.setdefault(sym, []).append({
                    "symbol": sym,
                    "missing_ts_ms": missing_ts_ms,
                    "interval_hours": arch_h,
                    "after_ms": after_ms,
                    "next_ms": int(gap.get("next_ms", 0)),
                })

    provenance = {
        "source": "RECOVERED_PARQUET_ROOT",
        "data_origin": "REAL_HISTORICAL",
        "synthetic": False,
        "data_root": str(data_root),
        "minutes_manifest_sha256": _file_sha256(minutes_manifest_path),
        "funding_manifest_sha256": funding_sha,
        "symbols_loaded": sorted(hourly.keys() or bars_15m.keys()),
        "funding_symbols_loaded": len(funding_by_symbol or {}),
        "unexplained_cadence_gaps_in_window": sum(len(v) for v in funding_gap_slots.values()),
    }
    return hourly, bars_15m, funding_by_symbol, funding_gap_slots, provenance


def _load_multiyear_sqlite_dataset(
    snapshot_dir: Path,
    symbols: Sequence[str],
    start_ms: int,
    end_ms: int,
    *,
    recovery_dir: Path | None = None,
    out_funding_marks: dict[str, dict[int, float]] | None = None,
    out_funding_mark_sources: dict[str, dict[int, str]] | None = None,
) -> tuple[
    dict[str, OHLCVSeries],
    dict[str, dict[int, float]] | None,
    dict[str, list[dict[str, Any]]],
    dict[str, Any],
]:
    """Load frozen pre-Holdout (< 2026-12-01) multi-year 1h OHLCV & funding/mark SQLite snapshot (mode=ro)."""
    manifest_path = snapshot_dir / "snapshot_manifest.json"
    k_db = snapshot_dir / "klines_1h_fixed20_2020_202611.db"
    f_db = snapshot_dir / "funding_mark_fixed20_2021_202611.db"
    if not (manifest_path.is_file() and k_db.is_file() and f_db.is_file()):
        return {}, None, {}, {}

    holdout_ms = _iso_day_to_ms(HOLDOUT_CUTOFF_UTC)
    eff_end = min(int(end_ms), holdout_ms)
    wanted = set(symbols)
    hourly: dict[str, OHLCVSeries] = {}

    kcon = sqlite3.connect(f"file:{k_db}?mode=ro", uri=True)
    try:
        for sym in sorted(wanted):
            rows = kcon.execute(
                "SELECT ts, open, high, low, close, volume, quote_volume FROM klines_1h "
                "WHERE symbol=? AND ts >= ? AND ts < ? ORDER BY ts",
                (sym, int(start_ms), eff_end),
            ).fetchall()
            if len(rows) < 48:
                continue
            arr = np.asarray(rows, dtype=np.float64)
            qv = arr[:, 6] if np.all(np.isfinite(arr[:, 6])) else (arr[:, 5] * arr[:, 4])
            hourly[sym] = OHLCVSeries(
                ts=arr[:, 0].astype(np.int64),
                open=arr[:, 1],
                high=arr[:, 2],
                low=arr[:, 3],
                close=arr[:, 4],
                volume=arr[:, 5],
                timeframe_minutes=60,
                quote_volume=qv,
                taker_buy_volume=None,
            )
    finally:
        kcon.close()

    funding_by_symbol: dict[str, dict[int, float]] = {}
    mark_source_counts = {"OBSERVED_SETTLEMENT_MARK": 0, "MARK_KLINE_1H_CAUSAL_PROXY": 0, "UNRESOLVED": 0}
    fcon = sqlite3.connect(f"file:{f_db}?mode=ro", uri=True)
    try:
        for sym in sorted(wanted):
            sym_rates: dict[int, float] = {}
            sym_marks: dict[int, float] = {}
            sym_msrcs: dict[int, str] = {}
            for ft, rate, mk, msrc in fcon.execute(
                "SELECT funding_time_ms, funding_rate, mark_price, mark_price_source FROM funding_events "
                "WHERE symbol=? AND funding_time_ms >= ? AND funding_time_ms < ? ORDER BY funding_time_ms",
                (sym, int(start_ms), eff_end),
            ).fetchall():
                t_i = int(ft)
                sym_rates[t_i] = float(rate)
                msrc_s = str(msrc or "UNRESOLVED")
                mark_source_counts[msrc_s] = mark_source_counts.get(msrc_s, 0) + 1
                if mk is not None and float(mk) > 0.0:
                    sym_marks[t_i] = float(mk)
                    sym_msrcs[t_i] = msrc_s
            funding_by_symbol[sym] = sym_rates
            if out_funding_marks is not None:
                out_funding_marks[sym] = sym_marks
            if out_funding_mark_sources is not None:
                out_funding_mark_sources[sym] = sym_msrcs
    finally:
        fcon.close()

    # Preserve known unexplained_cadence gap slots from cs_mapt_recovery if overlapping window
    funding_gap_slots: dict[str, list[dict[str, Any]]] = {}
    if recovery_dir and (recovery_dir / "funding_v1" / "funding.json").is_file():
        f_manifest = json.loads((recovery_dir / "funding_v1" / "funding.json").read_bytes())
        for gap in f_manifest.get("unexplained_cadence") or []:
            sym = str(gap.get("symbol") or "")
            if sym not in wanted:
                continue
            after_ms = int(gap.get("after_ms", 0))
            arch_h = int(gap.get("archive_hours", 4))
            missing_ts_ms = after_ms + arch_h * 3_600_000
            if start_ms <= missing_ts_ms < eff_end:
                funding_gap_slots.setdefault(sym, []).append({
                    "symbol": sym,
                    "missing_ts_ms": missing_ts_ms,
                    "interval_hours": arch_h,
                    "after_ms": after_ms,
                    "next_ms": int(gap.get("next_ms", 0)),
                })

    provenance = {
        "source": "MULTIYEAR_SQLITE_SNAPSHOT",
        "data_origin": "REAL_HISTORICAL",
        "synthetic": False,
        "snapshot_root": str(snapshot_dir),
        "multiyear_manifest_sha256": _file_sha256(manifest_path),
        "symbols_loaded": sorted(hourly.keys()),
        "funding_symbols_loaded": len(funding_by_symbol),
        "mark_price_source_counts_in_window": mark_source_counts,
        "unexplained_cadence_gaps_in_window": sum(len(v) for v in funding_gap_slots.values()),
    }
    return hourly, funding_by_symbol, funding_gap_slots, provenance


def classify_data_origin(
    result: Mapping[str, Any] | None,
    record: Mapping[str, Any] | None = None,
) -> str:
    """Classify authoritative data origin strictly from verifiable provenance metadata.

    NEVER infers formal research qualification from string patterns such as 'SYNTH' in record_id.
    Missing provenance fails closed to ``UNVERIFIED_PROVENANCE`` (never defaults to REAL_HISTORICAL).
    """
    prov = (result or {}).get("data_provenance")
    if not isinstance(prov, Mapping):
        prov = (record or {}).get("data_provenance")
    if not isinstance(prov, Mapping) or not prov:
        return "UNVERIFIED_PROVENANCE"

    explicit = str(prov.get("data_origin") or "").upper()
    if explicit in ("REAL_HISTORICAL", "SYNTHETIC_ENGINEERING", "ARCHIVED_EVIDENCE", "UNVERIFIED_PROVENANCE"):
        if explicit == "REAL_HISTORICAL":
            # Require cryptographic manifest proof or verified non-synthetic DB marker
            has_proof = (
                bool(prov.get("minutes_manifest_sha256"))
                or bool(prov.get("multiyear_manifest_sha256"))
                or (prov.get("source") == "SQLITE_RO_FALLBACK" and prov.get("synthetic") is False)
            )
            return "REAL_HISTORICAL" if has_proof else "UNVERIFIED_PROVENANCE"
        return explicit

    if prov.get("synthetic") is True:
        return "SYNTHETIC_ENGINEERING"
    src = str(prov.get("source") or "").upper()
    if src in ("SYNTHETIC_ENGINEERING_PANEL", "GRANT_DATASET_FILE", "SYNTHETIC_FIXTURE"):
        return "SYNTHETIC_ENGINEERING"
    if (src == "RECOVERED_PARQUET_ROOT" and prov.get("minutes_manifest_sha256")) or (
        src == "MULTIYEAR_SQLITE_SNAPSHOT" and prov.get("multiyear_manifest_sha256")
    ):
        return "REAL_HISTORICAL"
    if src == "ARCHIVED_EVIDENCE":
        return "ARCHIVED_EVIDENCE"
    return "UNVERIFIED_PROVENANCE"


def execute_workbench_record(
    kind_name: str,
    data_dir: Path,
    record: Mapping[str, Any],
    _directory: Path,
    root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], list[Any]]:
    """Child-process entry invoked by ``scripts/research/research_run.py``."""
    wb_auth.assert_workbench_not_frozen(data_dir, root, record_id=str(record.get("record_id") or ""))
    strategy_id = KIND_STRATEGY_MAP[kind_name]
    spec = record["spec"]
    params = spec.get("params") or {}
    grant_path = root / wb_auth.GRANT_RELPATH
    grant = json.loads(grant_path.read_bytes()) if grant_path.is_file() else {}
    assumptions = grant.get("assumptions") or {}
    approved_proxy = (
        float(assumptions["funding_proxy_rate_8h"])
        if assumptions.get("allow_funding_proxy") and assumptions.get("funding_proxy_rate_8h") is not None
        else None
    )

    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    funding: dict[str, dict[int, float]] | None = None
    funding_marks: dict[str, dict[int, float]] = {}
    funding_mark_sources: dict[str, dict[int, str]] | None = None
    funding_gap_slots: dict[str, list[dict[str, Any]]] = {}
    data_provenance: dict[str, Any] = {}

    # 1. Explicit dataset JSON path declared in grant (for synthetic/governed test datasets)
    dataset_file = grant.get("dataset_file")
    if dataset_file:
        dp = Path(dataset_file)
        if not dp.is_absolute():
            dp = (data_dir / dp).resolve()
        if dp.is_file():
            hourly, bars_15m, funding = _load_json_fixture_dataset(dp)
            data_provenance = {
                "source": "GRANT_DATASET_FILE",
                "data_origin": "SYNTHETIC_ENGINEERING",
                "synthetic": True,
                "dataset_file": str(dp),
            }

    # 2a. Authorized multi-year 1h + funding + mark SQLite snapshot (for CS runs starting before 2025-10-27)
    if not hourly and not bars_15m and strategy_id == "CS-MAPT-CS" and grant.get("multiyear_snapshot_root"):
        start_ms = _iso_day_to_ms(str(params.get("window.start_utc") or "2025-10-27"))
        if start_ms < _iso_day_to_ms("2025-10-27"):
            my_root = Path(str(grant["multiyear_snapshot_root"]))
            if my_root.is_dir():
                pool = str(params.get("universe.pool") or "fixed_20")
                active_syms = list(FIXED_20_UNIVERSE[:12] if pool == "top12_liquid" else FIXED_20_UNIVERSE)
                end_ms = min(
                    _iso_day_to_ms(str(params.get("window.end_utc") or HOLDOUT_CUTOFF_UTC)),
                    _iso_day_to_ms(HOLDOUT_CUTOFF_UTC),
                )
                funding_mark_sources = {}
                rec_dir = Path(str(grant["data_root"])) if grant.get("data_root") else None
                hourly, funding, funding_gap_slots, data_provenance = _load_multiyear_sqlite_dataset(
                    my_root,
                    active_syms,
                    start_ms,
                    end_ms,
                    recovery_dir=rec_dir,
                    out_funding_marks=funding_marks,
                    out_funding_mark_sources=funding_mark_sources,
                )

    # 2b. Authorized recovered 20-symbol parquet root declared in grant (real L2 334d/370d runs)
    if not hourly and not bars_15m and grant.get("data_root"):
        dr = Path(str(grant["data_root"]))
        if dr.is_dir():
            pool = str(params.get("universe.pool") or "fixed_20")
            active_syms = list(FIXED_20_UNIVERSE[:12] if pool == "top12_liquid" else FIXED_20_UNIVERSE)
            start_ms = _iso_day_to_ms(str(params.get("window.start_utc") or "2025-10-27"))
            end_ms = min(
                _iso_day_to_ms(str(params.get("window.end_utc") or HOLDOUT_CUTOFF_UTC)),
                _iso_day_to_ms(HOLDOUT_CUTOFF_UTC),
            )
            hourly, bars_15m, funding, funding_gap_slots, data_provenance = _load_recovered_mapt_dataset(
                dr,
                active_syms,
                start_ms,
                end_ms,
                need_hourly=(strategy_id in ("CS-MAPT-CS", "CS-MAPT-EVT")),
                need_15m=(strategy_id in ("CS-MAPT-INTRA", "CS-MAPT-EVT")),
                out_funding_marks=funding_marks,
            )

    # 3. Fallback: read-only SQLite store under data_dir (mode=ro)
    if not hourly and not bars_15m:
        for candidate in (data_dir / "sigforge.db", data_dir / "market_data.db"):
            if candidate.is_file():
                hourly = _load_sqlite_hourly_ro(candidate, FIXED_20_UNIVERSE)
                if hourly:
                    data_provenance = {
                        "source": "SQLITE_RO_FALLBACK",
                        "data_origin": "UNVERIFIED_PROVENANCE",
                        "synthetic": False,
                        "db": str(candidate),
                    }
                    break

    if not hourly and not bars_15m:
        result = {
            "record_id": record["record_id"],
            "kind": kind_name,
            "strategy_id": strategy_id,
            "spec": spec,
            "spec_sha256": record["spec_sha256"],
            "status": "BLOCKED_DATA_UNAVAILABLE",
            "reason": "未在授权数据根或只读研究库中找到所选时间窗的历史行情数据（禁止伪造行情）",
            "authorizes_orders": False,
            "live_eligible": False,
            "summary": {"status": "BLOCKED_DATA_UNAVAILABLE"},
        }
        return result, []

    if strategy_id == "CS-MAPT-CS":
        body = run_cs_spec(
            hourly,
            spec,
            funding_by_symbol=funding,
            funding_mark_by_symbol=funding_marks or None,
            funding_mark_source_by_symbol=funding_mark_sources,
            funding_gap_slots=funding_gap_slots,
            approved_funding_proxy_rate=approved_proxy,
        )
    elif strategy_id == "CS-MAPT-INTRA":
        body = run_intra_spec(
            bars_15m,
            spec,
            funding_by_symbol=funding,
            funding_mark_by_symbol=funding_marks or None,
            funding_gap_slots=funding_gap_slots,
            approved_funding_proxy_rate=approved_proxy,
        )
    else:
        body = run_evt_spec(
            hourly,
            bars_15m,
            spec,
            funding_by_symbol=funding,
            funding_mark_by_symbol=funding_marks or None,
            funding_gap_slots=funding_gap_slots,
            approved_funding_proxy_rate=approved_proxy,
        )

    live_code_sha = wb_auth.compute_code_fingerprints(root)
    code_bundle_sha = spec_sha256(live_code_sha) if live_code_sha else None
    result = {
        **body,
        "record_id": record["record_id"],
        "kind": kind_name,
        "name": record.get("name"),
        "spec": spec,
        "spec_sha256": record["spec_sha256"],
        "grant_id": grant.get("grant_id"),
        "code_sha256": live_code_sha,
        "code_bundle_sha256": code_bundle_sha,
        "data_provenance": data_provenance,
        "data_origin": classify_data_origin({"data_provenance": data_provenance}, record),
        "authorizes_orders": False,
        "live_eligible": False,
    }
    # Exploration trials were already atomically reserved BEFORE execution in reserve_workbench_attempt()
    # so we return empty list to avoid double-counting in research_run.py.
    return result, []


# ---------------------------------------------------------------------------
# Runs Query, Trade Pagination & Multi-Run Comparison
# ---------------------------------------------------------------------------


def list_workbench_runs(
    data_dir: Path,
    *,
    strategy_id: str | None = None,
    mode: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    kinds = [STRATEGY_KIND_MAP[strategy_id]] if strategy_id in STRATEGY_KIND_MAP else list(STORE_BY_KIND)
    items: list[dict[str, Any]] = []
    for k in kinds:
        store = STORE_BY_KIND[k]
        for rec in store.records(data_dir) or []:
            rid = str(rec.get("record_id") or "")
            run_state = runs.status(data_dir, rid) if rec.get("status") == "APPROVED" else None
            eff_state = str(run_state.get("state")) if run_state else str(rec.get("status"))
            rec_mode = str((rec.get("spec") or {}).get("mode") or "")
            if mode and rec_mode != mode:
                continue
            if status and eff_state != status:
                continue
            res = runs.result(data_dir, rid) if (run_state and run_state.get("has_result")) else None
            origin = classify_data_origin(res, rec)
            items.append({
                "record_id": rid,
                "kind": k,
                "strategy_id": KIND_STRATEGY_MAP[k],
                "name": rec.get("name"),
                "mode": rec_mode,
                "status": rec.get("status"),
                "state": eff_state,
                "spec_sha256": rec.get("spec_sha256"),
                "spec_sha256_short": str(rec.get("spec_sha256") or "")[:8],
                "submitted_by": rec.get("submitted_by"),
                "submitted_at": rec.get("submitted_at"),
                "decided_by": rec.get("decided_by"),
                "decided_at": rec.get("decided_at"),
                "trials": trials_for_spec(rec.get("spec") or {}),
                "run": run_state,
                "runner_version": (res or {}).get("runner_version"),
                "code_bundle_sha256": (res or {}).get("code_bundle_sha256"),
                "summary": (res or {}).get("summary"),
                "data_origin": origin,
                "data_provenance": (res or {}).get("data_provenance") or rec.get("data_provenance"),
                "disclosures": (res or {}).get("disclosures") or (rec.get("spec") or {}).get("disclosures") or [],
            })
    items.sort(key=lambda x: str(x.get("submitted_at") or ""), reverse=True)
    return items[: max(1, min(limit, 200))]


def get_workbench_run_detail(data_dir: Path, kind_name: str, record_id: str) -> dict[str, Any]:
    if kind_name not in STORE_BY_KIND:
        raise RecordError(404, "UNKNOWN_KIND", f"unknown workbench kind {kind_name!r}")
    store = STORE_BY_KIND[kind_name]
    rec = store.find(store.read(data_dir), record_id)
    run_state = runs.status(data_dir, record_id) if rec.get("status") == "APPROVED" else None
    res = runs.result(data_dir, record_id) if (run_state and run_state.get("has_result")) else None
    metrics_v2 = recompute_persisted_run_metrics(res) if res else None
    return {
        **rec,
        "kind": kind_name,
        "strategy_id": KIND_STRATEGY_MAP[kind_name],
        "state": str(run_state.get("state")) if run_state else str(rec.get("status")),
        "run": run_state,
        "result": res,
        "metrics_v2": metrics_v2,
        "data_origin": classify_data_origin(res, rec),
        "data_provenance": (res or {}).get("data_provenance") or rec.get("data_provenance"),
        "log_tail": runs.log_tail(data_dir, record_id, 80),
        "authorizes_orders": False,
        "live_eligible": False,
    }


def get_workbench_run_trades(
    data_dir: Path,
    kind_name: str,
    record_id: str,
    *,
    symbol: str | None = None,
    side: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    detail = get_workbench_run_detail(data_dir, kind_name, record_id)
    res = detail.get("result") or {}
    all_trades = list(res.get("trades") or [])
    if symbol:
        all_trades = [t for t in all_trades if str(t.get("symbol") or "").upper() == symbol.upper()]
    if side:
        all_trades = [t for t in all_trades if str(t.get("side") or "").upper() == side.upper()]
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    lo = (page - 1) * page_size
    return {
        "record_id": record_id,
        "kind": kind_name,
        "total": len(all_trades),
        "page": page,
        "page_size": page_size,
        "rows": all_trades[lo : lo + page_size],
    }


def get_workbench_run_log(data_dir: Path, kind_name: str, record_id: str, *, tail: int = 200) -> dict[str, Any]:
    if kind_name not in STORE_BY_KIND:
        raise RecordError(404, "UNKNOWN_KIND", f"unknown workbench kind {kind_name!r}")
    store = STORE_BY_KIND[kind_name]
    rec = store.find(store.read(data_dir), record_id)
    run_state = runs.status(data_dir, record_id) if rec.get("status") == "APPROVED" else None
    hb = runs.run_dir(data_dir, record_id) / "heartbeat"
    hb_age = None
    if hb.is_file():
        hb_age = round(max(0.0, _now().timestamp() - hb.stat().st_mtime), 2)
    return {
        "record_id": record_id,
        "kind": kind_name,
        "state": str(run_state.get("state")) if run_state else str(rec.get("status")),
        "heartbeat_age_s": hb_age,
        "error": (run_state or {}).get("error"),
        "lines": runs.log_tail(data_dir, record_id, max(10, min(tail, 1000))),
    }


def compare_workbench_runs(
    data_dir: Path,
    run_refs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if not (2 <= len(run_refs) <= 4):
        raise RecordError(422, "COMPARE_COUNT", "compare requires 2 to 4 run references")
    loaded: list[dict[str, Any]] = []
    for ref in run_refs:
        k = str(ref.get("kind") or "")
        rid = str(ref.get("record_id") or "")
        det = get_workbench_run_detail(data_dir, k, rid)
        loaded.append(det)

    # Parameter diffs relative to the first run (when same strategy)
    base_sid = loaded[0]["strategy_id"]
    base_params = (loaded[0].get("spec") or {}).get("params") or {}
    comparisons: list[dict[str, Any]] = []
    aligned_series: list[dict[str, Any]] = []
    for det in loaded:
        res = det.get("result") or {}
        params = (det.get("spec") or {}).get("params") or {}
        diffs = diff_param_maps(base_sid, base_params, params) if det["strategy_id"] == base_sid else []
        comparisons.append({
            "record_id": det["record_id"],
            "kind": det["kind"],
            "strategy_id": det["strategy_id"],
            "name": det.get("name"),
            "mode": (det.get("spec") or {}).get("mode"),
            "state": det["state"],
            "spec_sha256": det.get("spec_sha256"),
            "runner_version": res.get("runner_version"),
            "code_bundle_sha256": res.get("code_bundle_sha256"),
            "data_origin": det.get("data_origin") or classify_data_origin(res, det),
            "summary": res.get("summary"),
            "dual_ledger": res.get("dual_ledger"),
            "fusion_comparison": res.get("fusion_comparison"),
            "diffs_vs_first": diffs,
        })
        aligned_series.append({
            "record_id": det["record_id"],
            "label": f"{det.get('name') or det['record_id']} ({det['strategy_id']})",
            "equity_curve": res.get("equity_curve") or [],
        })
    return {
        "schema_version": "cs_mapt_run_comparison/1",
        "runs": comparisons,
        "series": aligned_series,
        "authorizes_orders": False,
        "live_eligible": False,
    }
