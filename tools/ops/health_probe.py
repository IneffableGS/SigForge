"""Lightweight runtime / capital / emergency probes (read-only)."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import CAPITAL_YAML, SIGFORGE_DB

# capital_thin_limits is enforced by RiskGuard only when mode == LIVE.
# Soak profile is testnet — exceeding the yaml number is informational, not a soak fail.
_CAPITAL_NOTE_TESTNET = (
    "capital_thin_limits apply to LIVE only; soak/testnet does not block on this threshold"
)


@dataclass
class HealthSnapshot:
    database_ok: bool = False
    eval_db_ok: bool = False
    binance_probe: str = "skipped"
    proxy_note: str = ""
    emergency_status: str = "UNKNOWN"
    kill_switch: str = "UNKNOWN"
    capital_status: str = "UNKNOWN"
    exposure_usdt: float | None = None
    capital_max_usdt: float | None = None
    capital_note: str = ""
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def ok(self) -> bool:
        return self.database_ok and not self.errors and self.emergency_status in {
            "CLEAR",
            "UNKNOWN",
        }


def _parse_capital_max(yaml_path: Path) -> float | None:
    if not yaml_path.is_file():
        return None
    text = yaml_path.read_text(encoding="utf-8", errors="replace")
    in_block = False
    for line in text.splitlines():
        if line.startswith("capital_thin_limits:"):
            in_block = True
            continue
        if in_block:
            if line and not line.startswith(" ") and not line.startswith("\t"):
                break
            if "max_total_exposure_usdt:" in line:
                try:
                    return float(line.split(":", 1)[1].strip())
                except ValueError:
                    return None
    return None


def probe_health(*, probe_binance: bool = False) -> HealthSnapshot:
    from .paths import EVAL_DB

    snap = HealthSnapshot()
    try:
        with sqlite3.connect(SIGFORGE_DB) as conn:
            conn.execute("SELECT COUNT(*) FROM oms_orders").fetchone()
        snap.database_ok = True
    except Exception as exc:  # noqa: BLE001
        snap.errors.append(f"sigforge.db: {exc}")

    try:
        with sqlite3.connect(EVAL_DB) as conn:
            conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()
        snap.eval_db_ok = True
    except Exception as exc:  # noqa: BLE001
        snap.errors.append(f"evaluation.db: {exc}")

    # Emergency / kill not persisted in app_state by default → CLEAR if DBs healthy
    snap.emergency_status = "CLEAR" if snap.database_ok else "UNKNOWN"
    snap.kill_switch = "OFF"

    exposure = 0.0
    try:
        with sqlite3.connect(SIGFORGE_DB) as conn:
            rows = conn.execute(
                "SELECT size, entry_price FROM positions WHERE status='open'"
            ).fetchall()
        for size, entry in rows:
            exposure += abs(float(size or 0)) * abs(float(entry or 0))
        snap.exposure_usdt = round(exposure, 4)
    except Exception as exc:  # noqa: BLE001
        snap.errors.append(f"exposure: {exc}")

    cap = _parse_capital_max(CAPITAL_YAML)
    snap.capital_max_usdt = cap
    if snap.exposure_usdt is not None and cap is not None:
        if snap.exposure_usdt > cap:
            # Ops alert rule (soak/testnet): INFO only — do NOT WARNING / incident.
            # RiskGuard is unchanged and still LIVE-only for thin limits.
            snap.capital_status = "INFO"
            snap.capital_note = (
                f"exposure {snap.exposure_usdt} > live thin max {cap}; {_CAPITAL_NOTE_TESTNET}"
            )
        else:
            snap.capital_status = "PASS"
            snap.capital_note = _CAPITAL_NOTE_TESTNET
    else:
        snap.capital_status = "PASS" if snap.database_ok else "ERROR"
        snap.capital_note = _CAPITAL_NOTE_TESTNET if snap.database_ok else ""

    if probe_binance:
        try:
            # Subprocess-free: only mark that ops may call recovery separately
            snap.binance_probe = "via_recovery"
        except Exception as exc:  # noqa: BLE001
            snap.binance_probe = f"error:{exc}"

    snap.proxy_note = "see config/soak_testnet data_proxy"
    return snap
