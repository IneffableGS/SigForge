"""Read-only observatory aggregation services for PIT Universe, Research Evidence Lineage, and Portfolio Risk.

Strict governance invariants:
  - 100% READ-ONLY: zero file writes, zero DB writes, SQLite strictly opened via ``mode=ro`` URI.
  - Strict Holdout firewall: research queries never expose timestamps >= 2026-12-01 UTC.
  - Controlled path resolution: respects env vars and active workspace data_dir without assuming
    identical local vs cloud filesystem paths.
  - Honest evidence taxonomy: preserves 5-level EvidenceConfidence and never fabricates data,
    correlation edges, rankings, or economic qualification.
  - Zero trial consumption, zero strategy re-execution, zero modification to S1/S2/S4 or Frozen Zone.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import os
import sqlite3
import tempfile
import threading
from collections import OrderedDict, defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sigforge.application import cs_mapt_workbench_auth as wb_auth
from sigforge.application import cs_mapt_workbench_service as wb_svc
from sigforge.layer0_universe.pit_um_futures import (
    AssetClass,
    EvidenceConfidence,
    HOLDOUT_CUTOFF_MS,
    HOLDOUT_CUTOFF_UTC,
    KNOWN_CRYPTO_INDEX_SYMBOLS,
    KNOWN_TICKER_REUSE_SPLITS_MS,
    KNOWN_UM_MIGRATIONS,
    LifecycleStatus,
    PitUmUniverseEngine,
    compute_pool_turnover_and_overlap,
)
from sigforge.layer7_evolution.research import cs_mapt_cs_runner as cs_runner
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import FIXED_20_UNIVERSE

REPO_ROOT = Path(__file__).resolve().parents[3]

# Bounded LRU in-memory read-only cache keyed by (key, mtime_ns, size) + concurrency guard for 2C4G hosts
_RO_CACHE: OrderedDict[str, tuple[tuple[Any, ...], Any]] = OrderedDict()
_RO_CACHE_LOCK = threading.Lock()
_DB_CONCURRENCY_SEM = threading.BoundedSemaphore(4)
_MAX_CACHE_ITEMS = 32

# Authoritative archived version index (immutable historical build facts from PR #47 & Phase 2/3 reports)
PIT_VERSION_INDEX: list[dict[str, Any]] = [
    {
        "version_id": "PIT-UM-253-PHASE2",
        "stage": "Phase 2 (2026-12-26)",
        "universe_scope": "253 symbols (unfiltered UM USDT perps; includes 2026 TradFi overlap)",
        "db_file": "pit_um_futures_2020_202611.db (v1, 79.45 MB)",
        "sha256": "4c5da844dada5353daf4aa72cf769d2c5e52eb6dab276ad8be1d1540696a79fa",
        "weeks": 291,
        "delisted_count": 43,
        "overlap_with_fixed20": 0.4895,
        "status": "SUPERSEDED_BY_PURE_CRYPTO_267",
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "note_zh": "旧版 253 币口径包含 2026 TradFi 永续混入，保留用于历史对照；已被纯 Crypto 267 币快照取代。",
    },
    {
        "version_id": "PIT-UM-935-REGISTRY-V2",
        "stage": "Phase 3 P1 (2026-12-26)",
        "universe_scope": "935 USDT perpetuals (676 pure Crypto, 248 TradFi, 6 Index, 3 Stable, 2 Lev) + 50 delivery",
        "db_file": "pit_um_futures_2020_202611.db (v2, 79.61 MB)",
        "sha256": "161d415d04e1debbcc7261aad6dfea289db04c5b8715df9085b5cf3c9f39c853",
        "weeks": 309,
        "delisted_count": 171,
        "overlap_with_fixed20": None,
        "status": "SEALED_CURRENT",
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "note_zh": "全宇宙 935/935 零错误补齐，含 ANTUSDT/MDTUSDT/NUUSDT 三项加密->TradFi 代码复用时间切分点。",
    },
    {
        "version_id": "PIT-CRYPTO-267-SNAPSHOT-V1",
        "stage": "Phase 3 P2 Closure (2026-12-26)",
        "universe_scope": "267 pure Crypto PIT Top-20 symbols (43 delisted/migrated) · 1h klines + funding + 3-tier mark",
        "db_file": "pit_crypto_klines_1h.db (216.97 MB) + pit_crypto_funding_mark.db (45.54 MB)",
        "sha256": "5ed7dca490e16d32efed0c4403d2a15c082989a54bd5321fdd2dd4802171c776",
        "funding_db_sha256": "56732fa6bad54954a683b0e0d907b1c519720a484f25725726a0c87adfda6889",
        "rule_fingerprint_sha256": "c2b42c58c1de921aba254a63b3bdd2140c01cb43545ef5d96eb8b2c165091ce4",
        "weeks": 309,
        "delisted_count": 43,
        "overlap_with_fixed20": 0.5142,
        "status": "SEALED_CURRENT",
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "note_zh": "最终纯 Crypto 267 币多年期不可变快照（< 2026-12-01），仅用于 L2 无幸存者偏差研究底座；L3 仍缺 17/17 外部证据。",
    },
]

# Known archive gaps (explicitly separated from true delistings)
KNOWN_ARCHIVE_GAPS: list[dict[str, Any]] = [
    {
        "event_id": "GAP-2022-04-01-48H",
        "window_utc": "2022-04-01T00:00Z .. 2022-04-02T23:00Z",
        "duration_hours": 48,
        "category": "SHORT_ARCHIVE_GAP",
        "symbols": ["SOLUSDT", "XRPUSDT", "NEARUSDT", "SANDUSDT", "MANAUSDT", "FTMUSDT", "WAVESUSDT", "LUNAUSDT"],
        "confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "treatment": "ARCHIVE_GAP_MTM_LAST_OBSERVED_BAR_NO_DELIST_PENALTY",
        "note_zh": "Binance Data Vision 官方 48h 山寨归档缺口，2022-04-03 全员恢复正常交易；引擎按短缺口结转，不误判为退市。",
    },
    {
        "event_id": "DELIST-2022-05-12-LUNA",
        "window_utc": "2022-05-12T06:00Z (delisted)",
        "duration_hours": None,
        "category": "TRUE_INTRAPERIOD_DELISTING",
        "symbols": ["LUNAUSDT"],
        "confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "treatment": "EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL",
        "note_zh": "Terra/LUNA 崩盘真实盘中停牌退市（L2 末根闭合 bar 代理，非真实可成交回报）。",
    },
    {
        "event_id": "FUNDING-404-ACTIVE-MONTHS",
        "window_utc": "2021-07..2022-12 (5 active holding months / 16 member-weeks)",
        "duration_hours": None,
        "category": "FUNDING_ARCHIVE_404",
        "symbols": ["ICPUSDT", "BNXUSDT", "TLMUSDT"],
        "confidence": EvidenceConfidence.UNVERIFIABLE.value,
        "treatment": "EXPLICIT_MISSING_NO_SILENT_ZERO",
        "note_zh": "官方资金费归档 404 导致 16 个持仓成员周无观测资金费（占 6,180 槽位 0.26%），严禁静默填零。",
    },
    {
        "event_id": "MARK-404-CN-MEME-2026",
        "window_utc": "2026-04 .. 2026-05 (1,638 unresolved mark events)",
        "duration_hours": None,
        "category": "MARK_PRICE_UNRESOLVED",
        "symbols": ["币安人生USDT", "龙虾USDT"],
        "confidence": EvidenceConfidence.UNVERIFIABLE.value,
        "treatment": "UNRESOLVED_MARK_TAGGED",
        "note_zh": "2026 年 4–5 月官方 markPriceKlines 归档 404 导致 1,638 条未解决标记价（占全部 2,899 条未解决的 56.5%）。",
    },
]

# Known ticker-reuse splits (Crypto delisted -> 2026 TradFi equity perp)
KNOWN_TICKER_REUSE_RECORDS: list[dict[str, Any]] = [
    {
        "symbol": "ANTUSDT",
        "old_asset": "Aragon DAO (CRYPTO_PERPETUAL)",
        "old_window_utc": "2021-12-27 .. 2024-06-01",
        "split_ts_ms": KNOWN_TICKER_REUSE_SPLITS_MS.get("ANTUSDT"),
        "new_asset": "2026 TradFi Equity Perpetual (TRADFI_EQUITY_PERP)",
        "confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
    },
    {
        "symbol": "MDTUSDT",
        "old_asset": "Measurable Data Token (CRYPTO_PERPETUAL)",
        "old_window_utc": "2023-06-30 .. 2026-10-16",
        "split_ts_ms": int(datetime(2026, 10, 16, tzinfo=timezone.utc).timestamp() * 1000),
        "new_asset": "2026 TradFi Equity Perpetual (TRADFI_EQUITY_PERP)",
        "confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
    },
    {
        "symbol": "NUUSDT",
        "old_asset": "NuCypher (CRYPTO_PERPETUAL)",
        "old_window_utc": "2021-10-21 .. 2024-06-29",
        "split_ts_ms": int(datetime(2024, 6, 29, tzinfo=timezone.utc).timestamp() * 1000),
        "new_asset": "2026 TradFi Equity Perpetual (TRADFI_EQUITY_PERP)",
        "confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
    },
]


def _cache_get(key: str, stamp: tuple[Any, ...]) -> Any | None:
    with _RO_CACHE_LOCK:
        hit = _RO_CACHE.get(key)
        if hit is not None and hit[0] == stamp:
            _RO_CACHE.move_to_end(key)
            return hit[1]
    return None


def _cache_set(key: str, stamp: tuple[Any, ...], value: Any) -> Any:
    with _RO_CACHE_LOCK:
        _RO_CACHE[key] = (stamp, value)
        _RO_CACHE.move_to_end(key)
        while len(_RO_CACHE) > _MAX_CACHE_ITEMS:
            _RO_CACHE.popitem(last=False)
    return value


def _allowed_observatory_roots(data_dir: Path, root: Path) -> list[Path]:
    roots: list[Path] = []
    for cand in (data_dir, root / "data", Path(tempfile.gettempdir())):
        try:
            roots.append(cand.resolve(strict=False))
        except OSError:
            continue
    if os.name == "posix":
        roots.append(Path("/data/sigforge").resolve(strict=False))
    extra = os.getenv("SIGFORGE_OBSERVATORY_ALLOWED_ROOTS", "").strip()
    if extra:
        for item in extra.split(os.pathsep):
            item = item.strip()
            if item:
                try:
                    roots.append(Path(item).resolve(strict=False))
                except OSError:
                    continue
    return roots


def _validate_controlled_path(
    raw: Path | str | None,
    allowed_roots: Sequence[Path],
    *,
    expect_dir: bool = False,
    allowed_suffixes: tuple[str, ...] | None = None,
) -> Path | None:
    """Resolve symlinks and reject traversal / escapes outside controlled allowlisted roots."""
    if not raw:
        return None
    raw_str = str(raw).strip()
    if not raw_str or "\x00" in raw_str:
        return None
    try:
        p = Path(raw_str)
        if ".." in p.parts:
            return None
        resolved = p.resolve(strict=True)
    except OSError:
        return None
    if expect_dir and not resolved.is_dir():
        return None
    if not expect_dir and not resolved.is_file():
        return None
    if allowed_suffixes and resolved.suffix.lower() not in allowed_suffixes:
        return None
    for ar in allowed_roots:
        try:
            resolved.relative_to(ar)
            return resolved
        except ValueError:
            continue
    return None


def _redact_source(path: Path | None, data_dir: Path, root: Path) -> dict[str, Any]:
    """Never expose raw absolute host paths over public read-only observatory endpoints."""
    if path is None:
        return {"available": False, "label": None, "origin": "ABSENT"}
    try:
        rel = path.resolve(strict=False).relative_to(data_dir.resolve(strict=False))
        return {"available": True, "label": rel.as_posix(), "origin": "WORKSPACE_DATA"}
    except ValueError:
        pass
    try:
        rel = path.resolve(strict=False).relative_to(root.resolve(strict=False))
        return {"available": True, "label": rel.as_posix(), "origin": "REPO_DATA"}
    except ValueError:
        pass
    return {"available": True, "label": path.name, "origin": "CONTROLLED_EXTERNAL_MOUNT"}


def _parse_iso_date_ms(val: str) -> int:
    try:
        dt = datetime.strptime(val[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"invalid YYYY-MM-DD date: {val!r}") from exc
    return int(dt.timestamp() * 1000)


def _file_stamp(path: Path | None) -> tuple[str, int, int]:
    if path is None or not path.exists():
        return ("NONE", 0, 0)
    try:
        st = path.stat()
        return (str(path.resolve()), int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return (str(path), 0, 0)


def _open_ro_sqlite(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{quote(db_path.resolve().as_posix())}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def _sha256_small_file(path: Path) -> str | None:
    try:
        if not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
            return None
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def resolve_pit_paths(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Resolve PIT databases & manifests through controlled allowlisted env/workspace config."""
    allowed_roots = _allowed_observatory_roots(data_dir, root)
    env_pit_db = os.getenv("SIGFORGE_PIT_UM_DB", "").strip()
    env_snap_dir = os.getenv("SIGFORGE_PIT_SNAPSHOT_DIR", "").strip()
    env_my_dir = os.getenv("SIGFORGE_MULTIYEAR_SNAPSHOT_DIR", "").strip()
    env_roster_dir = os.getenv("SIGFORGE_FORWARD_PIT_ROSTER_DIR", "").strip()

    def _first_valid(
        candidates: Sequence[Path | str],
        *,
        expect_dir: bool = False,
        allowed_suffixes: tuple[str, ...] | None = None,
    ) -> Path | None:
        for cand in candidates:
            validated = _validate_controlled_path(
                cand,
                allowed_roots,
                expect_dir=expect_dir,
                allowed_suffixes=allowed_suffixes,
            )
            if validated is not None:
                return validated
        return None

    pit_db_candidates: list[Path | str] = [
        *([env_pit_db] if env_pit_db else []),
        data_dir / "research" / "pit_um_futures" / "pit_um_futures_2020_202611.db",
        data_dir / "pit_um_futures" / "pit_um_futures_2020_202611.db",
    ]
    if os.name == "posix":
        pit_db_candidates.append(Path("/data/sigforge/research/pit_um_futures/pit_um_futures_2020_202611.db"))

    snap_dir_candidates: list[Path | str] = [
        *([env_snap_dir] if env_snap_dir else []),
        data_dir / "research" / "pit_um_crypto_snapshot",
        data_dir / "pit_um_crypto_snapshot",
    ]
    if os.name == "posix":
        snap_dir_candidates.append(Path("/data/sigforge/research/pit_um_crypto_snapshot"))

    my_dir_candidates: list[Path | str] = [
        *([env_my_dir] if env_my_dir else []),
        data_dir / "research" / "cs_mapt_multiyear",
        data_dir / "cs_mapt_multiyear",
    ]
    if os.name == "posix":
        my_dir_candidates.append(Path("/data/sigforge/research/cs_mapt_multiyear"))

    roster_candidates: list[Path | str] = [
        *([env_roster_dir] if env_roster_dir else []),
        data_dir / "forward_aux" / "pit_roster",
        data_dir / "research" / "forward_aux" / "pit_roster",
    ]
    if os.name == "posix":
        roster_candidates.append(Path("/data/sigforge/forward_aux/pit_roster"))

    pit_um_db = _first_valid(pit_db_candidates, expect_dir=False, allowed_suffixes=(".db", ".sqlite", ".sqlite3"))
    pit_snapshot_dir = _first_valid(snap_dir_candidates, expect_dir=True)
    multiyear_dir = _first_valid(my_dir_candidates, expect_dir=True)
    forward_roster_dir = _first_valid(roster_candidates, expect_dir=True)

    local_membership_json = _first_valid(
        [data_dir / "research" / "pit_universe" / "membership_top20.json"],
        expect_dir=False,
        allowed_suffixes=(".json",),
    )
    local_index20_json = _first_valid(
        [data_dir / "universe" / "binance_index20_v1.json"],
        expect_dir=False,
        allowed_suffixes=(".json",),
    )
    local_perp_daily_db = _first_valid(
        [data_dir / "research" / "universe100" / "perp_daily.db"],
        expect_dir=False,
        allowed_suffixes=(".db", ".sqlite", ".sqlite3"),
    )
    local_deriv_db = _first_valid(
        [data_dir / "research" / "universe100" / "derivatives.db"],
        expect_dir=False,
        allowed_suffixes=(".db", ".sqlite", ".sqlite3"),
    )

    pit_um_manifest = (
        _validate_controlled_path(pit_um_db.with_name("pit_manifest.json"), allowed_roots, allowed_suffixes=(".json",))
        if pit_um_db
        else None
    )
    pit_snapshot_manifest = (
        _validate_controlled_path(
            pit_snapshot_dir / "pit_crypto_snapshot_manifest.json",
            allowed_roots,
            allowed_suffixes=(".json",),
        )
        if pit_snapshot_dir
        else None
    )

    return {
        "pit_um_db": pit_um_db,
        "pit_um_manifest": pit_um_manifest,
        "pit_snapshot_dir": pit_snapshot_dir,
        "pit_snapshot_manifest": pit_snapshot_manifest,
        "multiyear_dir": multiyear_dir,
        "forward_roster_dir": forward_roster_dir,
        "local_membership_json": local_membership_json,
        "local_index20_json": local_index20_json,
        "local_perp_daily_db": local_perp_daily_db,
        "local_deriv_db": local_deriv_db,
        "env_overrides": {
            "SIGFORGE_PIT_UM_DB": bool(env_pit_db),
            "SIGFORGE_PIT_SNAPSHOT_DIR": bool(env_snap_dir),
            "SIGFORGE_MULTIYEAR_SNAPSHOT_DIR": bool(env_my_dir),
            "SIGFORGE_FORWARD_PIT_ROSTER_DIR": bool(env_roster_dir),
        },
        "env_override_rejected": {
            "SIGFORGE_PIT_UM_DB": bool(env_pit_db and pit_um_db is None),
            "SIGFORGE_PIT_SNAPSHOT_DIR": bool(env_snap_dir and pit_snapshot_dir is None),
            "SIGFORGE_MULTIYEAR_SNAPSHOT_DIR": bool(env_my_dir and multiyear_dir is None),
            "SIGFORGE_FORWARD_PIT_ROSTER_DIR": bool(env_roster_dir and forward_roster_dir is None),
        },
    }


