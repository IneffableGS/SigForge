"""Unified operational status for Native Soak ops display (not trading core)."""

from __future__ import annotations

from enum import Enum
from typing import Any


class OperationalStatus(str, Enum):
    """Canonical soak ops status vocabulary."""

    PASS = "PASS"
    INFO = "INFO"
    WARNING = "WARNING"
    BLOCKED = "BLOCKED"
    ERROR = "ERROR"


# Feishu Message Card font colors — single source of truth
FEISHU_COLOR: dict[OperationalStatus, str] = {
    OperationalStatus.PASS: "green",
    OperationalStatus.INFO: "blue",
    OperationalStatus.WARNING: "orange",
    OperationalStatus.BLOCKED: "red",
    OperationalStatus.ERROR: "red",
}

# Header template colors (Feishu interactive card)
FEISHU_HEADER_TEMPLATE: dict[OperationalStatus, str] = {
    OperationalStatus.PASS: "green",
    OperationalStatus.INFO: "blue",
    OperationalStatus.WARNING: "orange",
    OperationalStatus.BLOCKED: "red",
    OperationalStatus.ERROR: "red",
}

STATUS_ZH: dict[OperationalStatus, str] = {
    OperationalStatus.PASS: "当前检查项正常，无需人工处理。",
    OperationalStatus.INFO: "存在观察项，但无需人工处理。",
    OperationalStatus.WARNING: "需要关注，但系统仍可运行。",
    OperationalStatus.BLOCKED: "系统已阻止新增风险，需要处理后恢复。",
    OperationalStatus.ERROR: "系统异常，需要人工排查。",
}

STATUS_LABEL_ZH: dict[OperationalStatus, str] = {
    OperationalStatus.PASS: "正常",
    OperationalStatus.INFO: "观察",
    OperationalStatus.WARNING: "警告",
    OperationalStatus.BLOCKED: "阻断",
    OperationalStatus.ERROR: "异常",
}

# Legacy / non-standard tokens → canonical enum
_LEGACY_MAP: dict[str, OperationalStatus] = {
    "PASS": OperationalStatus.PASS,
    "OK": OperationalStatus.PASS,
    "SUCCESS": OperationalStatus.PASS,
    "GREEN": OperationalStatus.PASS,
    "CLEAR": OperationalStatus.PASS,
    "MATCH": OperationalStatus.PASS,
    "SYNCED": OperationalStatus.PASS,
    "TRUE": OperationalStatus.PASS,
    "INFO": OperationalStatus.INFO,
    "WARNING": OperationalStatus.WARNING,
    "YELLOW": OperationalStatus.WARNING,
    "CHECK": OperationalStatus.WARNING,
    "BLOCKED": OperationalStatus.BLOCKED,
    "MISMATCH": OperationalStatus.BLOCKED,
    "TRIGGERED": OperationalStatus.BLOCKED,
    "ERROR": OperationalStatus.ERROR,
    "FAIL": OperationalStatus.ERROR,
    "FAILED": OperationalStatus.ERROR,
    "RED": OperationalStatus.ERROR,
    "UNKNOWN": OperationalStatus.ERROR,
    "INCIDENT": OperationalStatus.ERROR,
}


def normalize_status(value: Any) -> OperationalStatus:
    """Normalize arbitrary status tokens to OperationalStatus."""
    if isinstance(value, OperationalStatus):
        return value
    raw = str(value or "").strip().upper()
    if not raw:
        return OperationalStatus.ERROR
    # Prefer leading token when value has Chinese suffix: "PASS（...）"
    head = raw.split("（", 1)[0].split("(", 1)[0].strip()
    if head in _LEGACY_MAP:
        return _LEGACY_MAP[head]
    if raw in _LEGACY_MAP:
        return _LEGACY_MAP[raw]
    return OperationalStatus.ERROR


def map_legacy_status(value: Any) -> OperationalStatus:
    """Alias for normalize_status (explicit legacy mapping API)."""
    return normalize_status(value)


def feishu_color(status: Any) -> str:
    """Feishu lark_md font color for a status."""
    return FEISHU_COLOR[normalize_status(status)]


def feishu_header_template(status: Any) -> str:
    """Feishu interactive card header template color."""
    return FEISHU_HEADER_TEMPLATE[normalize_status(status)]


def status_zh(status: Any) -> str:
    """Chinese explanation for a status."""
    return STATUS_ZH[normalize_status(status)]


def status_label_zh(status: Any) -> str:
    return STATUS_LABEL_ZH[normalize_status(status)]


def map_recovery_status(
    *,
    synced: bool = False,
    mismatch: bool = False,
    failed: bool = False,
) -> OperationalStatus:
    if failed:
        return OperationalStatus.ERROR
    if mismatch:
        return OperationalStatus.BLOCKED
    if synced:
        return OperationalStatus.PASS
    return OperationalStatus.ERROR


def map_position_status(*, matched: bool) -> OperationalStatus:
    return OperationalStatus.PASS if matched else OperationalStatus.BLOCKED


def map_capital_status(*, kind: str) -> OperationalStatus:
    """
    kind:
      within | testnet_over_live_ref | soft_limit | hard_limit | unknown
    """
    k = str(kind or "").strip().lower()
    return {
        "within": OperationalStatus.PASS,
        "pass": OperationalStatus.PASS,
        "testnet_over_live_ref": OperationalStatus.INFO,
        "info": OperationalStatus.INFO,
        "soft_limit": OperationalStatus.WARNING,
        "warning": OperationalStatus.WARNING,
        "hard_limit": OperationalStatus.BLOCKED,
        "blocked": OperationalStatus.BLOCKED,
        "unknown": OperationalStatus.ERROR,
        "error": OperationalStatus.ERROR,
    }.get(k, OperationalStatus.ERROR)


def map_emergency_status(raw: Any) -> OperationalStatus:
    token = str(raw or "UNKNOWN").strip().upper()
    if token in {"CLEAR", "PASS", "OK"}:
        return OperationalStatus.PASS
    if token in {"TRIGGERED", "BLOCKED", "ACTIVE", "ON"}:
        return OperationalStatus.BLOCKED
    return OperationalStatus.ERROR


def map_runtime_status(*, ok: bool, soft: bool = False) -> OperationalStatus:
    if ok:
        return OperationalStatus.PASS
    if soft:
        return OperationalStatus.WARNING
    return OperationalStatus.ERROR


def overall_from_score(score: int) -> OperationalStatus:
    """Map health score bands onto OperationalStatus (no GREEN/YELLOW/RED)."""
    if score >= 90:
        return OperationalStatus.PASS
    if score >= 70:
        return OperationalStatus.WARNING
    return OperationalStatus.ERROR


def as_dict(status: Any) -> dict[str, str]:
    st = normalize_status(status)
    return {
        "status": st.value,
        "label_zh": status_label_zh(st),
        "description_zh": status_zh(st),
        "feishu_color": feishu_color(st),
    }
