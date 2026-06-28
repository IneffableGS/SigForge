from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.core.config.settings import SigForgeSettings

ENGINE_TARGET_FREQTRADE = "freqtrade"
INTENT_STATUS_PENDING = "pending"
INTENT_STATUS_CONSUMED = "consumed"
HEARTBEAT_FILENAME = "freqtrade_heartbeat.json"


def get_heartbeat_path(
    data_dir: str | Path = "data",
    settings: SigForgeSettings | None = None,
) -> Path:
    base = Path(data_dir)
    return base / HEARTBEAT_FILENAME


def write_freqtrade_heartbeat(
    data_dir: str | Path = "data",
    *,
    extra: dict[str, Any] | None = None,
) -> Path:
    path = get_heartbeat_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pid": os.getpid(),
    }
    if extra:
        payload.update(extra)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def read_freqtrade_heartbeat(data_dir: str | Path = "data") -> dict[str, Any] | None:
    path = get_heartbeat_path(data_dir)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def get_bridge_path(settings: SigForgeSettings | None = None, *, data_dir: str | Path = "data") -> Path:
    env_path = os.getenv("SIGFORGE_SIGNAL_BRIDGE")
    if env_path:
        return Path(env_path)
    if settings is not None:
        from sigforge.application.factory import _resolve_signal_bridge_path

        return _resolve_signal_bridge_path(settings, Path(data_dir))
    return Path("data/sigforge_signals.db")


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    out = dict(row)
    if out.get("metadata") is not None:
        out["metadata"] = json.loads(out["metadata"])
    if out.get("raw") is not None:
        out["raw"] = json.loads(out["raw"])
    if "success" in out and out["success"] is not None:
        out["success"] = bool(out["success"])
    return out


def normalize_pair(pair: str) -> str:
    return pair.replace("/", "").upper()


def pair_base(pair: str) -> str:
    normalized = normalize_pair(pair)
    if ":" in normalized:
        return normalized.split(":", 1)[0]
    return normalized


def pair_matches(intent: dict, ft_pair: str) -> bool:
    target = normalize_pair(ft_pair)
    target_base = pair_base(ft_pair)
    for key in ("pair", "symbol"):
        val = intent.get(key, "")
        if normalize_pair(val) == target or pair_base(val) == target_base:
            return True
    return False


def list_pending_intents(
    db_path: str | Path,
    *,
    engine_target: str = ENGINE_TARGET_FREQTRADE,
    pair: str | None = None,
) -> list[dict]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM signal_intents
            WHERE status = ? AND engine_target = ?
            ORDER BY id
            """,
            (INTENT_STATUS_PENDING, engine_target),
        ).fetchall()
    intents = [_row_to_dict(row) for row in rows]
    if pair is not None:
        intents = [intent for intent in intents if pair_matches(intent, pair)]
    return intents


def consume_intent(db_path: str | Path, intent_id: int) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE signal_intents
            SET status = ?, consumed_at = ?
            WHERE id = ? AND status = ?
            """,
            (INTENT_STATUS_CONSUMED, now, intent_id, INTENT_STATUS_PENDING),
        )
        return cur.rowcount > 0


def insert_fill_event(
    db_path: str | Path,
    *,
    signal_intent_id: int,
    trace_id: str,
    engine: str = ENGINE_TARGET_FREQTRADE,
    fill_price: float,
    amount: float,
    fee_usdt: float = 0.0,
    slippage_bps: float = 0.0,
    success: bool = True,
    raw: dict | None = None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO fill_events (
                signal_intent_id, trace_id, engine,
                fill_price, amount, fee_usdt, slippage_bps,
                success, raw, filled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal_intent_id,
                trace_id,
                engine,
                fill_price,
                amount,
                fee_usdt,
                slippage_bps,
                int(success),
                json.dumps(raw or {}, ensure_ascii=False),
                now,
            ),
        )
        return int(cur.lastrowid)


def map_intent_to_signals(intent_type: str) -> dict[str, bool]:
    """Map bridge intent_type to Freqtrade trend column flags."""
    return {
        "enter_long": intent_type in {"open_long", "add"},
        "enter_short": intent_type == "open_short",
        "exit_long": intent_type in {"close", "reduce", "force_reduce", "reverse"},
        "exit_short": intent_type in {"close", "reduce", "force_reduce", "reverse"},
    }


