"""Quote-based paper account bridge (``application.quote_paper_account``).

``POST /api/simulation/paper/orders`` stores an order stamped with the server
clock, ``POST /api/simulation/paper/settle`` fills open orders on the
per-second quotes the stream collector recorded after that time
(``<data_dir>/market_streams/stream_1s.db``), and
``GET /api/simulation/paper/state`` reads orders, fills and positions without
writing anything. Each fill carries ``decision_mid`` and ``slippage_bps`` (fill
against the mid at the decision; positive is a cost), and an order may carry the
caller's ``clientRef`` (decision / intent id) for cost attribution.

Paper evidence only: every response carries ``authority: PAPER_EVIDENCE_ONLY``
and ``trading_authority: false``; nothing here reaches a venue, the OMS or
Execution truth. Unrealized PnL uses the latest recorded mid only when it is at
most ``MARK_MAX_AGE_S`` old, otherwise it is null with the reason.
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api", tags=["frontend-bridge-paper"])

AUTHORITY = "PAPER_EVIDENCE_ONLY"
DISCLAIMER = "Paper fills on recorded Binance USDT-M quotes; never an order, never Execution truth."
PAPER_DB = Path("paper") / "quote_paper.db"
STREAM_DB = Path("market_streams") / "stream_1s.db"
MARK_MAX_AGE_S = 10
_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}USDT$")


class PaperInputError(ValueError):
    pass


def _base(**payload: Any) -> dict[str, Any]:
    return {"authority": AUTHORITY, "trading_authority": False, "disclaimer": DISCLAIMER, **payload}


def _paths(app: Any) -> tuple[Path, Path]:
    data_dir = getattr(app, "data_dir", None)
    if data_dir is None:
        raise RuntimeError("PAPER_DATA_DIR_MISSING: server runtime has no data_dir")
    return Path(data_dir) / PAPER_DB, Path(data_dir) / STREAM_DB


def _account(app: Any):
    from sigforge.application.quote_paper_account import QuotePaperAccount, stream_store_quotes
    from sigforge.layer1_data.stream_accumulation import MarketStreamStore

    paper_db, stream_db = _paths(app)
    if not stream_db.exists():
        raise RuntimeError(f"PAPER_QUOTES_UNAVAILABLE: no stream collector database at {stream_db}")
    return QuotePaperAccount(paper_db, stream_store_quotes(MarketStreamStore(stream_db)))


def _parse_order(body: dict[str, Any]) -> dict[str, Any]:
    symbol = str(body.get("symbol") or "").replace("/", "").upper()
    if not _SYMBOL.match(symbol):
        raise PaperInputError(f"INVALID_SYMBOL: {body.get('symbol')!r}")
    side = str(body.get("side") or "").lower()
    side = {"long": "buy", "short": "sell"}.get(side, side)
    if side not in ("buy", "sell"):
        raise PaperInputError(f"INVALID_SIDE: {body.get('side')!r}")
    order_type = str(body.get("orderType") or "market").lower()
    if order_type not in ("market", "limit"):
        raise PaperInputError(f"INVALID_ORDER_TYPE: {body.get('orderType')!r}")

    def positive(key: str) -> float:
        try:
            value = float(body.get(key))
        except (TypeError, ValueError):
            raise PaperInputError(f"INVALID_{key.upper()}: {body.get(key)!r}") from None
        if not (math.isfinite(value) and value > 0):
            raise PaperInputError(f"INVALID_{key.upper()}: {body.get(key)!r}")
        return value

    client_ref = body.get("clientRef")
    if client_ref is not None and not (isinstance(client_ref, str) and 0 < len(client_ref) <= 128):
        raise PaperInputError("INVALID_CLIENTREF: string of 1-128 characters")
    order = {"symbol": symbol, "side": side, "qty": positive("qty"), "order_type": order_type,
             "client_ref": client_ref}
    if order_type == "limit":
        order["limit_price"] = positive("limitPrice")
        order["ttl_s"] = int(positive("ttlS"))
    return order


def _submit(app: Any, body: dict[str, Any]) -> dict[str, Any]:
    order = _parse_order(body)
    account = _account(app)
    now = int(time.time())
    if order["order_type"] == "market":
        order_id = account.submit_market(order["symbol"], order["side"], order["qty"], decision_ts_s=now,
                                         client_ref=order["client_ref"])
    else:
        order_id = account.submit_limit(order["symbol"], order["side"], order["qty"], order["limit_price"],
                                        ttl_s=order["ttl_s"], decision_ts_s=now, client_ref=order["client_ref"])
    return next(o for o in account.orders() if o["order_id"] == order_id)


def _mark(stream_db: Path, symbol: str, now: int) -> tuple[float | None, str]:
    from sigforge.layer1_data.stream_accumulation import MarketStreamStore

    rows = MarketStreamStore(stream_db).load(symbol, start_s=now - MARK_MAX_AGE_S, end_s=now)
    quoted = [r for r in rows if r["bid"] is not None and r["ask"] is not None]
    if not quoted:
        return None, f"NO_QUOTE_WITHIN_{MARK_MAX_AGE_S}S"
    last = quoted[-1]
    return (last["bid"] + last["ask"]) / 2, "stream_1s mid"


def _state(app: Any, limit: int) -> dict[str, Any]:
    from sigforge.application.quote_paper_account import QuotePaperAccount

    paper_db, stream_db = _paths(app)
    if not paper_db.exists():
        return {"orders": [], "fills": [], "positions": [], "quotes_available": stream_db.exists()}
    # Reads only: the quote source is never called without settle().
    account = QuotePaperAccount(paper_db, lambda *_: [])
    now = int(time.time())
    positions = []
    for pos in account.positions().values():
        mark, mark_source = (None, "NO_STREAM_DATABASE")
        if stream_db.exists() and pos.qty != 0:
            mark, mark_source = _mark(stream_db, pos.symbol, now)
        unrealized = (mark - pos.avg_entry) * pos.qty if mark is not None and pos.avg_entry is not None else None
        positions.append({"symbol": pos.symbol, "qty": pos.qty, "avgEntry": pos.avg_entry,
                          "realizedPnl": pos.realized_pnl, "fees": pos.fees, "mark": mark,
                          "markSource": mark_source if pos.qty != 0 else None,
                          "unrealizedPnl": unrealized})
    return {"orders": account.orders()[-limit:], "fills": account.fills()[-limit:], "positions": positions,
            "quotes_available": stream_db.exists()}


@router.get("/simulation/paper/state")
async def bridge_paper_state(request: Request, limit: int = 200) -> Any:
    limit = max(1, min(int(limit), 1000))
    try:
        state = await asyncio.to_thread(_state, request.app.state.sf, limit)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(_base(state=None, error=f"PAPER_STORE_UNREADABLE: {exc}"), status_code=500)
    return _base(state=state)


@router.post("/simulation/paper/orders")
async def bridge_paper_submit(request: Request) -> Any:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = None
    if not isinstance(body, dict):
        return JSONResponse(_base(order=None, error="INVALID_BODY: JSON object required"), status_code=422)
    try:
        order = await asyncio.to_thread(_submit, request.app.state.sf, body)
    except PaperInputError as exc:
        return JSONResponse(_base(order=None, error=str(exc)), status_code=422)
    except RuntimeError as exc:
        return JSONResponse(_base(order=None, error=str(exc)), status_code=503)
    return _base(order=order)


@router.post("/simulation/paper/settle")
async def bridge_paper_settle(request: Request) -> Any:
    try:
        account = await asyncio.to_thread(_account, request.app.state.sf)
        fills = await asyncio.to_thread(account.settle, int(time.time()))
    except RuntimeError as exc:
        return JSONResponse(_base(fills=None, error=str(exc)), status_code=503)
    return _base(fills=fills, count=len(fills))