def inspect_pit_research_readiness(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Inspect 5 independent PIT readiness layers directly from live code signatures and workspace state."""
    paths = resolve_pit_paths(data_dir, root)
    grant = wb_auth.inspect_workbench_grant(data_dir, root)

    # Layer 1: Engine primitives (PitUmUniverseEngine + run_cs_l2_backtest PIT support)
    l2_sig = inspect.signature(cs_runner.run_cs_l2_backtest)
    l2_has_pit = "pit_membership_by_ts" in l2_sig.parameters
    l2_has_delist = "delist_exit_penalty_bps" in l2_sig.parameters
    l2_has_low_lev = "disable_hwm_drawdown_controls" in l2_sig.parameters
    l2_has_bear_mult = "exogenous_bear_leverage_mult" in l2_sig.parameters

    # Layer 3: Formal workbench dispatch chain (run_cs_spec + execute_workbench_record)
    spec_sig = inspect.signature(cs_runner.run_cs_spec)
    spec_forwards_pit = "pit_membership_by_ts" in spec_sig.parameters
    exec_src = ""
    try:
        exec_src = inspect.getsource(wb_svc.execute_workbench_record)
    except OSError:
        exec_src = ""
    wb_loads_pit = ("pit_um_crypto_snapshot" in exec_src) or ("PitUmUniverseEngine" in exec_src) or ("pit_membership_by_ts" in exec_src)

    # Layer 2: Snapshot presence on THIS host
    has_pit_db = paths["pit_um_db"] is not None
    has_crypto_snap = paths["pit_snapshot_dir"] is not None and (
        (paths["pit_snapshot_dir"] / "pit_crypto_klines_1h.db").is_file()
        and (paths["pit_snapshot_dir"] / "pit_crypto_funding_mark.db").is_file()
    )
    has_local_monthly = paths["local_membership_json"] is not None or paths["local_index20_json"] is not None

    if has_pit_db and has_crypto_snap:
        snap_status = "READY_ON_HOST"
    elif has_pit_db or has_local_monthly:
        snap_status = "PARTIAL_LOCAL_SOURCE_ONLY"
    else:
        snap_status = "SNAPSHOT_ABSENT_ON_HOST"

    # Layer 4: Authorization state
    auth_status = str(grant.get("status") or "UNKNOWN")
    if grant.get("budget_frozen"):
        auth_layer_status = "BUDGET_FROZEN"
    elif auth_status == "ACTIVE" and int(grant.get("effective_remaining_trials") or 0) > 0:
        auth_layer_status = "ACTIVE_AUTHORIZED"
    else:
        auth_layer_status = auth_status

    # Layer 5: Real PIT runs produced via workbench
    all_runs = wb_svc.list_workbench_runs(data_dir, limit=200)
    pit_real_runs = [
        r for r in all_runs
        if r.get("data_origin") == "REAL_HISTORICAL"
        and str(r.get("runner_version") or "").startswith("cs_mapt_cs_runner/v1.3_pit")
    ]

    wiring_gaps: list[dict[str, str]] = []
    if not spec_forwards_pit:
        wiring_gaps.append({
            "location": "src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py::run_cs_spec",
            "gap": "run_cs_spec() does not yet accept or forward pit_membership_by_ts / delist_exit_penalty_bps / disable_hwm_drawdown_controls / exogenous_bear_leverage_mult to run_cs_l2_backtest().",
            "required_gate": "Owner authorization + new protocol approval (never auto-enabled during freeze).",
        })
    if not wb_loads_pit:
        wiring_gaps.append({
            "location": "src/sigforge/application/cs_mapt_workbench_service.py::execute_workbench_record",
            "gap": "execute_workbench_record() still loads FIXED_20_UNIVERSE from grant.multiyear_snapshot_root / grant.data_root and does not wire PitUmUniverseEngine or pit_um_crypto_snapshot.",
            "required_gate": "Owner HMAC-signed protocol amendment binding pit_crypto_snapshot_manifest.json SHA256 and code_sha256.",
        })

    return {
        "layers": [
            {
                "id": "pit_engine_primitives",
                "label_zh": "1. PIT 引擎原语（PitUmUniverseEngine + cs_mapt_cs_runner v1.3）",
                "label_en": "1. PIT Engine Primitives (PitUmUniverseEngine + v1.3 runner)",
                "status": "READY" if (l2_has_pit and l2_has_delist) else "PARTIAL",
                "details": {
                    "pit_membership_by_ts": l2_has_pit,
                    "delist_exit_penalty_bps": l2_has_delist,
                    "disable_hwm_drawdown_controls": l2_has_low_lev,
                    "exogenous_bear_leverage_mult": l2_has_bear_mult,
                },
            },
            {
                "id": "pit_data_snapshot",
                "label_zh": "2. 不可变 PIT 数据快照（当前宿主机解析）",
                "label_en": "2. Immutable PIT Data Snapshot (Host Resolution)",
                "status": snap_status,
                "details": {
                    "pit_um_db_present": has_pit_db,
                    "pit_crypto_267_snapshot_present": has_crypto_snap,
                    "local_monthly_pit_present": has_local_monthly,
                    "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
                },
            },
            {
                "id": "workbench_execution_wiring",
                "label_zh": "3. 正式工作台执行调用链（execute_workbench_record → run_cs_spec）",
                "label_en": "3. Formal Workbench Execution Chain",
                "status": "READY" if (spec_forwards_pit and wb_loads_pit) else "WIRING_GAP_BLOCKED",
                "details": {
                    "run_cs_spec_forwards_pit": spec_forwards_pit,
                    "execute_workbench_record_loads_pit": wb_loads_pit,
                    "gap_count": len(wiring_gaps),
                },
            },
            {
                "id": "research_authorization",
                "label_zh": "4. 研究授权与试次预算门禁",
                "label_en": "4. Research Authorization & Budget Gate",
                "status": auth_layer_status,
                "details": {
                    "contract_status": grant.get("contract_status"),
                    "budget_frozen": bool(grant.get("budget_frozen")),
                    "cumulative_used_trials": grant.get("cumulative_used_trials"),
                    "effective_remaining_trials": grant.get("effective_remaining_trials"),
                },
            },
            {
                "id": "real_pit_results",
                "label_zh": "5. 已产生的正式 PIT 经济研究结果",
                "label_en": "5. Real PIT Research Results Produced",
                "status": "PRODUCED" if len(pit_real_runs) > 0 else "NOT_RUN",
                "details": {
                    "real_pit_runs_count": len(pit_real_runs),
                    "l3_formal_eligible": False,
                },
            },
        ],
        "wiring_gaps": wiring_gaps,
        "governance_notice_zh": "本页仅提供只读 PIT 观测与就绪度诊断；未获所有者明确批准及新研究协议签字前，不开放 PIT 正式经济回测、不修改签字代码指纹、不解冻研究额度。",
        "authorizes_orders": False,
        "live_eligible": False,
    }


def get_pit_summary(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    paths = resolve_pit_paths(data_dir, root)
    readiness = inspect_pit_research_readiness(data_dir, root)

    snapshot_manifest: dict[str, Any] | None = None
    if paths["pit_snapshot_manifest"]:
        try:
            snapshot_manifest = json.loads(paths["pit_snapshot_manifest"].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            snapshot_manifest = None

    pit_manifest: dict[str, Any] | None = None
    if paths["pit_um_manifest"]:
        try:
            pit_manifest = json.loads(paths["pit_um_manifest"].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pit_manifest = None

    forward_rosters: list[str] = []
    if paths["forward_roster_dir"] and paths["forward_roster_dir"].is_dir():
        forward_rosters = sorted(p.name for p in paths["forward_roster_dir"].glob("roster-*.json.gz"))[-10:]

    has_full_267 = bool(
        paths["pit_um_db"]
        and paths["pit_snapshot_dir"]
        and (paths["pit_snapshot_dir"] / "pit_crypto_klines_1h.db").is_file()
        and (paths["pit_snapshot_dir"] / "pit_crypto_funding_mark.db").is_file()
    )

    return {
        "schema_version": "sigforge_pit_observatory_summary/1",
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "full_snapshot_verification_status": (
            "FULL_SNAPSHOT_MOUNTED_RO" if has_full_267 else "FULL_SNAPSHOT_NOT_VERIFIED"
        ),
        "resolved_sources": {
            "pit_um_db": _redact_source(paths["pit_um_db"], data_dir, root),
            "pit_snapshot_dir": _redact_source(paths["pit_snapshot_dir"], data_dir, root),
            "multiyear_dir": _redact_source(paths["multiyear_dir"], data_dir, root),
            "forward_roster_dir": _redact_source(paths["forward_roster_dir"], data_dir, root),
            "local_membership_json": _redact_source(paths["local_membership_json"], data_dir, root),
            "local_index20_json": _redact_source(paths["local_index20_json"], data_dir, root),
            "local_perp_daily_db": _redact_source(paths["local_perp_daily_db"], data_dir, root),
            "local_deriv_db": _redact_source(paths["local_deriv_db"], data_dir, root),
            "env_overrides": paths["env_overrides"],
            "env_override_rejected": paths["env_override_rejected"],
        },
        "active_mode": (
            "LIVE_PIT_UM_SQLITE"
            if paths["pit_um_db"]
            else "LOCAL_MONTHLY_PIT_JSON"
            if paths["local_membership_json"] or paths["local_index20_json"]
            else "ARCHIVE_METADATA_ONLY"
        ),
        "version_index": PIT_VERSION_INDEX,
        "pit_manifest": pit_manifest,
        "snapshot_manifest": snapshot_manifest,
        "forward_pit_rosters_recent": forward_rosters,
        "fixed_20_universe": list(FIXED_20_UNIVERSE),
        "readiness": readiness,
        "authorizes_orders": False,
        "live_eligible": False,
    }


def _migration_effective_ms(effective_month_utc: str | None) -> int | None:
    if not effective_month_utc:
        return None
    raw = str(effective_month_utc).strip()
    try:
        if len(raw) == 7:
            dt = datetime.strptime(raw, "%Y-%m").replace(tzinfo=timezone.utc)
        else:
            dt = datetime.strptime(raw[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


def _build_evolution_from_pit_db(
    db_path: Path,
    *,
    top_n: int = 20,
    asset_class_filter: str = "CRYPTO_PERPETUAL",
    view_mode: str = "AS_OF",
    start_utc: str | None = None,
    end_utc: str | None = None,
    offset: int = 0,
    limit: int = 320,
) -> dict[str, Any]:
    mode = "RETROSPECTIVE" if str(view_mode).upper() == "RETROSPECTIVE" else "AS_OF"
    stamp = (_file_stamp(db_path), top_n, asset_class_filter, mode, start_utc, end_utc, offset, limit)
    cached = _cache_get("pit_evolution_db", stamp)
    if cached is not None:
        return cached

    with _DB_CONCURRENCY_SEM:
        try:
            engine = PitUmUniverseEngine(db_path, enforce_holdout_cutoff=True, holdout_cutoff_ms=HOLDOUT_CUTOFF_MS)
            with _open_ro_sqlite(db_path) as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if not {"contracts", "daily_klines"}.issubset(tables):
                    return {
                        "status": "CORRUPTED_OR_UNSUPPORTED_SCHEMA",
                        "source_kind": "PIT_UM_SQLITE",
                        "view_mode": mode,
                        "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
                        "granularity": "NONE",
                        "evidence_confidence": EvidenceConfidence.UNVERIFIABLE.value,
                        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
                        "summary": {"n_snapshots": 0},
                        "snapshots": [],
                        "defined_edges": [],
                        "fixed_20_universe": list(FIXED_20_UNIVERSE),
                        "unavailable_reason_zh": "PIT SQLite 缺少必需表 contracts / daily_klines，已按 fail-closed 降级。",
                        "authorizes_orders": False,
                        "live_eligible": False,
                    }
                row = conn.execute(
                    "SELECT MIN(day_ts_ms), MAX(day_ts_ms) FROM daily_klines WHERE day_ts_ms < ?",
                    (HOLDOUT_CUTOFF_MS,),
                ).fetchone()
                reuse_rows = conn.execute(
                    "SELECT symbol, ticker_reuse_split_ts_ms FROM contracts WHERE ticker_reuse_split_ts_ms IS NOT NULL"
                ).fetchall()
                reuse_map = {str(r["symbol"]): int(r["ticker_reuse_split_ts_ms"]) for r in reuse_rows}
        except (sqlite3.DatabaseError, OSError) as exc:
            return {
                "status": "CORRUPTED_OR_UNSUPPORTED_SCHEMA",
                "source_kind": "PIT_UM_SQLITE",
                "view_mode": mode,
                "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
                "granularity": "NONE",
                "evidence_confidence": EvidenceConfidence.UNVERIFIABLE.value,
                "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
                "summary": {"n_snapshots": 0},
                "snapshots": [],
                "defined_edges": [],
                "fixed_20_universe": list(FIXED_20_UNIVERSE),
                "unavailable_reason_zh": f"只读 PIT 数据库不可读取或损坏（{type(exc).__name__}），已 fail-closed 降级。",
                "authorizes_orders": False,
                "live_eligible": False,
            }

        if not row or row[0] is None:
            return {
                "status": "UNAVAILABLE",
                "source_kind": "PIT_UM_SQLITE",
                "view_mode": mode,
                "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
                "granularity": "NONE",
                "evidence_confidence": EvidenceConfidence.UNVERIFIABLE.value,
                "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
                "summary": {"n_snapshots": 0},
                "snapshots": [],
                "defined_edges": [],
                "fixed_20_universe": list(FIXED_20_UNIVERSE),
                "authorizes_orders": False,
                "live_eligible": False,
            }

        min_ms = max(int(row[0]), int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000))
        max_ms = min(int(row[1]), HOLDOUT_CUTOFF_MS - 86_400_000)
        if start_utc:
            min_ms = max(min_ms, _parse_iso_date_ms(start_utc))
        if end_utc:
            max_ms = min(max_ms, _parse_iso_date_ms(end_utc))

        # Align to Fridays 00:00 UTC
        day_ms = 86_400_000
        dt0 = datetime.fromtimestamp(min_ms / 1000.0, tz=timezone.utc)
        days_to_fri = (4 - dt0.weekday()) % 7
        cur = int(datetime(dt0.year, dt0.month, dt0.day, tzinfo=timezone.utc).timestamp() * 1000) + days_to_fri * day_ms
        dates: list[int] = []
        while cur <= max_ms:
            dates.append(cur)
            cur += 7 * day_ms

        allowed_ac: tuple[str, ...] | None = (
            (AssetClass.CRYPTO_PERPETUAL.value,) if asset_class_filter == "CRYPTO_PERPETUAL" else None
        )
        snaps = engine.schedule_pools(dates, top_n=top_n, allowed_asset_classes=allowed_ac)
        raw_summary = compute_pool_turnover_and_overlap(snaps, static_pool=FIXED_20_UNIVERSE)

    fixed_set = set(FIXED_20_UNIVERSE)
    mig_map = {m.old_symbol: m for m in KNOWN_UM_MIGRATIONS if m.new_symbol}
    out_snaps: list[dict[str, Any]] = []
    prev_set: set[str] = set()
    prev_ranks: dict[str, int] = {}
    co_occurrence: dict[tuple[str, str], int] = defaultdict(int)
    symbol_appearances: dict[str, int] = defaultdict(int)

    for s in snaps:
        cur_set = set(s.symbols)
        entered = sorted(cur_set - prev_set) if prev_set else []
        exited = sorted(prev_set - cur_set) if prev_set else []
        retained = sorted(cur_set & prev_set) if prev_set else list(s.symbols)
        overlap = round(len(cur_set & fixed_set) / len(cur_set), 4) if cur_set else 0.0

        members_out = []
        for m in s.members:
            symbol_appearances[m.symbol] += 1
            pr = prev_ranks.get(m.symbol)
            split_ms = reuse_map.get(m.symbol) or KNOWN_TICKER_REUSE_SPLITS_MS.get(m.symbol)
            mig = mig_map.get(m.symbol)
            mig_eff_ms = _migration_effective_ms(mig.effective_month_utc) if mig else None

            if mode == "AS_OF":
                # Strict causal AS_OF: zero future lifecycle/delisting/migration/fixed_20/reuse leakage
                as_of_life = "ACTIVE_AS_OF"
                as_of_mig_target = (
                    mig.new_symbol if (mig and mig_eff_ms is not None and mig_eff_ms <= s.as_of_ts_ms) else None
                )
                as_of_asset_class = (
                    AssetClass.CRYPTO_PERPETUAL.value
                    if (split_ms is not None and s.as_of_ts_ms < split_ms)
                    else AssetClass.CRYPTO_PERPETUAL.value
                )
                as_of_fixed20: bool | None = None
                as_of_reuse_flag = bool(split_ms is not None and s.as_of_ts_ms >= split_ms)
            else:
                as_of_life = m.lifecycle_status
                as_of_mig_target = mig.new_symbol if mig else None
                as_of_asset_class = (
                    AssetClass.TRADFI_EQUITY_PERP.value
                    if (split_ms is not None and s.as_of_ts_ms >= split_ms)
                    else AssetClass.CRYPTO_PERPETUAL.value
                )
                as_of_fixed20 = m.symbol in fixed_set
                as_of_reuse_flag = split_ms is not None

            members_out.append({
                "symbol": m.symbol,
                "rank": m.rank,
                "prev_rank": pr,
                "rank_delta": (pr - m.rank) if pr is not None else None,
                "trailing_quote_volume_usdt": m.trailing_quote_volume_usdt,
                "age_days_as_of": m.age_days_as_of,
                "asset_class_as_of": as_of_asset_class,
                "lifecycle_status": as_of_life,
                "evidence_confidence": m.evidence_confidence,
                "in_fixed_20": as_of_fixed20,
                "status_change": "ENTERED" if m.symbol in entered else "RETAINED",
                "funding_archive_available": m.funding_archive_available,
                "mark_archive_available": m.mark_archive_available,
                "migration_target": as_of_mig_target,
                "ticker_reuse_observed": as_of_reuse_flag,
            })

        syms_sorted = sorted(cur_set)
        for i in range(len(syms_sorted)):
            for j in range(i + 1, len(syms_sorted)):
                co_occurrence[(syms_sorted[i], syms_sorted[j])] += 1

        out_snaps.append({
            "as_of_ts_ms": s.as_of_ts_ms,
            "as_of_utc": s.as_of_utc,
            "date": s.as_of_utc[:10],
            "rule_fingerprint_sha256": s.rule_fingerprint_sha256,
            "total_alive_eligible": s.total_alive_eligible,
            "delisted_member_count": None if mode == "AS_OF" else s.delisted_member_count,
            "overlap_with_fixed20": None if mode == "AS_OF" else overlap,
            "entered": entered,
            "exited": exited,
            "retained_count": len(retained),
            "members": members_out,
        })
        prev_set = cur_set
        prev_ranks = {m.symbol: m.rank for m in s.members}

    total_snaps = len(out_snaps)
    paged_snaps = out_snaps[offset : offset + limit]
    last_ts_ms = paged_snaps[-1]["as_of_ts_ms"] if paged_snaps else 0

    edges: list[dict[str, Any]] = []
    if mode == "RETROSPECTIVE":
        min_co = max(2, int(total_snaps * 0.25))
        for (a, b), cnt in sorted(co_occurrence.items(), key=lambda kv: -kv[1])[:120]:
            if cnt >= min_co:
                edges.append({
                    "source": a,
                    "target": b,
                    "relation_type": "CO_MEMBERSHIP_FREQ",
                    "co_periods": cnt,
                    "co_ratio": round(cnt / max(1, total_snaps), 4),
                })
    for m in KNOWN_UM_MIGRATIONS:
        eff_ms = _migration_effective_ms(m.effective_month_utc)
        if mode == "AS_OF" and (eff_ms is None or eff_ms > last_ts_ms):
            continue
        if m.new_symbol and (m.old_symbol in symbol_appearances or m.new_symbol in symbol_appearances):
            edges.append({
                "source": m.old_symbol,
                "target": m.new_symbol,
                "relation_type": f"MIGRATION_{m.migration_type}",
                "effective_month_utc": m.effective_month_utc,
                "effective_ts_ms": eff_ms,
            })

    summary_out = dict(raw_summary)
    if mode == "AS_OF":
        summary_out["delisted_symbols_ever_selected"] = []
        summary_out["delisted_symbol_count"] = None
        summary_out["mean_overlap_with_static_pool"] = None
        summary_out["min_overlap_with_static_pool"] = None
        summary_out["max_overlap_with_static_pool"] = None

    res = {
        "status": "LIVE_PIT_UM_SQLITE",
        "source_kind": "PIT_UM_SQLITE",
        "view_mode": mode,
        "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
        "granularity": "WEEKLY_FRIDAY_UTC",
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "dataset_manifest_sha256": engine.dataset_manifest_sha256,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "asset_class_filter": asset_class_filter,
        "pagination": {"offset": offset, "limit": limit, "total_snapshots": total_snaps, "returned": len(paged_snaps)},
        "summary": summary_out,
        "snapshots": paged_snaps,
        "defined_edges": edges,
        "edge_semantics_zh": (
            "严格因果 AS_OF 模式：绝不泄漏未来退市、未来迁移、未来代码复用与 2026 fixed_20 幸存者标签；无真实同期关系时不绘制虚假连线。"
            if mode == "AS_OF"
            else "事后复盘 RETROSPECTIVE 模式：显式叠加未来退市/迁移事件、历史同池共现频次（>=25%）及 fixed_20 幸存者对照，严禁当作当时点已知信息。"
        ),
        "fixed_20_universe": list(FIXED_20_UNIVERSE),
        "authorizes_orders": False,
        "live_eligible": False,
    }
    return _cache_set("pit_evolution_db", stamp, res)


def _build_evolution_from_local_json(
    paths: Mapping[str, Any],
    *,
    view_mode: str = "AS_OF",
    start_utc: str | None = None,
    end_utc: str | None = None,
    offset: int = 0,
    limit: int = 320,
) -> dict[str, Any]:
    """Fallback read-only evolution loader from local verified monthly PIT JSON (strictly < 2026-12-01)."""
    mode = "RETROSPECTIVE" if str(view_mode).upper() == "RETROSPECTIVE" else "AS_OF"
    membership_path: Path | None = paths.get("local_membership_json")
    index20_path: Path | None = paths.get("local_index20_json")
    vol_path = membership_path.with_name("monthly_quote_volume.json") if membership_path else None

    src_path = membership_path or index20_path
    if src_path is None or not src_path.is_file():
        return {
            "status": "UNAVAILABLE",
            "source_kind": "NONE",
            "view_mode": mode,
            "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
            "granularity": "NONE",
            "evidence_confidence": EvidenceConfidence.UNVERIFIABLE.value,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
            "summary": {"n_snapshots": 0},
            "snapshots": [],
            "defined_edges": [],
            "fixed_20_universe": list(FIXED_20_UNIVERSE),
            "unavailable_reason_zh": "当前宿主机未挂载 pit_um_futures_2020_202611.db 或本地月度 PIT 成员快照（可通过受控环境变量配置）。",
            "authorizes_orders": False,
            "live_eligible": False,
        }

    stamp = (_file_stamp(src_path), _file_stamp(vol_path), mode, start_utc, end_utc, offset, limit)
    cached = _cache_get("pit_evolution_local", stamp)
    if cached is not None:
        return cached

    try:
        raw = json.loads(src_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("INVALID_JSON_ROOT")
    except (OSError, ValueError) as exc:
        return {
            "status": "CORRUPTED_OR_UNSUPPORTED_SCHEMA",
            "source_kind": "LOCAL_MONTHLY_PIT_JSON",
            "view_mode": mode,
            "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
            "granularity": "NONE",
            "evidence_confidence": EvidenceConfidence.UNVERIFIABLE.value,
            "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
            "summary": {"n_snapshots": 0},
            "snapshots": [],
            "defined_edges": [],
            "fixed_20_universe": list(FIXED_20_UNIVERSE),
            "unavailable_reason_zh": f"本地月度 PIT JSON 损坏或格式不受支持（{type(exc).__name__}）。",
            "authorizes_orders": False,
            "live_eligible": False,
        }

    vol_data: dict[str, dict[str, float]] = {}
    if vol_path and vol_path.is_file():
        try:
            vd = json.loads(vol_path.read_text(encoding="utf-8"))
            if isinstance(vd, dict):
                vol_data = vd.get("months") if isinstance(vd.get("months"), dict) else vd
        except (OSError, ValueError):
            vol_data = {}

    months_map: dict[str, list[str]] = {}
    if isinstance(raw.get("members"), dict):
        for ym, syms in raw["members"].items():
            if isinstance(syms, list) and str(ym) < "2026-12":
                months_map[str(ym)] = [str(x) for x in syms]
    elif isinstance(raw.get("months"), dict):
        for ym, obj in raw["months"].items():
            if str(ym) >= "2026-12":
                continue
            if isinstance(obj, list):
                months_map[str(ym)] = [str(x) for x in obj]
            elif isinstance(obj, dict) and isinstance(obj.get("members"), list):
                months_map[str(ym)] = [str(x) for x in obj["members"]]

    fixed_set = set(FIXED_20_UNIVERSE)
    mig_map = {m.old_symbol: m for m in KNOWN_UM_MIGRATIONS}
    out_snaps: list[dict[str, Any]] = []
    prev_set: set[str] = set()
    prev_ranks: dict[str, int] = {}
    co_occurrence: dict[tuple[str, str], int] = defaultdict(int)
    distinct_syms: set[str] = set()
    delisted_syms: set[str] = set()
    overlaps: list[float] = []
    churns: list[float] = []

    for ym in sorted(months_map):
        day_str = f"{ym}-01"
        if start_utc and day_str < start_utc[:10]:
            continue
        if end_utc and day_str > end_utc[:10]:
            continue
        ts_ms = _parse_iso_date_ms(day_str)
        syms = months_map[ym]
        month_vols = vol_data.get(ym) if isinstance(vol_data.get(ym), dict) else {}
        if month_vols:
            syms_ordered = sorted(syms, key=lambda s: (-float(month_vols.get(s) or 0.0), s))
        else:
            syms_ordered = list(syms)

        cur_set = set(syms_ordered)
        distinct_syms.update(cur_set)
        entered = sorted(cur_set - prev_set) if prev_set else []
        exited = sorted(prev_set - cur_set) if prev_set else []
        if prev_set and cur_set:
            churns.append(len(entered) / len(cur_set))
        overlap = round(len(cur_set & fixed_set) / len(cur_set), 4) if cur_set else 0.0
        overlaps.append(overlap)

        members_out = []
        delisted_in_snap = 0
        for rank_idx, sym in enumerate(syms_ordered, start=1):
            mig = mig_map.get(sym)
            mig_eff_ms = _migration_effective_ms(mig.effective_month_utc) if mig else None
            split_ms = KNOWN_TICKER_REUSE_SPLITS_MS.get(sym)

            if mode == "AS_OF":
                life = "ACTIVE_AS_OF"
                mig_target = mig.new_symbol if (mig and mig_eff_ms is not None and mig_eff_ms <= ts_ms) else None
                in_f20: bool | None = None
                reuse_obs = bool(split_ms is not None and ts_ms >= split_ms)
            else:
                life = (
                    LifecycleStatus.MIGRATED_OR_REBRANDED.value
                    if mig and mig.new_symbol
                    else LifecycleStatus.DELISTED_GONE_FROM_EXCHANGEINFO.value
                    if mig
                    else LifecycleStatus.ACTIVE_TRADING.value
                )
                if life != LifecycleStatus.ACTIVE_TRADING.value:
                    delisted_in_snap += 1
                    delisted_syms.add(sym)
                mig_target = mig.new_symbol if mig else None
                in_f20 = sym in fixed_set
                reuse_obs = split_ms is not None

            pr = prev_ranks.get(sym)
            qv = float(month_vols.get(sym) or 0.0) if month_vols else None
            members_out.append({
                "symbol": sym,
                "rank": rank_idx,
                "prev_rank": pr,
                "rank_delta": (pr - rank_idx) if pr is not None else None,
                "trailing_quote_volume_usdt": round(qv, 2) if qv is not None else None,
                "age_days_as_of": None,
                "asset_class_as_of": AssetClass.CRYPTO_PERPETUAL.value,
                "lifecycle_status": life,
                "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
                "in_fixed_20": in_f20,
                "status_change": "ENTERED" if sym in entered else "RETAINED",
                "funding_archive_available": True,
                "mark_archive_available": False,
                "migration_target": mig_target,
                "ticker_reuse_observed": reuse_obs,
            })

        syms_sorted = sorted(cur_set)
        for i in range(len(syms_sorted)):
            for j in range(i + 1, len(syms_sorted)):
                co_occurrence[(syms_sorted[i], syms_sorted[j])] += 1

        out_snaps.append({
            "as_of_ts_ms": ts_ms,
            "as_of_utc": f"{day_str}T00:00:00Z",
            "date": day_str,
            "rule_fingerprint_sha256": raw.get("fingerprint") or _sha256_small_file(src_path),
            "total_alive_eligible": len(syms_ordered),
            "delisted_member_count": None if mode == "AS_OF" else delisted_in_snap,
            "overlap_with_fixed20": None if mode == "AS_OF" else overlap,
            "entered": entered,
            "exited": exited,
            "retained_count": len(cur_set & prev_set) if prev_set else len(cur_set),
            "members": members_out,
        })
        prev_set = cur_set
        prev_ranks = {sym: idx for idx, sym in enumerate(syms_ordered, start=1)}

    total_snaps = len(out_snaps)
    paged_snaps = out_snaps[offset : offset + limit]
    last_ts_ms = paged_snaps[-1]["as_of_ts_ms"] if paged_snaps else 0

    edges: list[dict[str, Any]] = []
    if mode == "RETROSPECTIVE":
        min_co = max(2, int(total_snaps * 0.30))
        for (a, b), cnt in sorted(co_occurrence.items(), key=lambda kv: -kv[1])[:100]:
            if cnt >= min_co:
                edges.append({
                    "source": a,
                    "target": b,
                    "relation_type": "CO_MEMBERSHIP_FREQ",
                    "co_periods": cnt,
                    "co_ratio": round(cnt / max(1, total_snaps), 4),
                })
    for m in KNOWN_UM_MIGRATIONS:
        eff_ms = _migration_effective_ms(m.effective_month_utc)
        if mode == "AS_OF" and (eff_ms is None or eff_ms > last_ts_ms):
            continue
        if m.new_symbol and (m.old_symbol in distinct_syms or m.new_symbol in distinct_syms):
            edges.append({
                "source": m.old_symbol,
                "target": m.new_symbol,
                "relation_type": f"MIGRATION_{m.migration_type}",
                "effective_month_utc": m.effective_month_utc,
                "effective_ts_ms": eff_ms,
            })

    res = {
        "status": "LOCAL_MONTHLY_PIT_JSON",
        "source_kind": "LOCAL_MONTHLY_PIT_JSON",
        "view_mode": mode,
        "full_snapshot_verification_status": "FULL_SNAPSHOT_NOT_VERIFIED",
        "source_file": src_path.name,
        "granularity": "MONTHLY_UTC",
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "dataset_manifest_sha256": _sha256_small_file(src_path),
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "pagination": {"offset": offset, "limit": limit, "total_snapshots": total_snaps, "returned": len(paged_snaps)},
        "summary": {
            "n_snapshots": total_snaps,
            "first_as_of_utc": out_snaps[0]["as_of_utc"] if out_snaps else None,
            "last_as_of_utc": out_snaps[-1]["as_of_utc"] if out_snaps else None,
            "distinct_symbols_ever_selected": len(distinct_syms),
            "delisted_symbols_ever_selected": [] if mode == "AS_OF" else sorted(delisted_syms),
            "delisted_symbol_count": None if mode == "AS_OF" else len(delisted_syms),
            "mean_rebalance_turnover_ratio": round(sum(churns) / len(churns), 4) if churns else 0.0,
            "mean_overlap_with_static_pool": None if mode == "AS_OF" else (round(sum(overlaps) / len(overlaps), 4) if overlaps else None),
            "min_overlap_with_static_pool": None if mode == "AS_OF" else (round(min(overlaps), 4) if overlaps else None),
            "max_overlap_with_static_pool": None if mode == "AS_OF" else (round(max(overlaps), 4) if overlaps else None),
        },
        "snapshots": paged_snaps,
        "defined_edges": edges,
        "edge_semantics_zh": (
            "本机月度 PIT 降级源（FULL_SNAPSHOT_NOT_VERIFIED）· 严格因果 AS_OF 模式：不泄漏未来退市、迁移或 fixed_20 幸存者标签。"
            if mode == "AS_OF"
            else "本机月度 PIT 降级源（FULL_SNAPSHOT_NOT_VERIFIED）· 事后复盘 RETROSPECTIVE 模式：叠加后续迁移与 fixed_20 幸存者对照。"
        ),
        "fixed_20_universe": list(FIXED_20_UNIVERSE),
        "authorizes_orders": False,
        "live_eligible": False,
    }
    return _cache_set("pit_evolution_local", stamp, res)


def get_pit_evolution(
    data_dir: Path,
    root: Path = REPO_ROOT,
    *,
    top_n: int = 20,
    asset_class: str = "CRYPTO_PERPETUAL",
    view_mode: str = "AS_OF",
    start_utc: str | None = None,
    end_utc: str | None = None,
    offset: int = 0,
    limit: int = 320,
) -> dict[str, Any]:
    paths = resolve_pit_paths(data_dir, root)
    if paths["pit_um_db"] is not None:
        return _build_evolution_from_pit_db(
            paths["pit_um_db"],
            top_n=top_n,
            asset_class_filter=asset_class,
            view_mode=view_mode,
            start_utc=start_utc,
            end_utc=end_utc,
            offset=offset,
            limit=limit,
        )
    return _build_evolution_from_local_json(
        paths,
        view_mode=view_mode,
        start_utc=start_utc,
        end_utc=end_utc,
        offset=offset,
        limit=limit,
    )


def get_pit_lifecycle(
    data_dir: Path,
    root: Path = REPO_ROOT,
    *,
    status_filter: str | None = None,
    asset_class_filter: str | None = None,
    limit: int = 120,
) -> dict[str, Any]:
    """Return contract lifecycle map, 5-level confidence breakdown, migrations, ticker reuses, and archive gaps."""
    paths = resolve_pit_paths(data_dir, root)
    contracts: list[dict[str, Any]] = []
    source_kind = "ARCHIVE_STATIC_REGISTRY"
    lifecycle_counts: dict[str, int] = defaultdict(int)
    confidence_counts: dict[str, int] = defaultdict(int)
    asset_class_counts: dict[str, int] = defaultdict(int)

    if paths["pit_um_db"] is not None:
        try:
            with _DB_CONCURRENCY_SEM:
                source_kind = "PIT_UM_SQLITE"
                engine = PitUmUniverseEngine(paths["pit_um_db"], enforce_holdout_cutoff=True)
                rows_pit = engine.list_contracts(only_usdt_perpetual=True)
        except (sqlite3.DatabaseError, OSError):
            source_kind = "CORRUPTED_OR_UNSUPPORTED_SCHEMA"
            rows_pit = []
        for row in rows_pit:
            st = str(row.get("lifecycle_status") or "UNKNOWN")
            cf = str(row.get("evidence_confidence") or EvidenceConfidence.UNVERIFIABLE.value)
            ac = str(row.get("asset_class") or AssetClass.CRYPTO_PERPETUAL.value)
            lifecycle_counts[st] += 1
            confidence_counts[cf] += 1
            asset_class_counts[ac] += 1
            if status_filter and st != status_filter:
                continue
            if asset_class_filter and ac != asset_class_filter:
                continue
            contracts.append({
                "symbol": row["symbol"],
                "asset_class": ac,
                "lifecycle_status": st,
                "evidence_confidence": cf,
                "first_archive_utc": (
                    datetime.fromtimestamp(int(row["first_archive_ts_ms"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
                    if row.get("first_archive_ts_ms")
                    else None
                ),
                "last_archive_utc": (
                    datetime.fromtimestamp(int(row["last_archive_ts_ms"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
                    if row.get("last_archive_ts_ms")
                    else None
                ),
                "migration_target": row.get("migration_target"),
                "ticker_reuse_split_ts_ms": row.get("ticker_reuse_split_ts_ms"),
                "funding_archive_months": row.get("funding_archive_months"),
                "mark_archive_months": row.get("mark_archive_months"),
            })
    elif paths["local_perp_daily_db"] is not None:
        source_kind = "LOCAL_PERP_DAILY_DB_RO"
        stamp = (_file_stamp(paths["local_perp_daily_db"]), status_filter, asset_class_filter, limit)
        cached = _cache_get("pit_lifecycle_local_db", stamp)
        if cached is not None:
            return cached
        mig_map = {m.old_symbol: m for m in KNOWN_UM_MIGRATIONS}
        with _open_ro_sqlite(paths["local_perp_daily_db"]) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "daily_bars" in tables:
                ct_map: dict[str, str] = {}
                if "contract_types" in tables:
                    for r in conn.execute("SELECT symbol, contract_type FROM contract_types").fetchall():
                        ct_map[str(r[0])] = str(r[1] or "")
                rows = conn.execute(
                    """
                    SELECT symbol, MIN(open_time) AS first_ts, MAX(open_time) AS last_ts, COUNT(*) AS bar_cnt
                    FROM daily_bars
                    WHERE open_time < ?
                    GROUP BY symbol
                    ORDER BY symbol
                    """,
                    (HOLDOUT_CUTOFF_MS,),
                ).fetchall()
                recent_cutoff = HOLDOUT_CUTOFF_MS - 14 * 86_400_000
                for r in rows:
                    sym = str(r["symbol"])
                    first_ms = int(r["first_ts"])
                    last_ms = int(r["last_ts"])
                    ct = ct_map.get(sym, "")
                    if sym in KNOWN_CRYPTO_INDEX_SYMBOLS:
                        ac = AssetClass.CRYPTO_INDEX_PERP.value
                    elif "TRADIFI" in ct.upper():
                        ac = AssetClass.TRADFI_EQUITY_PERP.value
                    else:
                        ac = AssetClass.CRYPTO_PERPETUAL.value
                    mig = mig_map.get(sym)
                    if mig and mig.new_symbol:
                        st = LifecycleStatus.MIGRATED_OR_REBRANDED.value
                    elif mig or last_ms < recent_cutoff:
                        st = LifecycleStatus.DELISTED_IN_EXCHANGEINFO.value
                    else:
                        st = LifecycleStatus.ACTIVE_TRADING.value
                    cf = EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value
                    lifecycle_counts[st] += 1
                    confidence_counts[cf] += 1
                    asset_class_counts[ac] += 1
                    if status_filter and st != status_filter:
                        continue
                    if asset_class_filter and ac != asset_class_filter:
                        continue
                    contracts.append({
                        "symbol": sym,
                        "asset_class": ac,
                        "lifecycle_status": st,
                        "evidence_confidence": cf,
                        "first_archive_utc": datetime.fromtimestamp(first_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
                        "last_archive_utc": datetime.fromtimestamp(last_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
                        "bars_observed": int(r["bar_cnt"]),
                        "migration_target": mig.new_symbol if mig else None,
                        "ticker_reuse_split_ts_ms": KNOWN_TICKER_REUSE_SPLITS_MS.get(sym),
                    })
    else:
        for m in KNOWN_UM_MIGRATIONS:
            st = (
                LifecycleStatus.MIGRATED_OR_REBRANDED.value
                if m.new_symbol
                else LifecycleStatus.DELISTED_GONE_FROM_EXCHANGEINFO.value
            )
            lifecycle_counts[st] += 1
            confidence_counts[m.confidence] += 1
            asset_class_counts[AssetClass.CRYPTO_PERPETUAL.value] += 1
            contracts.append({
                "symbol": m.old_symbol,
                "asset_class": AssetClass.CRYPTO_PERPETUAL.value,
                "lifecycle_status": st,
                "evidence_confidence": m.confidence,
                "first_archive_utc": None,
                "last_archive_utc": m.effective_month_utc,
                "migration_target": m.new_symbol,
                "note": m.note,
            })

    # Prioritize delisted/migrated/reused contracts first if unfiltered so user immediately sees lifecycle diversity
    if not status_filter:
        contracts.sort(
            key=lambda c: (
                0 if c["lifecycle_status"] != LifecycleStatus.ACTIVE_TRADING.value else 1,
                c["symbol"],
            )
        )

    res = {
        "schema_version": "sigforge_pit_lifecycle/1",
        "source_kind": source_kind,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "confidence_taxonomy": [c.value for c in EvidenceConfidence],
        "lifecycle_counts": dict(lifecycle_counts),
        "confidence_counts": dict(confidence_counts),
        "asset_class_counts": dict(asset_class_counts),
        "total_contracts_matched": len(contracts),
        "contracts": contracts[: max(1, min(limit, 500))],
        "migrations": [
            {
                "old_symbol": m.old_symbol,
                "new_symbol": m.new_symbol,
                "migration_type": m.migration_type,
                "effective_month_utc": m.effective_month_utc,
                "note": m.note,
                "confidence": m.confidence,
            }
            for m in KNOWN_UM_MIGRATIONS
        ],
        "ticker_reuse_splits": KNOWN_TICKER_REUSE_RECORDS,
        "archive_gaps_vs_delistings": KNOWN_ARCHIVE_GAPS,
        "authorizes_orders": False,
        "live_eligible": False,
    }
    if source_kind == "LOCAL_PERP_DAILY_DB_RO":
        return _cache_set("pit_lifecycle_local_db", stamp, res)
    return res


def get_pit_quality_matrix(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Return data quality & evidence coverage matrix (with drill-down records and L2 != L3 separation)."""
    paths = resolve_pit_paths(data_dir, root)
    cells: list[dict[str, Any]] = []
    mark_tier_summary: dict[str, Any] = {
        "source": "PHASE3_CLOSURE_ARCHIVE_BASELINE",
        "total_events": 500_848,
        "observed_settlement_mark": 25_527,
        "mark_kline_1h_causal_proxy": 472_422,
        "unresolved": 2_899,
        "observed_pct": 5.10,
        "causal_proxy_pct": 94.32,
        "unresolved_pct": 0.58,
    }

    # If the actual 267-symbol PIT snapshot is mounted on this host, read exact live SQLite counts (mode=ro)
    snap_dir = paths["pit_snapshot_dir"]
    if snap_dir and (snap_dir / "pit_crypto_funding_mark.db").is_file():
        f_db = snap_dir / "pit_crypto_funding_mark.db"
        stamp = (_file_stamp(f_db),)
        cached = _cache_get("pit_quality_snap", stamp)
        if cached is not None:
            return cached
        with _open_ro_sqlite(f_db) as conn:
            rows = conn.execute(
                "SELECT mark_price_source, COUNT(*) AS cnt FROM funding_events WHERE funding_time_ms < ? GROUP BY mark_price_source",
                (HOLDOUT_CUTOFF_MS,),
            ).fetchall()
            counts = {str(r["mark_price_source"] or "UNRESOLVED"): int(r["cnt"]) for r in rows}
            tot = sum(counts.values())
            obs = counts.get("OBSERVED_SETTLEMENT_MARK", 0)
            prx = counts.get("MARK_KLINE_1H_CAUSAL_PROXY", 0)
            unr = counts.get("UNRESOLVED", 0)
            mark_tier_summary = {
                "source": "LIVE_HOST_PIT_CRYPTO_SNAPSHOT_RO",
                "total_events": tot,
                "observed_settlement_mark": obs,
                "mark_kline_1h_causal_proxy": prx,
                "unresolved": unr,
                "observed_pct": round(100.0 * obs / tot, 2) if tot else 0.0,
                "causal_proxy_pct": round(100.0 * prx / tot, 2) if tot else 0.0,
                "unresolved_pct": round(100.0 * unr / tot, 2) if tot else 0.0,
            }

    # Local derivatives.db + perp_daily.db symbol-level coverage (read-only) for Fixed-20 + key delisted benchmarks
    probe_symbols = list(FIXED_20_UNIVERSE) + ["LUNAUSDT", "FTTUSDT", "MATICUSDT", "FTMUSDT", "EOSUSDT", "ANTUSDT"]
    daily_counts: dict[str, tuple[int, str, str]] = {}
    funding_counts: dict[str, int] = {}

    if paths["local_perp_daily_db"] is not None:
        try:
            with _DB_CONCURRENCY_SEM, _open_ro_sqlite(paths["local_perp_daily_db"]) as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if "daily_bars" in tables:
                    placeholders = ",".join("?" for _ in probe_symbols)
                    rows = conn.execute(
                        f"""
                        SELECT symbol, COUNT(*) AS cnt, MIN(open_time) AS mn, MAX(open_time) AS mx
                        FROM daily_bars
                        WHERE symbol IN ({placeholders}) AND open_time < ?
                        GROUP BY symbol
                        """,
                        (*probe_symbols, HOLDOUT_CUTOFF_MS),
                    ).fetchall()
                    for r in rows:
                        daily_counts[str(r["symbol"])] = (
                            int(r["cnt"]),
                            datetime.fromtimestamp(int(r["mn"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
                            datetime.fromtimestamp(int(r["mx"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
                        )
        except (sqlite3.DatabaseError, OSError):
            daily_counts = {}

    if paths["local_deriv_db"] is not None:
        try:
            with _DB_CONCURRENCY_SEM, _open_ro_sqlite(paths["local_deriv_db"]) as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if "funding_rates" in tables:
                    placeholders = ",".join("?" for _ in probe_symbols)
                    rows = conn.execute(
                        f"""
                        SELECT symbol, COUNT(*) AS cnt
                        FROM funding_rates
                        WHERE symbol IN ({placeholders}) AND funding_time < ?
                        GROUP BY symbol
                        """,
                        (*probe_symbols, HOLDOUT_CUTOFF_MS),
                    ).fetchall()
                    for r in rows:
                        funding_counts[str(r["symbol"])] = int(r["cnt"])
        except (sqlite3.DatabaseError, OSError):
            funding_counts = {}

    gap_by_sym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in KNOWN_ARCHIVE_GAPS:
        for s in g["symbols"]:
            gap_by_sym[s].append(g)

    for sym in probe_symbols:
        dc = daily_counts.get(sym)
        fc = funding_counts.get(sym, 0)
        gaps = gap_by_sym.get(sym, [])
        kline_status = "COVERED" if dc and dc[0] >= 180 else ("PARTIAL" if dc else "NOT_ON_LOCAL_DB")
        funding_status = "COVERED" if fc >= 300 else ("PARTIAL" if fc > 0 else "NOT_ON_LOCAL_DB")
        cells.append({
            "symbol": sym,
            "in_fixed_20": sym in FIXED_20_UNIVERSE,
            "daily_bars_count": dc[0] if dc else None,
            "first_day_utc": dc[1] if dc else None,
            "last_day_utc": dc[2] if dc else None,
            "funding_events_count": fc if paths["local_deriv_db"] else None,
            "kline_coverage_status": kline_status,
            "funding_coverage_status": funding_status,
            "mark_price_tier": "3_TIER_SEPARATED" if sym in FIXED_20_UNIVERSE else "ARCHIVE_PROXY_OR_MISSING",
            "l3_exchange_rules_status": "MISSING_HISTORICAL_L3_EVIDENCE",
            "archive_gap_count": len(gaps),
            "drilldown_records": gaps,
        })

    # Phase 3 309-week audit metrics (strictly attributed to sealed closure report)
    phase3_slot_audit = {
        "total_weeks": 309,
        "total_member_slots": 6_180,
        "t_dec_closed_bar_slots": 6_172,
        "t_dec_coverage_pct": 99.87,
        "f3_336h_warmup_slots": 6_139,
        "f3_336h_warmup_pct": 99.34,
        "holding_week_observed_funding_slots": 6_164,
        "holding_week_observed_funding_pct": 99.74,
        "missing_funding_member_weeks": 16,
        "unresolved_mark_events": 2_899,
        "short_archive_gap_slots_2022_04": 8,
        "true_intraperiod_delistings": 1,
        "holdout_boundary_slots": 20,
        "evidence_confidence": EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
        "source_report": "docs/research/2026-12-26-phase3-pit-snapshot-and-readiness-report.md",
    }

    res = {
        "schema_version": "sigforge_pit_quality_matrix/1",
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "mark_tier_summary": mark_tier_summary,
        "phase3_slot_audit": phase3_slot_audit,
        "version_index": PIT_VERSION_INDEX,
        "known_gaps": KNOWN_ARCHIVE_GAPS,
        "symbol_matrix": cells,
        "governance_guards": {
            "market_coverage_equals_economic_completeness": False,
            "l2_data_ready_equals_l3_replay_eligible": False,
            "l3_bindings_signed": 0,
            "l3_bindings_total": 17,
            "statement_zh": "行情与资金费覆盖率不等同于经济执行完整性；L2 无幸存者偏差数据就绪绝不等同于 L3 正式回放或实盘资格（L3 仍缺 17 项历史规则/分档/公告证据绑定）。",
        },
        "authorizes_orders": False,
        "live_eligible": False,
    }
    if snap_dir and (snap_dir / "pit_crypto_funding_mark.db").is_file():
        return _cache_set("pit_quality_snap", (_file_stamp(snap_dir / "pit_crypto_funding_mark.db"),), res)
    return res


# ---------------------------------------------------------------------------
# Phase 4: Research Evidence & Experiment Lineage Observatory (Read-Only)
# ---------------------------------------------------------------------------

# Authoritative archived CS-MAPT 15-trial lineage records (strictly from docs/research/2026-12-26-*.md)
ARCHIVED_CAMPAIGN_LINEAGE: list[dict[str, Any]] = [
    {
        "record_id": "L1-20261221-01",
        "parent_id": "HYP-CS-MAPT-FACTOR-L1",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L1",
        "universe": "fixed_20 (multiscale_hourly/4)",
        "window": "2025-10-27 .. 2026-09-26 (328d)",
        "trials": 8,
        "verdict": "STATISTICALLY_INSUFFICIENT",
        "headline": "0/8 passed BY-FDR <= 0.10 (F1/F7 q=0.527, collinear VIF 11.38/13.14)",
        "spec_sha256": "54870dde9ce444934ab926f25c0a87addc274e86b0f3ad54293c90546ef487cd",
        "evidence_ref": "docs/ROADMAP.md#L1-20261221-01",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "EV-20261221-01",
        "parent_id": "HYP-EVT-TAIL-RISK",
        "strategy_id": "CS-MAPT-EVT",
        "tier": "L1_RISK_CALIBRATION",
        "universe": "fixed_20 (1h EWMA-EVT-GPD)",
        "window": "4,995h OOS",
        "trials": 3,
        "verdict": "POSITIVE_SIGNAL_CANDIDATE",
        "headline": "1h FZ0 beats R02 20/20 (p<=8.3e-7); >=24h short FHS degrades",
        "spec_sha256": "39512f1dda4c8e4f68c73f895cbf7cf7e1d61fa7059ce163acbe6df013e62d72",
        "evidence_ref": "docs/governance/cs_mapt_evt_risk_owner.json",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MI-20261225-02",
        "parent_id": "HYP-INTRA-STRUCTURE",
        "strategy_id": "CS-MAPT-INTRA",
        "tier": "L2",
        "universe": "fixed_20 (v2_mtm_gap_fix)",
        "window": "2025-10-27 .. 2026-09-26",
        "trials": 1,
        "verdict": "FALSIFIED_OR_PAUSED",
        "headline": "Hit 6% HARD_STOP in 5.47d (-3.97%, gross -50.80 USD); STRUCTURE branch soft-stopped",
        "spec_sha256": "ed1cf7eb",
        "evidence_ref": "docs/research/2026-12-26-batch1-real-l2-results-and-attribution.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-02",
        "parent_id": "HYP-CS-MOMENTUM-L2",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (40w BASE)",
        "window": "2025-12-26 .. 2026-09-26",
        "trials": 1,
        "verdict": "FALSIFIED_SPECIFIC_HYPOTHESIS",
        "headline": "F1-only (-2.58%, SR -0.161, DSR 0.075); falsified 'F6 is pure drag'",
        "spec_sha256": "6b87154f",
        "evidence_ref": "docs/research/2026-12-26-batch1-real-l2-results-and-attribution.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-03",
        "parent_id": "MC-20261225-02",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (40w BASE · 0.20/0.35)",
        "window": "2025-12-26 .. 2026-09-26",
        "trials": 1,
        "verdict": "STATISTICALLY_INSUFFICIENT",
        "headline": "H2-CS-BAND +9.00%, SR +0.739, DSR(N=6)=0.245, single-coin concentration",
        "spec_sha256": "5876e696",
        "evidence_ref": "docs/research/2026-12-26-batch1-real-l2-results-and-attribution.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-05",
        "parent_id": "MC-20261225-03",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (40w BASE · F6-only)",
        "window": "2025-12-26 .. 2026-09-26",
        "trials": 1,
        "verdict": "POSITIVE_INDICATION_INSUFFICIENT",
        "headline": "F6-only +21.67%, SR +1.304, MaxDD 10.78%, DSR(N=9)=0.343 < 0.95",
        "spec_sha256": "c1cf19bc",
        "evidence_ref": "docs/research/2026-12-26-batch2-cs-ablation-and-2x2-analysis.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-09",
        "parent_id": "MC-20261225-05",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (40w BASE · F3-only)",
        "window": "2025-12-26 .. 2026-09-26",
        "trials": 1,
        "verdict": "POSITIVE_INDICATION_INSUFFICIENT",
        "headline": "F3 pure 14d +30.39%, SR +1.658, MaxDD 9.39%, DSR(N=12)=0.411 < 0.95",
        "spec_sha256": "f75bfc93",
        "evidence_ref": "docs/research/2026-12-26-batch3-cost-stress-and-f3-f6-ablation.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-10",
        "parent_id": "MC-20261225-09",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (5.74y 291w · DD15)",
        "window": "2021-01-04 .. 2026-09-26",
        "trials": 1,
        "verdict": "FALSIFIED_SPECIFIC_HYPOTHESIS",
        "headline": "15% permanent HARD_STOP hit in 28d (-15.21%, active 1.38%); falsified 1x unscaled F3 + DD15",
        "spec_sha256": "b03952cb",
        "evidence_ref": "docs/research/2026-12-26-multiyear-f3-cross-regime-results.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
    {
        "record_id": "MC-20261225-11",
        "parent_id": "MC-20261225-09",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (5.74y 291w · DD35 BASE)",
        "window": "2021-01-04 .. 2026-09-26",
        "trials": 1,
        "verdict": "FROZEN_AT_15_TRIALS",
        "headline": "+214.58% (CAGR +22.87%, SR 0.981, Sortino 1.827, MaxDD 17.51%); DSR(N=15)=0.045/0.712/0.851 < 0.95 -> FROZEN",
        "spec_sha256": "c68e9efc",
        "evidence_ref": "docs/research/2026-12-26-multiyear-f3-cross-regime-results.md",
        "data_origin": "ARCHIVED_EVIDENCE",
        "metrics_detail": {
            "total_return_pct": 214.58,
            "cagr_pct": 22.87,
            "sharpe": 0.981,
            "sortino": 1.827,
            "max_drawdown_pct": 17.51,
            "hac_ci_95": [0.172, 1.784],
            "dsr_strict_emp_var": 0.045,
            "dsr_null_var": 0.712,
            "dsr_neff_6": 0.851,
            "cumulative_trials": 15,
            "soft_derisk_weeks": 139,
            "total_weeks": 291,
            "longest_underwater_weeks": 102,
            "regime_sharpe": {"TREND_BULL": 1.83, "RANGE_CHOP": 0.78, "TREND_BEAR": -0.61},
            "yearly_positive_count": "5 / 6 (only 2023 negative: -8.07%)",
        },
    },
    {
        "record_id": "MC-20261225-12",
        "parent_id": "MC-20261225-11",
        "strategy_id": "CS-MAPT-CS",
        "tier": "L2",
        "universe": "fixed_20 (5.74y 291w · DD35 HIGH 10+7 bps)",
        "window": "2021-01-04 .. 2026-09-26",
        "trials": 1,
        "verdict": "FROZEN_AT_15_TRIALS",
        "headline": "2x cost stress +200.72% (SR 0.966, MaxDD 18.33%); resilient to cost but DSR < 0.95 & fixed_20 survivorship",
        "spec_sha256": "bdbd89dd",
        "evidence_ref": "docs/research/2026-12-26-multiyear-f3-cross-regime-results.md",
        "data_origin": "ARCHIVED_EVIDENCE",
    },
]

HYPOTHESIS_EVIDENCE_MAP: list[dict[str, Any]] = [
    {
        "id": "HYP-CS-F3-MULTIYEAR",
        "title_zh": "F3 纯 14d 截面动量（DD35，fixed_20）",
        "title_en": "F3 Pure 14d Cross-Sectional Momentum (DD35, fixed_20)",
        "status": "FROZEN",
        "status_zh": "额度已冻结（正向探索储备，统计资格不足）",
        "evidence": "291w +214.58% / SR 0.981 / 2x 成本 +200.72%；但 DSR(N=15) 全口径 < 0.95 且 fixed_20 存幸存者偏差。",
        "linked_runs": ["MC-20261225-09", "MC-20261225-11", "MC-20261225-12"],
    },
    {
        "id": "HYP-CS-DD15-HARDSTOP",
        "title_zh": "未缩放 1× F3 + 15% 永久熔断生存能力",
        "title_en": "Unscaled 1x F3 + 15% Permanent Hard-Stop Viability",
        "status": "FALSIFIED",
        "status_zh": "特定假设已证伪",
        "evidence": "MC-20261225-10 仅 28 天触发 15% 永久停仓（活跃率 1.38%）。",
        "linked_runs": ["MC-20261225-10"],
    },
    {
        "id": "HYP-EVT-1H-TAIL",
        "title_zh": "1h 方向性 EWMA-EVT-GPD 尾部风险校准",
        "title_en": "1h Directional EWMA-EVT-GPD Tail Risk Calibration",
        "status": "POSITIVE_INDICATION",
        "status_zh": "存在正向迹象（仅 1h/4h/12h；>=24h 空头退化）",
        "evidence": "EV-20261221-01：4/4 组 20/20 优于 R02（p<=8.3e-7）；仅保留为风险研究候选，不授权实盘。",
        "linked_runs": ["EV-20261221-01"],
    },
    {
        "id": "HYP-CS-L1-MULTISCALE",
        "title_zh": "归档 multiscale_hourly/4 八因子 L1 截面显著性",
        "title_en": "Archived multiscale_hourly/4 8-Factor L1 Significance",
        "status": "STATISTICALLY_INSUFFICIENT",
        "status_zh": "统计资格不足（0/8 BY-FDR）",
        "evidence": "L1-20261221-01 328 决策日 0/8 通过 BY-FDR <= 0.10；与当前 cs_mapt_cs_runner 口径严格隔离。",
        "linked_runs": ["L1-20261221-01"],
    },
    {
        "id": "HYP-INTRA-STRUCTURE",
        "title_zh": "日内 4h/1h/15m 结构择时 (CS-MAPT-INTRA STRUCTURE)",
        "title_en": "Intraday Structure Timing (CS-MAPT-INTRA STRUCTURE)",
        "status": "PAUSED",
        "status_zh": "暂停（软停止）",
        "evidence": "MI-20261225-02 5.47 天触发 6% 熔断，价格毛损益 -50.80 USD，暂停主动开发。",
        "linked_runs": ["MI-20261225-02"],
    },
    {
        "id": "HYP-PIT-267-BASE",
        "title_zh": "纯 Crypto 267 币 PIT 无幸存者偏差回测底座",
        "title_en": "Pure-Crypto 267-Symbol PIT Survivorship-Free Engine",
        "status": "ENGINEERING_READY",
        "status_zh": "工程就绪（待新协议授权与接线）",
        "evidence": "PitUmUniverseEngine 与 v1.3 引擎原语及云端 267 币快照就绪；工作台调用链未开放且 15/30 维持硬冻结。",
        "linked_runs": [],
    },
    {
        "id": "HYP-CONST-05X-LEVERAGE",
        "title_zh": "0.5× 恒定低杠杆 / 外生熊市减仓假设",
        "title_en": "0.5x Constant Low Leverage / Exogenous Bear Scaling",
        "status": "UNVERIFIED",
        "status_zh": "尚未验证（待独立受控对照）",
        "evidence": "严禁将 MC-11 SOFT_DERISK 半仓阶段条件 Sharpe (1.89) 视作恒定低杠杆已获证明。",
        "linked_runs": [],
    },
    {
        "id": "HYP-CS-MAPT-L3-FORMAL",
        "title_zh": "L3 正式交易所历史回放资格",
        "title_en": "L3 Formal Exchange Replay Qualification",
        "status": "EXTERNAL_EVIDENCE_BLOCKED",
        "status_zh": "外部证据阻塞（0/17 绑定，缺 11 项外部规则/费率/保证金档案）",
        "evidence": "公开免费存档已穷举，缺乏历史逐日交易规则、分档保证金与官方接收时钟。",
        "linked_runs": [],
    },
    {
        "id": "HYP-CS-F4-SECTOR",
        "title_zh": "F4 板块中性动量因子",
        "title_en": "F4 Sector-Neutral Momentum Factor",
        "status": "EXTERNAL_EVIDENCE_BLOCKED",
        "status_zh": "外部证据阻塞（缺 PIT 板块分类表）",
        "evidence": "永久阻塞于缺失带生效与可见时间戳的历史板块分类快照。",
        "linked_runs": [],
    },
]


def get_research_evidence_observatory(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Read-only experiment lineage network, 9-state hypothesis map, and replayable persisted runs."""
    grant = wb_auth.inspect_workbench_grant(data_dir, root)
    live_runs = wb_svc.list_workbench_runs(data_dir, limit=100)

    # Load replayable persisted equity/trade artifacts from local data_dir (workbench + incubation) without re-running
    replayable_runs: list[dict[str, Any]] = []
    for r in live_runs:
        if r.get("state") == "DONE":
            try:
                det = wb_svc.get_workbench_run_detail(data_dir, r["kind"], r["record_id"])
                res = det.get("result") or {}
                eq = res.get("equity_curve") or []
                if eq:
                    replayable_runs.append({
                        "id": det["record_id"],
                        "label": f"{det.get('name') or det['record_id']} ({det['strategy_id']})",
                        "source_type": "WORKBENCH_PERSISTED_RESULT",
                        "strategy_id": det["strategy_id"],
                        "mode": det.get("mode"),
                        "data_origin": det.get("data_origin"),
                        "spec_sha256": det.get("spec_sha256"),
                        "summary": res.get("summary") or {},
                        "metrics_v2": det.get("metrics_v2"),
                        "points_count": len(eq),
                        "equity_curve": eq[:400],
                        "trades_sample": list(res.get("trades") or [])[:120],
                        "protocol_disclosures": [
                            "HISTORICAL REPLAY ONLY — never live account or live market",
                            "Bar-level value area / intra-bar tick path unavailable if not saved by protocol",
                        ],
                    })
            except Exception:
                continue

    # Also expose verified local incubation historical records (read-only) for replay when no workbench runs exist locally
    inc_dir = data_dir / "research" / "incubation"
    if inc_dir.is_dir():
        for fname, label, strat in (
            ("s2-tsmom-vt-1w_evidence.json", "S2-TSMOM-VT-1W (Incubation Historical Evidence)", "S2-TSMOM-VT-1W"),
            ("s2-tsmom-1w_evidence.json", "S2-TSMOM-1W (Historical Evidence)", "S2-TSMOM-1W"),
            ("s3-fundcarry-1w_holdout.json", "S3-FUNDCARRY-1W (Holdout Historical Reference)", "S3-FUNDCARRY-1W"),
        ):
            fpath = inc_dir / fname
            if not fpath.is_file():
                continue
            try:
                doc = json.loads(fpath.read_text(encoding="utf-8"))
                weeks = doc.get("weeks") or (doc.get("ledger") or {}).get("weeks") or []
                if not isinstance(weeks, list) or not weeks:
                    # Try extracting from chosen trial / first trial
                    trials = doc.get("trials") or []
                    if isinstance(trials, list) and trials and isinstance(trials[0], dict):
                        weeks = trials[0].get("weeks") or []
                pts = []
                eq_val = 100_000.0
                peak = eq_val
                for idx, w in enumerate(weeks):
                    if not isinstance(w, dict):
                        continue
                    ret = w.get("net_return")
                    if ret is None:
                        ret = w.get("return")
                    if ret is None:
                        ret = w.get("portfolio_return")
                    if not isinstance(ret, (int, float)) or not math.isfinite(float(ret)):
                        continue
                    week_str = str(w.get("week") or w.get("week_start") or w.get("date") or f"W{idx+1}")
                    if week_str >= "2026-12-01":
                        continue
                    eq_val *= 1.0 + float(ret)
                    peak = max(peak, eq_val)
                    dd = (peak - eq_val) / peak if peak > 0 else 0.0
                    pts.append({
                        "date": week_str[:10],
                        "equity": round(eq_val, 2),
                        "drawdown": round(dd, 5),
                        "period_return": round(float(ret), 6),
                        "gross_exposure": w.get("gross_exposure") if isinstance(w.get("gross_exposure"), (int, float)) else None,
                        "turnover": w.get("turnover") if isinstance(w.get("turnover"), (int, float)) else None,
                        "funding_return": w.get("funding_return") if isinstance(w.get("funding_return"), (int, float)) else None,
                        "cost_return": w.get("cost_return") if isinstance(w.get("cost_return"), (int, float)) else None,
                    })
                if len(pts) >= 4:
                    replayable_runs.append({
                        "id": f"HIST-{fname.split('_')[0].upper()}",
                        "label": label,
                        "source_type": "INCUBATION_ARCHIVE_JSON",
                        "strategy_id": strat,
                        "mode": "HISTORICAL_ARCHIVE_READONLY",
                        "data_origin": "ARCHIVED_EVIDENCE",
                        "spec_sha256": doc.get("spec_sha256"),
                        "summary": doc.get("summary") or {},
                        "points_count": len(pts),
                        "equity_curve": pts,
                        "trades_sample": [],
                        "protocol_disclosures": [
                            "HISTORICAL REPLAY (Read-Only Incubation Research Evidence, strictly < 2026-12-01 UTC)",
                            "Per-bar holdings path & intra-week fills are not persisted in weekly summary archive — displayed as unavailable",
                        ],
                    })
            except (OSError, ValueError, TypeError):
                continue

    return {
        "schema_version": "sigforge_research_evidence_observatory/1",
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "authorization": grant,
        "archived_campaign_lineage": ARCHIVED_CAMPAIGN_LINEAGE,
        "live_workbench_runs": live_runs,
        "hypothesis_evidence_map": HYPOTHESIS_EVIDENCE_MAP,
        "replayable_runs": replayable_runs,
        "contract_isolation_rules_zh": [
            "固定资产池 (fixed_20) 与 PIT 动态池、不同样本窗口、不同因子版本 (multiscale_hourly/4 vs cs_mapt_cs_runner/v1)、不同成本合同禁止生成误导性统一收益排名。",
            "正收益、正 Sharpe 或单一置信区间不等同于显著 Alpha；须经累计试次 DSR >= 0.95、HAC 有效样本量与外生体制检验。",
            "会计分摊的因子毛损益不可解释为独立因果 Alpha 贡献。",
        ],
        "authorizes_orders": False,
        "live_eligible": False,
    }


# ---------------------------------------------------------------------------
# Phase 5: Portfolio Risk & Market Regime Observatory (Zero-Trial Read-Only)
# ---------------------------------------------------------------------------

def get_portfolio_risk_observatory(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Read-only portfolio risk, regime attribution, multi-strategy correlation, and EVT calibration view."""
    grant = wb_auth.inspect_workbench_grant(data_dir, root)

    # 1) Authoritative archived cross-strategy correlation & tail co-occurrence matrix
    #    Strictly from docs/research/2026-12-26-phase2-pit-universe-and-portfolio-risk-audit.md (Section 4)
    strategy_correlation_pairs = [
        {
            "strategy_a": "MC-11 (F3 DD35 BASE)",
            "strategy_b": "S1-EXITS-BASE",
            "overlap_weeks": 186,
            "overlap_months": 43,
            "weekly_pearson": 0.118,
            "weekly_spearman": -0.078,
            "monthly_pearson": -0.091,
            "downside_corr_f3_neg": 0.181,
            "tail_10pct_cooccurrence_pct": 1.60,
            "independent_tail_baseline_pct": 1.00,
            "dual_dd_ge_5pct_pct": 25.3,
            "bear_regime_note_zh": "熊市强互补（r=+0.01，S1 +0.293 USD/w vs F3 -0.61%/w）",
            "risk_cluster": "DIVERSIFYING",
            "evidence_tier": "EXPLORATORY_ARCHIVE_READONLY",
        },
        {
            "strategy_a": "MC-11 (F3 DD35 BASE)",
            "strategy_b": "S2-TSMOM-VT-U100",
            "overlap_weeks": 291,
            "overlap_months": 67,
            "weekly_pearson": 0.214,
            "weekly_spearman": 0.263,
            "monthly_pearson": 0.064,
            "downside_corr_f3_neg": 0.250,
            "tail_10pct_cooccurrence_pct": 2.06,
            "independent_tail_baseline_pct": 1.00,
            "dual_dd_ge_5pct_pct": 35.1,
            "bear_regime_note_zh": "动量反转共尾风险簇（26w 滚动相关 95.5%>0，最差 10% 尾部共现达独立期望 2×）",
            "risk_cluster": "MOMENTUM_REVERSAL_CLUSTER",
            "evidence_tier": "EXPLORATORY_ARCHIVE_READONLY",
        },
        {
            "strategy_a": "MC-11 (F3 DD35 BASE)",
            "strategy_b": "S2-TSMOM-VT-INDEX20",
            "overlap_weeks": 196,
            "overlap_months": 45,
            "weekly_pearson": 0.212,
            "weekly_spearman": 0.232,
            "monthly_pearson": 0.042,
            "downside_corr_f3_neg": 0.301,
            "tail_10pct_cooccurrence_pct": 2.04,
            "independent_tail_baseline_pct": 1.00,
            "dual_dd_ge_5pct_pct": 37.2,
            "bear_regime_note_zh": "熊市同跌（r=+0.433，双方均为负）",
            "risk_cluster": "MOMENTUM_REVERSAL_CLUSTER",
            "evidence_tier": "EXPLORATORY_ARCHIVE_READONLY",
        },
        {
            "strategy_a": "MC-11 (F3 DD35 BASE)",
            "strategy_b": "S4-NEWPERP-FADE",
            "overlap_weeks": 119,
            "overlap_months": None,
            "weekly_pearson": 0.100,
            "weekly_spearman": None,
            "monthly_pearson": None,
            "downside_corr_f3_neg": None,
            "tail_10pct_cooccurrence_pct": 0.00,
            "independent_tail_baseline_pct": 1.00,
            "dual_dd_ge_5pct_pct": None,
            "bear_regime_note_zh": "稀疏事件驱动（119 笔事件中 0 笔落于 TREND_BEAR，熊市互补性未验证）",
            "risk_cluster": "EVENT_SPARSE_UNVERIFIED_BEAR",
            "evidence_tier": "EXPLORATORY_ARCHIVE_READONLY",
        },
        {
            "strategy_a": "MC-11 (F3 DD35 BASE)",
            "strategy_b": "S3-FUNDCARRY-1W (NOT_ENTERED)",
            "overlap_weeks": 238,
            "overlap_months": 55,
            "weekly_pearson": 0.034,
            "weekly_spearman": 0.012,
            "monthly_pearson": -0.074,
            "downside_corr_f3_neg": -0.101,
            "tail_10pct_cooccurrence_pct": 1.26,
            "independent_tail_baseline_pct": 1.00,
            "dual_dd_ge_5pct_pct": 50.8,
            "bear_regime_note_zh": "历史参考（未进入实盘孵化）：熊市 r=-0.161",
            "risk_cluster": "CARRY_REFERENCE",
            "evidence_tier": "HISTORICAL_REFERENCE_ONLY",
        },
    ]

    # 2) Historical risk FSM states & exogenous BTC regime attribution (MC-11 291-week archive)
    risk_fsm_summary = {
        "reference_run_id": "MC-20261225-11 (F3 5.74y DD35 BASE · Exploratory Only)",
        "total_weeks": 291,
        "states": [
            {
                "state": "FULL_RISK (1.0x)",
                "weeks": 152,
                "share_pct": round(100.0 * 152 / 291, 1),
                "annualized_vol_pct": 30.5,
                "conditional_sharpe": 0.73,
                "caveat_zh": "事后条件分拆，受路径依赖影响，不可孤立外推。",
            },
            {
                "state": "SOFT_DERISK (0.5x, DD>=8%)",
                "weeks": 139,
                "share_pct": round(100.0 * 139 / 291, 1),
                "annualized_vol_pct": 12.9,
                "conditional_sharpe": 1.89,
                "caveat_zh": "严禁将 SOFT_DERISK 半仓阶段条件 Sharpe (1.89) 推断为 0.5× 恒定低杠杆已获证明！",
            },
            {
                "state": "HARD_STOP (0.0x, DD>=35%)",
                "weeks": 0,
                "share_pct": 0.0,
                "annualized_vol_pct": 0.0,
                "conditional_sharpe": None,
                "caveat_zh": "MC-10（DD15）在 28 天即触发永久 HARD_STOP；DD35 全 291 周未触发。",
            },
        ],
        "exogenous_regime_attribution": [
            {"regime": "TREND_BULL", "label_zh": "外生 BTC 牛市趋势", "sharpe": 1.83, "tone": "up"},
            {"regime": "RANGE_CHOP", "label_zh": "外生 BTC 震荡区间", "sharpe": 0.78, "tone": "tide"},
            {"regime": "TREND_BEAR", "label_zh": "外生 BTC 熊市下行", "sharpe": -0.61, "net_return_pct": -11.47, "tone": "down"},
        ],
    }

    # 3) Archived EVT calibration results (EV-20261221-01)
    evt_calibration = {
        "record_id": "EV-20261221-01",
        "oos_hours": 4995,
        "symbols": 20,
        "gpd_fit_rate": 1.0,
        "ok_rate": 0.9998,
        "cells": [
            {"cell": "97.5% Long", "r02_fz0": -3.833, "r03_fz0": -3.964, "delta_fz0": -0.1306, "beats_r02": "20/20", "kupiec": "19/20", "christoffersen": "18/20"},
            {"cell": "97.5% Short", "r02_fz0": -3.728, "r03_fz0": -3.877, "delta_fz0": -0.1493, "beats_r02": "20/20", "kupiec": "19/20", "christoffersen": "7/20 (Clustered)"},
            {"cell": "99.0% Long", "r02_fz0": -3.550, "r03_fz0": -3.685, "delta_fz0": -0.1350, "beats_r02": "20/20", "kupiec": "20/20", "christoffersen": "20/20"},
            {"cell": "99.0% Short", "r02_fz0": -3.436, "r03_fz0": -3.603, "delta_fz0": -0.1673, "beats_r02": "20/20", "kupiec": "17/20", "christoffersen": "9/20 (Clustered)"},
        ],
        "horizon_limits": [
            {"horizon": "4h", "status": "POSITIVE_CANDIDATE", "note_zh": "1,248 非重叠窗优于 R02"},
            {"horizon": "12h", "status": "POSITIVE_CANDIDATE", "note_zh": "416 非重叠窗优于 R02"},
            {"horizon": "24h+", "status": "DISABLED_DEGRADED", "note_zh": "空头递归 EWMA 方差放大导致 FZ0 退化，默认禁用"},
        ],
    }

    # 4) Pending hypotheses (strictly separated from proven facts)
    pending_hypotheses = [
        {
            "id": "HYP-RISK-CONST-05X",
            "title_zh": "0.5× 恒定低杠杆（关闭 HWM 路径依赖）",
            "status": "PENDING_VERIFICATION",
            "warning_zh": "仅作待验证独立假设；不得根据历史 SOFT_DERISK 半仓表现推断已获证明。",
        },
        {
            "id": "HYP-RISK-EXOG-BEAR",
            "title_zh": "外生 BTC 熊市体制减仓 (0.5×)",
            "status": "PENDING_VERIFICATION",
            "warning_zh": "仅作待验证独立假设；需同 PIT 池单因素对照及所有者新授权。",
        },
        {
            "id": "HYP-RISK-NEXTGEN-PROTOCOL",
            "title_zh": "下一代 PIT 267 币纯 Crypto 风控与动量组合协议",
            "status": "AWAITING_OWNER_AUTHORIZATION",
            "warning_zh": "永久继承累计 15 次选择记忆；未获新签授权前绝不执行。",
        },
    ]

    # 5) Check local incubation files available for zero-trial descriptive inspection
    inc_dir = data_dir / "research" / "incubation"
    local_incubation_files = sorted(p.name for p in inc_dir.glob("*.json")) if inc_dir.is_dir() else []

    return {
        "schema_version": "sigforge_portfolio_risk_observatory/1",
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "authorization": grant,
        "strategy_correlation_pairs": strategy_correlation_pairs,
        "risk_fsm_summary": risk_fsm_summary,
        "evt_calibration": evt_calibration,
        "pending_hypotheses": pending_hypotheses,
        "local_incubation_files": local_incubation_files,
        "governance_isolation_zh": "本视图严格只读（零新增试次、零策略重跑、零确认性 Holdout 扫描）；不代表当前真实账户业绩，不修改 S1/S2/S4 生产策略参数或资金配置。",
        "authorizes_orders": False,
        "live_eligible": False,
    }


def get_home_observatory_summary(data_dir: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    """Lightweight read-only summary for SystemHomeView (never loads heavy historical series)."""
    grant = wb_auth.inspect_workbench_grant(data_dir, root)
    paths = resolve_pit_paths(data_dir, root)
    readiness = inspect_pit_research_readiness(data_dir, root)
    recent_runs = wb_svc.list_workbench_runs(data_dir, limit=6)

    return {
        "schema_version": "sigforge_home_observatory_summary/1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "research_authorization": {
            "status": grant.get("status"),
            "contract_status": grant.get("contract_status"),
            "budget_frozen": bool(grant.get("budget_frozen")),
            "budget_freeze": grant.get("budget_freeze"),
            "cumulative_used_trials": grant.get("cumulative_used_trials"),
            "total_campaign_cap": grant.get("total_campaign_cap"),
            "remaining_trials": grant.get("remaining_trials"),
            "effective_remaining_trials": grant.get("effective_remaining_trials"),
            "owner": grant.get("owner"),
        },
        "pit_summary": {
            "active_mode": (
                "LIVE_PIT_UM_SQLITE"
                if paths["pit_um_db"]
                else "LOCAL_MONTHLY_PIT_JSON"
                if paths["local_membership_json"] or paths["local_index20_json"]
                else "ARCHIVE_METADATA_ONLY"
            ),
            "sealed_snapshot_symbols": 267,
            "sealed_snapshot_weeks": 309,
            "workbench_pit_wiring_status": readiness["layers"][2]["status"],
            "real_pit_runs_count": readiness["layers"][4]["details"]["real_pit_runs_count"],
        },
        "recent_research_events": [
            {
                "record_id": r.get("record_id"),
                "strategy_id": r.get("strategy_id"),
                "name": r.get("name"),
                "mode": r.get("mode"),
                "state": r.get("state"),
                "data_origin": r.get("data_origin"),
                "submitted_at": r.get("submitted_at"),
            }
            for r in recent_runs
        ],
        "p5_continuity_state": "P5_FAIL_CLOSED",
        "authorizes_orders": False,
        "live_eligible": False,
    }
