from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.workflow.context import WorkflowContext

_ALLOWED_MODES = frozenset({"shadow", "paper"})


def _dump(obj: Any) -> Any:
    if obj is None:
        return None
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        data = {k: _dump(v) for k, v in vars(obj).items() if not k.startswith("_")}
        return data
    return obj


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("mode", "shadow")).lower()
    if mode not in _ALLOWED_MODES:
        raise ValueError(
            f"bridge_paper mode must be one of {sorted(_ALLOWED_MODES)}, got {mode!r} (live forbidden)"
        )

    gate = ctx.gate_result
    if gate is not None and hasattr(gate, "allowed") and not gate.allowed:
        # Engine may already have stopped; defensive no-op record
        return {"skipped": True, "reason": "gate_rejected", "mode": mode}

    data_dir = Path("data")
    if ctx.app is not None and getattr(ctx.app, "data_dir", None):
        data_dir = Path(ctx.app.data_dir)
    out_dir = data_dir / "workflow_artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"{ctx.trace_id or 'wf'}_{stamp}_{mode}.json"
    payload = {
        "mode": mode,
        "symbol": ctx.symbol,
        "timeframe": ctx.timeframe,
        "trace_id": ctx.trace_id,
        "intent": _dump(ctx.intent),
        "gate_result": _dump(ctx.gate_result),
        "decision": _dump(
            ctx.decision_state.get("decision")
            if isinstance(ctx.decision_state, dict)
            else None
        ),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    ref = {"path": str(path), "mode": mode}
    ctx.bridge_ref = ref
    return ref
