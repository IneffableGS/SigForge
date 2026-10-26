from __future__ import annotations

import json
import sys

from sigforge.application.symbols.display import display_symbol  # noqa: F401  (re-export)


def ensure_utf8_stdio() -> None:
    """Prefer UTF-8 on Windows so Chinese CLI output is not mangled."""
    if not hasattr(sys.stdout, "reconfigure"):
        return
    for stream in (sys.stdout, sys.stderr):
        try:
            if getattr(stream, "encoding", "").lower() not in ("utf-8", "utf8"):
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError, ValueError):
            pass


def console_safe(text: str) -> str:
    """Return text printable on the active stdout encoding (keep UTF-8 when supported)."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        text.encode(encoding)
        return text
    except (UnicodeEncodeError, LookupError):
        return text.encode(encoding, errors="replace").decode(encoding, errors="replace")


def mode_from_args(args) -> str:
    if getattr(args, "shadow_dry_run", False):
        return "dry_run"
    if getattr(args, "live", False):
        return "live"
    return "testnet" if getattr(args, "testnet", False) else "paper"


def analysis_app(*, with_memory: bool = True):
    """Analysis commands always use mainnet market data (Option A).

    ``with_memory=False`` for read-only checks: they must not open the memory layer
    Chroma store (2026-10-26: ``sf admin ops-gate`` rewrote data/sigforge_chroma).
    """
    from sigforge.application.factory import build_app

    return build_app("paper", with_execution=False, with_memory=with_memory)


def min_ohlcv_bars(app) -> int:
    from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars

    return resolve_min_ohlcv_bars(app.settings)


async def tradeable_snapshot(app, symbol: str, **query_kwargs):
    from sigforge.layer1_data.models import SnapshotQuery

    return await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, **query_kwargs),
        publish=False,
        require_min_bars=min_ohlcv_bars(app),
    )


def symbol_registry(app):
    from sigforge.application.symbols.registry import SymbolRegistry

    settings = app.settings
    return SymbolRegistry(
        watchlist=list(settings.symbols) if settings else ["BTC/USDT"],
        favorites_path=app.data_dir / "watchlist.json",
        markets_cache_path=app.data_dir / "markets_cache.json",
    )


def parse_symbol_list(raw: str, app) -> list[str]:
    if raw.strip():
        return [s.strip() for s in raw.split(",") if s.strip()]
    return symbol_registry(app).list_symbols()


def print_analyze_json(result, mode: str) -> None:
    payload = {
        "mode": mode,
        "trace_id": result.trace_id,
        "symbol": result.symbol,
        "regime": result.regime,
        "decision_action": result.decision.action if result.decision else None,
        "intent_type": result.intent.intent_type.value if result.intent else None,
        "event_count": result.event_count,
        "reasoning_steps": result.reasoning_steps,
    }
    if result.report:
        payload["report"] = result.report.model_dump(mode="json")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def print_analyze_result(result, mode: str) -> None:
    print(f"mode={mode} trace_id={result.trace_id}")
    print(f"regime={result.regime} events={result.event_count} steps={result.reasoning_steps}")
    if result.decision:
        print(f"decision={result.decision.action} confidence={result.decision.confidence:.2f}")
        if result.decision.rationale:
            print(f"rationale={result.decision.rationale}")
    dg = None
    if result.snapshot is not None and isinstance(getattr(result.snapshot, "metadata", None), dict):
        dg = result.snapshot.metadata.get("data_gate")
    if isinstance(dg, dict) and dg.get("verdict"):
        print(
            f"data_gate={dg.get('verdict')} reasons={dg.get('reasons') or []} "
            f"ohlcv_core={dg.get('core_score')} context={dg.get('context_score')}"
        )
    if result.intent:
        print("intent={} (analysis only — use `sf trade` to execute)".format(
            result.intent.intent_type.value
        ))


def print_trade_result(result, as_json: bool, mode: str) -> None:
    if as_json:
        dg = None
        if result.snapshot is not None and isinstance(getattr(result.snapshot, "metadata", None), dict):
            dg = result.snapshot.metadata.get("data_gate")
        payload = {
            "mode": mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "decision_rationale": result.decision.rationale if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "data_gate": dg,
            "message": result.message,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "order_success": result.order.success if result.order else None,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_analyze_result(result, mode)
        if result.message:
            print(f"execution: {result.message}")
        if result.order:
            print(f"order success={result.order.success} amount={result.order.amount}")