def stoploss_from_intent(intent: dict, default: float = -0.10) -> float:
    sl = intent.get("stop_loss_pct")
    if sl is not None and float(sl) > 0:
        return -float(sl)
    meta = intent.get("metadata") or {}
    meta_sl = meta.get("stop_loss_pct")
    if meta_sl is not None and float(meta_sl) > 0:
        return -float(meta_sl)
    return default


def bridge_health(
    db_path: str | Path | None = None,
    settings: SigForgeSettings | None = None,
) -> dict[str, Any]:
    path = Path(db_path) if db_path is not None else get_bridge_path(settings)
    result: dict[str, Any] = {
        "bridge_path": str(path),
        "bridge_exists": path.exists(),
        "pending_count": 0,
        "pending_freqtrade": 0,
        "process_mode": None,
        "external_process": False,
        "ok": False,
    }
    if settings is not None:
        ft = settings.execution.freqtrade
        result["process_mode"] = ft.process
        result["external_process"] = ft.process == "external"
    try:
        if not path.exists():
            from sigforge.layer5_execution.bridge.store import SignalBridge

            SignalBridge(path)
            result["bridge_exists"] = True
        else:
            # Ensure schema exists (legacy empty DB files)
            from sigforge.layer5_execution.bridge.store import SignalBridge

            SignalBridge(path)
        pending = list_pending_intents(path)
        result["pending_count"] = len(pending)
        result["pending_freqtrade"] = len(pending)
        result["ok"] = True
    except sqlite3.Error as exc:
        result["error"] = str(exc)
    return result


def find_freqtrade_executable() -> str | None:
    return shutil.which("freqtrade")


def resolve_freqtrade_config_path(
    settings: SigForgeSettings | None = None,
    *,
    testnet: bool = False,
) -> str:
    if settings is None:
        from sigforge.core.config.settings import load_sigforge_settings

        settings = load_sigforge_settings()
    ft_cfg = settings.execution.freqtrade
    if testnet:
        base = Path("freqtrade/user_data/config/sigforge_testnet.json")
        local = Path("freqtrade/user_data/config/sigforge_testnet.local.json")
        return str(local if local.exists() else base)
    return ft_cfg.config_path


def build_freqtrade_trade_command(
    settings: SigForgeSettings | None = None,
    *,
    testnet: bool = False,
) -> list[str]:
    if settings is None:
        from sigforge.core.config.settings import load_sigforge_settings

        settings = load_sigforge_settings()
    ft_cfg = settings.execution.freqtrade
    config_path = resolve_freqtrade_config_path(settings, testnet=testnet)
    if testnet:
        return [
            sys.executable,
            str(Path("scripts/p0_ft_trade.py")),
            "trade",
            "--userdir",
            "freqtrade/user_data",
            "--config",
            config_path,
            "--strategy",
            ft_cfg.strategy,
            "--strategy-path",
            "freqtrade/user_data/strategies",
        ]
    return [
        "freqtrade",
        "trade",
        "--userdir",
        "freqtrade/user_data",
        "--config",
        config_path,
        "--strategy",
        ft_cfg.strategy,
        "--strategy-path",
        "freqtrade/user_data/strategies",
    ]


def format_freqtrade_start_command(
    settings: SigForgeSettings | None = None,
    *,
    testnet: bool = False,
) -> str:
    return " ".join(build_freqtrade_trade_command(settings, testnet=testnet))


def run_freqtrade_backtest(
    *,
    config: str | None = None,
    timerange: str | None = None,
    strategy: str = "SigForgeSignalStrategy",
) -> int:
    cfg = config or resolve_freqtrade_config_path(testnet=True)
    strategy_path = "freqtrade/user_data/strategies"
    exe = find_freqtrade_executable()
    if exe is None:
        print("freqtrade 未在 PATH 中。请先安装：")
        print("  pip install freqtrade")
        print("  # 或 pip install -e \".[freqtrade]\"")
        print("")
        print("手动运行示例：")
        cmd = (
            f"freqtrade backtesting --config {cfg} "
            f"--strategy {strategy} --strategy-path {strategy_path}"
        )
        if timerange:
            cmd += f" --timerange {timerange}"
        print(f"  {cmd}")
        return 0

    cmd = [
        exe,
        "backtesting",
        "--userdir",
        "freqtrade/user_data",
        "--config",
        cfg,
        "--strategy",
        strategy,
        "--strategy-path",
        strategy_path,
    ]
    if timerange:
        cmd.extend(["--timerange", timerange])
    print(f"Running: {' '.join(cmd)}")
    return subprocess.call(cmd)
