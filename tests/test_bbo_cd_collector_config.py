"""H-BBO-CD-BTCUSDT-H6 launcher/operator config validation."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "research" / "bbo_cd_collector.json"
UNIT_INIT_PATH = (
    REPO_ROOT
    / "docs"
    / "research"
    / "2026-09-06-h-bbo-cd-btcusdt-h6-initialization.md"
)
PREREG_PATH = (
    REPO_ROOT
    / "docs"
    / "research"
    / "2026-09-06-h-bbo-cd-btcusdt-h6-preregistration.md"
)
CONTRACT_SHA256 = "8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8"


def test_config_exists_and_is_valid_json() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert cfg["unit_id"] == "H-BBO-CD-BTCUSDT-H6"


def test_config_resolves_btcusdt_only_isolated_root() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert cfg["symbols"] == ["BTCUSDT"]
    assert cfg["root"] != "S:/sigforge/l1_spike"
    assert "h-bbo-cd-btcusdt-h6" in cfg["root"]
    assert cfg["allocatable_capacity_gb"] == 22
    assert cfg["capacity_semantics"] == "research_storage_budget_gb (NOT system disk capacity)"
    assert cfg["system_disk_watermark"]["separate_from_research_budget"] is True
    assert cfg["system_disk_watermark"]["auto_delete"] is False
    assert cfg["watermark"]["auto_delete"] is False
    assert cfg["retention_mode"] == "Mode B"
    assert cfg["contract_sha256"] == CONTRACT_SHA256
    assert cfg["status"] == "CONFIGURED / NOT STARTED"


def test_unit_initialization_artifact_binds_contract() -> None:
    text = UNIT_INIT_PATH.read_text(encoding="utf-8")
    assert "INITIALIZED / NOT STARTED" in text
    assert "H-BBO-CD-BTCUSDT-H6" in text
    assert CONTRACT_SHA256 in text
    assert "state is INITIALIZED / NOT STARTED" in text
    assert "no Data / Discovery timestamps are fabricated" in text


def test_prereg_skeleton_is_not_locked_and_has_no_hypothesis() -> None:
    text = PREREG_PATH.read_text(encoding="utf-8")
    assert "PREPARED / NOT LOCKED" in text
    assert "[FROZEN_AT_LOCK]" in text
    assert "[DISCOVERY_OUTPUT]" in text
    assert "C9-R" in text and "2.553" in text
    assert "synthetic calibration PASS ≠ market calibration" in text
    assert "LOCK BEFORE: real signal empirical calibration = REQUIRED" in text
