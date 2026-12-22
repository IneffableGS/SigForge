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
from sigforge.indicators.series import OHLCVSeries
from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_spec
from sigforge.layer7_evolution.research.cs_mapt_evt_runner import run_evt_spec
from sigforge.layer7_evolution.research.cs_mapt_intra_runner import run_intra_spec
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
        # Anti-replay preflight check
        digest = spec_sha256(spec)
        if (data_dir / wb_auth.CLAIMS_RELPATH / digest[:16]).exists():
            raise RecordError(409, "WORKBENCH_ATTEMPT_CONSUMED", f"spec {digest[:16]} was already claimed")
        return spec, {
            "status": "OWNER_CONFIRMATION_REQUIRED",
            "strategy_id": strategy_id,
            "mode": mode,
            "grant_sha256": grant_sha,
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
    _, grant_sha, _ = wb_auth.verify_workbench_grant(
        data_dir,
        root,
        strategy_id=strategy_id,
        mode=mode,
        spec=spec,
        required_trials=trials,
        owner=owner,
        now=now,
    )
    return wb_auth.reserve_workbench_attempt(
        data_dir,
        kind=kind_name,
        record=record,
        grant_sha=grant_sha,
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
    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    for sym, row in (raw.get("hourly") or {}).items():
        hourly[sym] = OHLCVSeries(
            ts=np.asarray(row["ts"], dtype=np.int64),
            open=np.asarray(row["open"], dtype=np.float64),
            high=np.asarray(row["high"], dtype=np.float64),
            low=np.asarray(row["low"], dtype=np.float64),
            close=np.asarray(row["close"], dtype=np.float64),
            volume=np.asarray(row["volume"], dtype=np.float64),
            timeframe_minutes=60,
            quote_volume=np.asarray(row["quote_volume"], dtype=np.float64) if "quote_volume" in row else None,
            taker_buy_volume=np.asarray(row["taker_buy_volume"], dtype=np.float64) if "taker_buy_volume" in row else None,
        )
    for sym, row in (raw.get("bars_15m") or {}).items():
        bars_15m[sym] = OHLCVSeries(
            ts=np.asarray(row["ts"], dtype=np.int64),
            open=np.asarray(row["open"], dtype=np.float64),
            high=np.asarray(row["high"], dtype=np.float64),
            low=np.asarray(row["low"], dtype=np.float64),
            close=np.asarray(row["close"], dtype=np.float64),
            volume=np.asarray(row["volume"], dtype=np.float64),
            timeframe_minutes=15,
            quote_volume=np.asarray(row["quote_volume"], dtype=np.float64) if "quote_volume" in row else None,
        )
    funding: dict[str, dict[int, float]] | None = None
    if isinstance(raw.get("funding"), Mapping):
        funding = {
            sym: {int(k): float(v) for k, v in fdict.items()}
            for sym, fdict in raw["funding"].items()
        }
    return hourly, bars_15m, funding


def _load_sqlite_hourly_ro(db_path: Path, symbols: Sequence[str]) -> dict[str, OHLCVSeries]:
    if not db_path.is_file():
        return {}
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
                "WHERE symbol=? AND timeframe='1h' ORDER BY ts_ms ASC",
                (sym,),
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


def execute_workbench_record(
    kind_name: str,
    data_dir: Path,
    record: Mapping[str, Any],
    _directory: Path,
    root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], list[Any]]:
    """Child-process entry invoked by ``scripts/research/research_run.py``."""
    strategy_id = KIND_STRATEGY_MAP[kind_name]
    spec = record["spec"]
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

    # 1. Explicit dataset JSON path declared in grant (for synthetic/governed test datasets)
    dataset_file = grant.get("dataset_file")
    if dataset_file:
        dp = Path(dataset_file)
        if not dp.is_absolute():
            dp = (data_dir / dp).resolve()
        if dp.is_file():
            hourly, bars_15m, funding = _load_json_fixture_dataset(dp)

    # 2. Fallback: read-only SQLite store under data_dir (mode=ro)
    if not hourly:
        for candidate in (data_dir / "sigforge.db", data_dir / "market_data.db"):
            if candidate.is_file():
                hourly = _load_sqlite_hourly_ro(candidate, FIXED_20_UNIVERSE)
                if hourly:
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
        body = run_cs_spec(hourly, spec, funding_by_symbol=funding, approved_funding_proxy_rate=approved_proxy)
    elif strategy_id == "CS-MAPT-INTRA":
        body = run_intra_spec(bars_15m, spec, funding_by_symbol=funding, approved_funding_proxy_rate=approved_proxy)
    else:
        body = run_evt_spec(hourly, bars_15m, spec, funding_by_symbol=funding, approved_funding_proxy_rate=approved_proxy)

    result = {
        **body,
        "record_id": record["record_id"],
        "kind": kind_name,
        "name": record.get("name"),
        "spec": spec,
        "spec_sha256": record["spec_sha256"],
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
                "summary": (res or {}).get("summary"),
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
    return {
        **rec,
        "kind": kind_name,
        "strategy_id": KIND_STRATEGY_MAP[kind_name],
        "state": str(run_state.get("state")) if run_state else str(rec.get("status")),
        "run": run_state,
        "result": res,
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
