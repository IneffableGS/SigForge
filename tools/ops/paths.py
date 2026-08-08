"""Paths for soak ops (isolated from trading package internals)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config" / "soak_testnet"
DATA_DIR = ROOT / "data" / "soak_testnet_v2"
OPS_DIR = DATA_DIR / "ops"
DAILY_DIR = OPS_DIR / "daily"
METRICS_DIR = OPS_DIR / "metrics"
DRILL_DIR = OPS_DIR / "drills"
INCIDENT_LOG = ROOT / "docs" / "ops" / "native-soak-incident-log.md"
SIGFORGE_DB = DATA_DIR / "sigforge.db"
EVAL_DB = DATA_DIR / "sigforge_evaluation.db"
CAPITAL_YAML = CONFIG_DIR / "sigforge.yaml"


def ensure_ops_dirs() -> None:
    for p in (OPS_DIR, DAILY_DIR, METRICS_DIR, DRILL_DIR):
        p.mkdir(parents=True, exist_ok=True)
