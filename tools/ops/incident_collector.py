"""Append soak incidents to docs/ops/native-soak-incident-log.md."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import INCIDENT_LOG


@dataclass
class Incident:
    severity: str  # Critical | High | Medium | Low
    symptom: str
    impact: str
    evidence: str = ""
    root_cause: str = ""
    action: str = ""
    resolution: str = "OPEN"
    follow_up: str = ""
    time: str = ""

    def render(self, incident_id: str) -> str:
        t = self.time or datetime.now().isoformat(timespec="seconds")
        return (
            f"### {incident_id}\n\n"
            f"- **Time:** {t}\n"
            f"- **Severity:** {self.severity}\n"
            f"- **Symptom:** {self.symptom}\n"
            f"- **Impact:** {self.impact}\n"
            f"- **Evidence:** {self.evidence or 'n/a'}\n"
            f"- **Root cause:** {self.root_cause or 'TBD'}\n"
            f"- **Action:** {self.action or 'recorded by auto-ops'}\n"
            f"- **Resolution:** {self.resolution}\n"
            f"- **Follow-up:** {self.follow_up or 'ops only; no architecture change'}\n"
        )


def _next_id(log_path: Path, when: datetime | None = None) -> str:
    when = when or datetime.now()
    prefix = f"INC-{when.strftime('%Y%m%d')}-"
    n = 1
    if log_path.is_file():
        text = log_path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if line.startswith(f"### {prefix}"):
                try:
                    n = max(n, int(line.split("-")[-1]) + 1)
                except ValueError:
                    pass
    return f"{prefix}{n:02d}"


def append_incident(incident: Incident, *, log_path: Path | None = None) -> dict[str, Any]:
    path = log_path or INCIDENT_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text(
            "# Native Soak — Incident Log\n\n## Log\n\n",
            encoding="utf-8",
        )
    incident_id = _next_id(path)
    block = incident.render(incident_id)
    text = path.read_text(encoding="utf-8", errors="replace")
    marker = "## Log"
    if marker in text:
        # Insert after first ## Log heading
        idx = text.find(marker) + len(marker)
        # skip following newlines
        while idx < len(text) and text[idx] in "\r\n":
            idx += 1
        new_text = text[:idx] + "\n" + block + "\n" + text[idx:]
    else:
        new_text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(new_text, encoding="utf-8")
    return {"id": incident_id, "path": str(path)}


def maybe_incident_from_recovery(report: dict[str, Any]) -> Incident | None:
    verdict = str(report.get("verdict", "")).upper()
    if verdict == "PASS":
        return None
    mismatched = [
        s for s in (report.get("symbols") or []) if s.get("matched") is False
    ]
    if verdict == "BLOCKED" or mismatched:
        alert = report.get("last_alert") or (
            mismatched[0].get("alert") if mismatched else "position mismatch"
        )
        return Incident(
            severity="High",
            symptom=f"Recovery {verdict}: {alert}",
            impact="Recovery / Position Match",
            evidence=str(report.get("report_path") or report.get("ts") or ""),
            root_cause="venue/OMS mismatch or blocked latch",
            action="Do not edit OMS; reconcile venue futures manually; re-run native-recovery",
            resolution="OPEN",
        )
    if verdict == "ERROR":
        return Incident(
            severity="Critical",
            symptom=f"Recovery ERROR: {report.get('reason') or report.get('venue_error') or report}",
            impact="Recovery / Runtime",
            evidence=str(report.get("report_path") or ""),
            root_cause="recovery CLI error",
            action="Keep opens_blocked; fix network/API; re-run recovery",
            resolution="OPEN",
        )
    return None
