from __future__ import annotations

from pathlib import Path

import yaml

from sigforge.layer7_evolution.schema import ConfigPatch


def load_regime_weights(config_dir: str | Path) -> dict[str, dict[str, float]]:
    path = Path(config_dir) / "sigforge_regime_weights.yaml"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return {str(k): {str(a): float(v) for a, v in (vals or {}).items()} for k, vals in data.items()}


def build_weights_status(
    config_dir: str | Path,
    *,
    regime: str | None = None,
    last_patch: ConfigPatch | None = None,
) -> dict:
    weights = load_regime_weights(config_dir)
    regimes = [regime] if regime else sorted(weights.keys())
    payload: dict = {"regimes": {}, "last_patch": None}
    for reg in regimes:
        payload["regimes"][reg] = weights.get(reg, {})
    if last_patch is not None:
        payload["last_patch"] = last_patch.model_dump(mode="json")
    return payload


def render_weights_status_text(status: dict) -> str:
    lines = ["Council regime weights"]
    for regime, agents in status.get("regimes", {}).items():
        lines.append(f"  [{regime}]")
        if not agents:
            lines.append("    (empty)")
            continue
        for agent_id, weight in sorted(agents.items()):
            lines.append(f"    {agent_id}: {weight:.4f}")
    patch = status.get("last_patch")
    if patch:
        lines.append("")
        lines.append(
            f"Last patch: regime={patch.get('regime')} dry_run={patch.get('dry_run')} "
            f"message={patch.get('message')}"
        )
        adjustments = patch.get("adjustments") or {}
        if adjustments:
            lines.append("  adjustments:")
            for agent_id, delta in sorted(adjustments.items()):
                lines.append(f"    {agent_id}: {delta:+.4f}")
    return "\n".join(lines)
