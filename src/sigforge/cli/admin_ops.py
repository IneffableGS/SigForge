from __future__ import annotations
import json


def cmd_ops_health_tick(args) -> int:
    from pathlib import Path

    from sigforge.persistence.repository import Repository
    from sigforge.audit.logger import AuditLogger
    from sigforge.core.config.settings import OpsSettings
    from sigforge.layer5_execution.ops.service import OpsReliabilityService
    from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner
    from sigforge.layer5_execution.ops.incident import IncidentLog

    data_dir = getattr(args, "data_dir", "data")
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    repo = Repository(Path(data_dir) / "sigforge.db")
    audit = AuditLogger(Path(data_dir) / "audit")
    service = OpsReliabilityService(
        repo, audit, notifier=None, incident_log=IncidentLog(repo), settings=OpsSettings()
    )
    runner = OpsReliabilityRunner(service, repository=repo, data_dir=data_dir)
    report = runner.tick()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0
