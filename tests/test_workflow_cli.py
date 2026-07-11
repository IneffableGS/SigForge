from __future__ import annotations

from sigforge.cli.main import main


def test_workflow_list_includes_analyze():
    assert main(["workflow", "list"]) == 0


def test_workflow_validate_analyze():
    assert main(["workflow", "validate", "analyze"]) == 0


def test_workflow_run_dry_run():
    assert main(["workflow", "run", "analyze", "--dry-run", "--symbol", "BTC/USDT"]) == 0
