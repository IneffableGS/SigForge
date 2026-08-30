from __future__ import annotations

import json
from pathlib import Path

from sigforge.governance.model import GovernanceReport


def write_evidence(report: GovernanceReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    for cid, res in report.checks.items():
        (out_dir / f"{cid}.json").write_text(
            json.dumps(res.to_dict(), sort_keys=True, indent=2), encoding="utf-8"
        )
    summary = out_dir / "summary.json"
    summary.write_text(
        json.dumps(report.to_dict(), sort_keys=True, indent=2), encoding="utf-8"
    )
    return summary
