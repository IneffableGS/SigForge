"""Owner close actions on the experimental trader from the OMS page (owner 2026-11-10: "OMS 这页实现前端点击平仓功能",
option "单个平仓 + 全部平仓"; decision record ``docs/governance/2026-11-10-oms-close-positions-decision.md``,
CHG-2026-11-062).

* ``POST /api/experimental/{env}/positions/{symbol}/close`` -- body ``{confirm, operator, reason?}``, ``confirm`` the
  contract retyped. Runs the trader's ``close`` command: the contract joins the exclusion list (no later rebalance
  reopens it until the owner removes the entry), then its whole position is closed reduce only at market and its
  exchange-side exit orders are cancelled. A contract the trader never opened is refused.
* ``POST /api/experimental/{env}/flatten`` -- body ``{confirm: "FLATTEN", operator, reason?}``. Runs the trader's
  ``flatten``: every position the trader owns is closed reduce only, its exits cancelled and ``STOP`` written (no new
  risk until the owner removes it).

Both are writes, so both need the API key (``api/auth.py``). The route never builds an order: it runs
``scripts/ops/experimental_trader.py``, whose order calls stay in ``application/experimental_live.py`` (the signed
exception). Closing never adds risk; mainnet gets ``--confirm-live`` only after the operator retyped the confirmation.
Exit codes of ``close``: 0 closed, 2 refused (409), 3 an order failed (502), 4 the trade lock stayed busy (409; the
contract stays excluded and the next monitor run closes it).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir

router = APIRouter(prefix="/api", tags=["frontend-bridge-experimental-actions"])

ENVIRONMENTS = ("demo", "mainnet")
_ROOT = Path(__file__).resolve().parents[3]
TRADER = _ROOT / "scripts" / "ops" / "experimental_trader.py"
CLOSE_TIMEOUT_S = 150.0  # the trader waits up to 60 s for the trade lock, then a few signed calls
FLATTEN_TIMEOUT_S = 240.0
FLATTEN_CONFIRMATION = "FLATTEN"
_SYMBOL = re.compile(r"^[A-Z0-9]{2,20}USDT$")
_STATUS = {0: 200, 2: 409, 3: 502, 4: 409}
SOURCE = "experimental_trader (owner action, CHG-2026-11-062)"

Operator = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class CloseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: str
    operator: str = "owner"
    reason: Reason | None = None


class FlattenBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: str
    operator: Operator
    reason: Reason | None = None


def _base_symbol(symbol: str) -> str:
    return symbol[:-4] if symbol.endswith("USDT") and len(symbol) > 4 else symbol


def _confirm_matches_symbol(confirm: str, symbol: str) -> bool:
    typed = confirm.strip().upper().replace("/", "")
    return bool(typed) and typed in (symbol, _base_symbol(symbol))


def run_trader(args: list[str], *, timeout: float) -> tuple[int, str, str]:
    """Run one trader command in its own process (credentials, lock and ledger exactly as on the command line)."""
    proc = subprocess.run([sys.executable, str(TRADER), *args], cwd=_ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def _last_json(text: str) -> dict[str, Any] | None:
    for line in reversed((text or "").strip().splitlines()):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _env(env: str) -> str:
    if env not in ENVIRONMENTS:
        raise HTTPException(status_code=404, detail=f"UNKNOWN_ENVIRONMENT: {env}")
    return env


def _data_dir(request: Request) -> Path:
    data_dir = workspace_data_dir(request)  # where the trader keeps its state, not the runtime store
    if data_dir is None:
        raise HTTPException(status_code=503, detail="EXPERIMENTAL_DATA_DIR_MISSING")
    return Path(data_dir)


async def _run(action: str, env: str, symbol: str | None, args: list[str], timeout: float) -> JSONResponse:
    base: dict[str, Any] = {"action": action, "env": env, "symbol": symbol, "source": SOURCE}
    try:
        rc, out, err = await run_in_threadpool(run_trader, args, timeout=timeout)
    except subprocess.TimeoutExpired:
        return JSONResponse({**base, "ok": False, "returncode": None, "result": None,
                             "detail": f"TRADER_TIMEOUT: no answer within {timeout:g} s; check the ledger before retrying"},
                            status_code=504)
    result = _last_json(out)
    detail = (result or {}).get("error") or ((err or "").strip().splitlines() or [None])[-1]
    return JSONResponse({**base, "ok": rc == 0, "returncode": rc, "result": result, "detail": detail},
                        status_code=_STATUS.get(rc, 500))


@router.post("/experimental/{env}/positions/{symbol}/close")
async def experimental_close_position(request: Request, env: str, symbol: str, body: CloseBody) -> JSONResponse:
    env = _env(env)
    if not _SYMBOL.match(symbol):
        raise HTTPException(status_code=422, detail=f"INVALID_SYMBOL: {symbol!r}")
    if not _confirm_matches_symbol(body.confirm, symbol):
        raise HTTPException(status_code=422, detail=f"CONFIRMATION_MISMATCH: retype {_base_symbol(symbol)} or {symbol} to close it")
    operator = body.operator.strip()[:64] or "owner"
    args = ["close", "--symbol", symbol, "--env", env, "--data-dir", str(_data_dir(request)),
            "--operator", operator]
    if body.reason:
        args += ["--reason", body.reason]
    if env == "mainnet":
        args.append("--confirm-live")
    return await _run("close", env, symbol, args, CLOSE_TIMEOUT_S)


@router.post("/experimental/{env}/flatten")
async def experimental_flatten(request: Request, env: str, body: FlattenBody) -> JSONResponse:
    env = _env(env)
    if body.confirm.strip() != FLATTEN_CONFIRMATION:
        raise HTTPException(status_code=422, detail=f"CONFIRMATION_MISMATCH: type {FLATTEN_CONFIRMATION} to flatten")
    args = ["flatten", "--env", env, "--data-dir", str(_data_dir(request)), "--operator", body.operator,
            "--reason", body.reason or "OMS 全部平仓"]
    if env == "mainnet":
        args.append("--confirm-live")
    return await _run("flatten", env, None, args, FLATTEN_TIMEOUT_S)
