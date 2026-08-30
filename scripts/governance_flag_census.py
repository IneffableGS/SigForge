"""C1.1 flag census: field / src consumers / tests / profiles / activation plan / decision."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "src" / "sigforge" / "core" / "config" / "settings.py"
SRC_ROOT = ROOT / "src" / "sigforge"
TESTS_ROOT = ROOT / "tests"
PROFILE_PATHS = {
    "small_live": ROOT / "config" / "small_live" / "sigforge.yaml",
    "soak_demo": ROOT / "config" / "soak_demo" / "sigforge.yaml",
    "root": ROOT / "config" / "sigforge.yaml",
}

# Curated decision table — 来源：C2 Final Audit 决策矩阵（2026-08-30）+ Master Guide + C1 方向批准。
DECISIONS: dict[str, dict[str, str]] = {
    "portfolio_engine_v0": {
        "decision": "RETIRE",
        "activation_plan": "no src consumers (C2 audit)",
        "decision_source": "C2 Final Audit 2026-08-30",
    },
    "policy_spine_v1": {
        "decision": "KEEP-UNTIL-C1.2",
        "activation_plan": "C1.2 spine activation (approved direction)",
        "decision_source": "C1 design 2026-08-31",
    },
    "use_order_command": {
        "decision": "KEEP-UNTIL-C1.2",
        "activation_plan": "C1.2 G4 legacy removal",
        "decision_source": "C1 design 2026-08-31",
    },
    "risk_split_v0": {
        "decision": "KEEP-UNTIL-C1.2",
        "activation_plan": "C1.2 G5 re-evaluation",
        "decision_source": "C1 design 2026-08-31",
    },
    "trading_state_v0": {
        "decision": "KEEP-UNTIL-C1.2",
        "activation_plan": "C1.2 G5 re-evaluation",
        "decision_source": "C1 design 2026-08-31",
    },
    "strategy_port_v0": {
        "decision": "KEEP",
        "activation_plan": "backtest spine experimental; re-evaluate at C1.3",
        "decision_source": "C1 design 2026-08-31",
    },
    "decision_fusion_v0": {
        "decision": "KEEP",
        "activation_plan": "P0-D activation plan",
        "decision_source": "C2 audit (P0-C/D)",
    },
    "universe_to_candidate_v0": {
        "decision": "KEEP",
        "activation_plan": "P0-C activation plan",
        "decision_source": "C2 audit (P0-C/D)",
    },
    "command_bus_v1": {
        "decision": "KEEP",
        "activation_plan": "M2/M5 target state",
        "decision_source": "C2 audit (M2/M5)",
    },
    "ledger_projector_v1": {
        "decision": "KEEP",
        "activation_plan": "M2/M5 target state",
        "decision_source": "C2 audit (M2/M5)",
    },
    "production_event_wiring_v1": {
        "decision": "KEEP",
        "activation_plan": "M2/M5 target state",
        "decision_source": "C2 audit (M2/M5)",
    },
}


def _settings_fields() -> list[str]:
    tree = ast.parse(SETTINGS.read_text(encoding="utf-8"))
    fields: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
            if name.endswith("_v0") or name.endswith("_v1"):
                fields.append(name)
    return sorted(set(fields)) + ["use_order_command"]  # 非 v0/v1 特例行


def _consumers(root: Path, field: str, exclude: Path) -> list[dict]:
    out: list[dict] = []
    for path in root.rglob("*.py"):
        if path.resolve() == exclude.resolve():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = [
            i
            for i, ln in enumerate(text.splitlines(), 1)
            if re.search(rf"\b{re.escape(field)}\b", ln)
        ]
        if lines:
            out.append({"file": path.relative_to(ROOT).as_posix(), "lines": lines[:10]})
    return out


def _profile_values(field: str) -> dict[str, bool | None]:
    out: dict[str, bool | None] = {}
    for name, path in PROFILE_PATHS.items():
        if not path.is_file():
            out[name] = None
            continue
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        out[name] = _find_bool(doc, field)
    return out


def _find_bool(doc: object, key: str) -> bool | None:
    if isinstance(doc, dict):
        if key in doc and isinstance(doc[key], bool):
            return doc[key]
        for value in doc.values():
            found = _find_bool(value, key)
            if found is not None:
                return found
    return None


def main() -> int:
    report: dict = {
        "generated_at": "2026-08-31",
        "counts": {"total": 0, "retire": 0, "keep": 0, "do_not_touch": 0},
        "flags": [],
    }
    for field in _settings_fields():
        src = _consumers(SRC_ROOT, field, SETTINGS)
        tests = _consumers(TESTS_ROOT, field, SETTINGS)
        decision = DECISIONS.get(
            field,
            {
                "decision": "DO_NOT_TOUCH",
                "activation_plan": "hardened/enabled state (24 flags)",
                "decision_source": "C2 Final Audit",
            },
        )
        report["flags"].append(
            {
                "field": field,
                "src_consumers": src,
                "test_consumers": tests,
                "profiles": _profile_values(field),
                "activation_plan": decision["activation_plan"],
                "decision": decision["decision"],
                "decision_source": decision["decision_source"],
            }
        )
    report["counts"]["total"] = len(report["flags"])
    report["counts"]["retire"] = sum(
        1 for f in report["flags"] if f["decision"] == "RETIRE"
    )
    report["counts"]["keep"] = sum(
        1 for f in report["flags"] if f["decision"].startswith("KEEP")
    )
    report["counts"]["do_not_touch"] = sum(
        1 for f in report["flags"] if f["decision"] == "DO_NOT_TOUCH"
    )
    out = ROOT / "docs" / "audits" / "2026-08-31-c1-flag-census.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
