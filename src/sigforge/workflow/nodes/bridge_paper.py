from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer5_execution.bridge.paper_exec import execute_paper_intent
from sigforge.layer5_execution.bridge.schema import EngineTarget, IntentStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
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


def _bridge_for_app(app: Any, data_dir: Path) -> SignalBridge:
    bridge = getattr(app, "signal_bridge", None) if app is not None else None
    if bridge is not None:
        return bridge

    settings = getattr(app, "settings", None) if app is not None else None
    if settings is not None:
        from sigforge.application.factory import _resolve_signal_bridge_path

        return SignalBridge(_resolve_signal_bridge_path(settings, data_dir))
    # S1-A: keep the single resolver convention even without an app/settings.
    from sigforge.application.factory import _resolve_bridge_path

    return SignalBridge(_resolve_bridge_path(Path("data/sigforge_signals.db"), data_dir))


def _as_payload(intent: Any) -> dict[str, Any]:
    if intent is None:
        return {}
    if hasattr(intent, "model_dump"):
        return dict(intent.model_dump(mode="json"))
    if isinstance(intent, dict):
        return dict(intent)
    if hasattr(intent, "__dict__") and not isinstance(intent, type):
        return {
            k: _dump(v)
            for k, v in vars(intent).items()
            if not k.startswith("_")
        }
    return {}


def _nested(payload: dict[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key)
    return value if isinstance(value, dict) else {}


def _string_value(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(getattr(value, "value", value))


def _side_for(intent_type: str, payload: dict[str, Any]) -> str:
    side = payload.get("side")
    if side is not None:
        return _string_value(side)
    if intent_type in {"open_long", "add_position"}:
        return "long"
    if intent_type == "open_short":
        return "short"
    return "neutral"


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _float_value(value: Any, default: float = 0.0) -> float:
    parsed = _float_or_none(value)
    return default if parsed is None else parsed


def _last_close(ctx: WorkflowContext) -> float | None:
    snapshot = ctx.snapshot
    bars = getattr(snapshot, "ohlcv", None)
    if not bars:
        return None
    return _float_or_none(getattr(bars[-1], "close", None))


def _fill_price(ctx: WorkflowContext, payload: dict[str, Any], metadata: dict[str, Any]) -> float:
    entry = _nested(payload, "entry")
    for value in (
        _last_close(ctx),
        metadata.get("expected_price"),
        metadata.get("signal_price"),
        payload.get("expected_price"),
        entry.get("price"),
    ):
        parsed = _float_or_none(value)
        if parsed is not None:
            return parsed
    return 0.0


def _intent_payload(ctx: WorkflowContext) -> dict[str, Any]:
    payload = _as_payload(ctx.intent)
    entry = _nested(payload, "entry")
    exit_spec = _nested(payload, "exit")
    metadata = dict(_nested(payload, "metadata"))

    trace_id = ctx.trace_id or _string_value(payload.get("intent_id"), "wf")
    intent_type = _string_value(payload.get("intent_type"), "unknown")
    size_pct = _float_value(payload.get("size_pct_equity"), _float_value(entry.get("size_pct_equity")))
    signal_price = _fill_price(ctx, payload, metadata)
    metadata.setdefault("agent_votes", payload.get("agent_votes", {}))
    metadata.setdefault("thesis_summary", payload.get("thesis_summary", ""))
    metadata.setdefault("signal_price", signal_price)
    metadata.setdefault("expected_price", signal_price)

    gate = ctx.gate_result
    expected_edge = _float_value(
        getattr(gate, "expected_edge_bps", None),
        _float_value(payload.get("expected_edge_bps")),
    )
    decision_state = ctx.decision_state if isinstance(ctx.decision_state, dict) else {}

    return {
        "trace_id": trace_id,
        "symbol": _string_value(payload.get("symbol"), ctx.symbol),
        "intent_type": intent_type,
        "side": _side_for(intent_type, payload),
        "size_pct_equity": size_pct,
        "confidence": _float_value(payload.get("confidence")),
        "regime": _string_value(payload.get("regime"), _string_value(decision_state.get("regime"))),
        "expected_edge_bps": expected_edge,
        "metadata": metadata,
        "stop_loss_pct": _float_or_none(payload.get("stop_loss_pct", exit_spec.get("stop_loss_pct"))),
        "take_profit_pct": _float_or_none(payload.get("take_profit_pct", exit_spec.get("take_profit_pct"))),
        "market_type": _string_value(payload.get("market_type"), "swap"),
    }


def _insert_shadow_intent(bridge: SignalBridge, intent_payload: dict[str, Any]) -> dict[str, Any]:
    intent_id = bridge.insert_intent(
        trace_id=str(intent_payload["trace_id"]),
        symbol=str(intent_payload["symbol"]),
        intent_type=str(intent_payload["intent_type"]),
        side=str(intent_payload["side"]),
        size_pct_equity=float(intent_payload["size_pct_equity"]),
        confidence=float(intent_payload["confidence"]),
        regime=str(intent_payload["regime"]),
        expected_edge_bps=float(intent_payload["expected_edge_bps"]),
        engine_target=EngineTarget.SHADOW,
        metadata=intent_payload.get("metadata"),
        stop_loss_pct=intent_payload.get("stop_loss_pct"),
        take_profit_pct=intent_payload.get("take_profit_pct"),
        market_type=str(intent_payload.get("market_type", "swap")),
        status=IntentStatus.SHADOW,
    )
    return {"intent_id": intent_id, "status": IntentStatus.SHADOW}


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
    bridge = _bridge_for_app(ctx.app, data_dir)
    intent_payload = _intent_payload(ctx)
    fill_price = _fill_price(ctx, intent_payload, intent_payload.get("metadata") or {})
    if mode == "paper":
        execution = execute_paper_intent(
            bridge,
            intent_payload=intent_payload,
            fill_price=fill_price,
            amount=float(intent_payload["size_pct_equity"]),
            auto_confirm=bool(params.get("auto_confirm", True)),
            evaluation_ledger=getattr(ctx.app, "evaluation_ledger", None),
        )
    else:
        execution = _insert_shadow_intent(bridge, intent_payload)
    payload = {
        "mode": mode,
        "symbol": ctx.symbol,
        "timeframe": ctx.timeframe,
        "trace_id": ctx.trace_id,
        "intent": _dump(ctx.intent),
        "gate_result": _dump(ctx.gate_result),
        "execution": execution,
        "decision": _dump(
            ctx.decision_state.get("decision")
            if isinstance(ctx.decision_state, dict)
            else None
        ),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    ref = {"path": str(path), "mode": mode, "execution": execution}
    ctx.bridge_ref = ref
    return ref
