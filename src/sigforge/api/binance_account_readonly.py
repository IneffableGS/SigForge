"""Read-only Binance USDⓈ-M account view for the /api bridge (owner-approved).

Every venue call goes through
:class:`sigforge.application.futures_preflight.FuturesReadOnlyAccountClient`,
whose ``_signed_get`` refuses any path outside its read-only allowlist
(``/fapi/v2/account``, ``/fapi/v1/positionSide/dual``, ``/fapi/v2/positionRisk``,
plus the income/time endpoints of its base class) before a socket is opened,
and whose transport issues HTTP ``GET`` only. Nothing here can place, change or
cancel an order, change leverage or switch position mode.

Shapes follow master ``BinanceService.getAccountInfo`` / ``testConnectivity``
with these deliberate differences:

* no credentials / any failure -> ``authenticated: false`` plus ``reason`` and
  ``authError``; balances are ``null`` (master returns ``0``), never a fake
  balance; nothing raises to the route;
* ``apiKeyMasked`` carries the SHA-256 fingerprint prefix, never key characters;
* IPs are only reported when Binance itself names one (``request ip: ...``) or
  a public IP service answered - master's hard-coded IPs are not reproduced.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from typing import Any, Callable, Mapping

from sigforge.api.binance_market_contracts import to_float, to_int
from sigforge.application.binance_funding_income import (
    BinanceCredentials,
    BinanceIncomeError,
    _default_transport,
)
from sigforge.application.futures_preflight import FuturesReadOnlyAccountClient

#: The only client methods the bridge may call (all signed GETs).
READ_ONLY_ACCOUNT_METHODS = ("fetch_account", "fetch_position_mode", "fetch_position_risk")

ACCOUNT_SOURCE = "binance-fapi-signed-read-only"
ACCOUNT_TIMEOUT_S = 10.0

# Looked up at call time so tests can replace the socket layer.
_http_get_transport: Callable[[str, Mapping[str, str], float], tuple[int, str]] = _default_transport

_IP_RE = re.compile(r"request ip:\s*([0-9a-fA-F.:]+)", re.IGNORECASE)


class RecordingTransport:
    """Wraps the GET-only transport; remembers called paths and the last error body.

    The base client reduces a non-200 reply to ``http <status>``; the Binance
    error ``code``/``msg`` (e.g. ``-2015 ... request ip: x``) is kept here so the
    UI diagnostics can show it. Only the URL path is recorded (no query/signature).
    """

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.last_error_body: str | None = None

    def __call__(self, url: str, headers: Mapping[str, str], timeout_s: float) -> tuple[int, str]:
        self.paths.append(urllib.parse.urlsplit(url).path)
        status, body = _http_get_transport(url, headers, timeout_s)
        if status != 200:
            self.last_error_body = body
        return status, body

    def binance_error(self) -> tuple[int | None, str | None]:
        if not self.last_error_body:
            return None, None
        try:
            payload = json.loads(self.last_error_body)
        except (TypeError, ValueError):
            return None, None
        if not isinstance(payload, dict):
            return None, None
        msg = payload.get("msg")
        return to_int(payload.get("code")), (str(msg) if msg is not None else None)


def build_account_client(
    credentials: BinanceCredentials, transport: RecordingTransport
) -> FuturesReadOnlyAccountClient:
    return FuturesReadOnlyAccountClient(
        credentials=credentials,
        timeout_s=ACCOUNT_TIMEOUT_S,
        max_retries=0,
        transport=transport,
    )


def api_key_masked(credentials: BinanceCredentials | None) -> str:
    return f"sha256:{credentials.fingerprint}" if credentials is not None else ""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _diagnostic_help(code: int | None, rejected_ip: str | None, message: str | None) -> str:
    if code == -2015:
        ip = rejected_ip or "unknown"
        return (
            f"币安返回 -2015 错误 (API Key、IP 白名单或权限不足)。币安实际检测到的请求出口 IP 为: {ip}。"
            "请在币安「API 管理」中将该 IP 添加至白名单，并确保勾选「允许读取」与「允许合约」权限。"
        )
    if code is None and message:
        return f"连接币安失败: {message}"
    return f"Binance returned code {code}: {message}"


def _unauthenticated(
    *,
    credentials: BinanceCredentials | None,
    connected: bool,
    reason: str,
    code: int | None,
    message: str,
    rejected_ip: str | None = None,
    diagnostic_help: str | None = None,
) -> dict[str, Any]:
    auth_error: dict[str, Any] = {
        "code": code,
        "message": message,
        "diagnosticHelp": diagnostic_help or _diagnostic_help(code, rejected_ip, message),
    }
    if rejected_ip:
        auth_error["exactRejectedIp"] = rejected_ip
    return {
        "connected": connected,
        "authenticated": False,
        "reason": reason,
        "totalWalletBalance": None,
        "availableBalance": None,
        "totalMarginBalance": None,
        "totalUnrealizedProfit": None,
        "canTrade": False,
        "positions": [],
        "serverTime": _now_ms(),
        "outboundIp": rejected_ip,
        "exactRejectedIp": rejected_ip,
        "allDetectedIps": [rejected_ip] if rejected_ip else [],
        "apiKeyMasked": api_key_masked(credentials),
        "hasApiKey": credentials is not None,
        "positionMode": None,
        "dualSidePosition": None,
        "authError": auth_error,
        "environment": "mainnet",
        "readOnly": True,
        "source": ACCOUNT_SOURCE,
    }


def not_configured_account() -> dict[str, Any]:
    return _unauthenticated(
        credentials=None,
        connected=False,
        reason="CREDENTIALS_NOT_CONFIGURED",
        code=None,
        message="Binance mainnet read-only credentials are not configured (BINANCE_API_KEY / BINANCE_API_SECRET).",
        diagnostic_help="请在运行 SigForge 的环境中设置 BINANCE_API_KEY 和 BINANCE_API_SECRET（只读权限即可）。",
    )


def rate_limited_account(credentials: BinanceCredentials | None, until_s: float, reason: str | None) -> dict[str, Any]:
    """The account view while Binance limits this IP: nothing was requested (it would extend the ban)."""
    from datetime import datetime, timezone

    until = datetime.fromtimestamp(until_s, timezone.utc)
    payload = _unauthenticated(
        credentials=credentials,
        connected=True,
        reason="RATE_LIMIT:local_hold",
        code=-1003,
        message=f"Binance limited this IP until {until.isoformat(timespec='seconds')}; not requested meanwhile. {reason or ''}".strip(),
        diagnostic_help=(
            f"币安对本机出口 IP 限频或封禁，至 {until.astimezone().strftime('%H:%M:%S')}（本地时间）解除；"
            "期间后端不再请求币安，以免封禁被延长。"
        ),
    )
    payload["rateLimitedUntil"] = until.isoformat(timespec="seconds")
    return payload


def _failure(
    exc: Exception, credentials: BinanceCredentials, transport: RecordingTransport
) -> dict[str, Any]:
    code, msg = transport.binance_error()
    http_status = getattr(exc, "http_status", None)
    kind = getattr(exc, "kind", type(exc).__name__)
    rejected_ip = None
    if msg:
        match = _IP_RE.search(msg)
        rejected_ip = match.group(1) if match else None
    return _unauthenticated(
        credentials=credentials,
        connected=http_status is not None,
        reason=f"{kind}" + (f":http_{http_status}" if http_status is not None else ""),
        code=code if code is not None else http_status,
        message=msg or str(getattr(exc, "message", None) or exc),
        rejected_ip=rejected_ip,
    )


def _position_from_risk(row: Mapping[str, Any]) -> dict[str, Any]:
    margin_type = row.get("marginType")
    return {
        "symbol": row.get("symbol"),
        "positionAmt": to_float(row.get("positionAmt")),
        "entryPrice": to_float(row.get("entryPrice")),
        "markPrice": to_float(row.get("markPrice")),
        "unrealizedProfit": to_float(row.get("unRealizedProfit", row.get("unrealizedProfit"))),
        "liquidationPrice": to_float(row.get("liquidationPrice")),
        "leverage": to_int(row.get("leverage")),
        "marginType": str(margin_type).upper() if margin_type is not None else None,
        "isolatedMargin": to_float(row.get("isolatedMargin")),
        "positionSide": row.get("positionSide"),
    }


def _position_from_account(row: Mapping[str, Any]) -> dict[str, Any]:
    isolated = row.get("isolated")
    return {
        "symbol": row.get("symbol"),
        "positionAmt": to_float(row.get("positionAmt")),
        "entryPrice": to_float(row.get("entryPrice")),
        # /fapi/v2/account rows carry neither; null instead of master's 0.
        "markPrice": None,
        "unrealizedProfit": to_float(row.get("unrealizedProfit")),
        "liquidationPrice": None,
        "leverage": to_int(row.get("leverage")),
        "marginType": None if isolated is None else ("ISOLATED" if isolated else "CROSS"),
        "isolatedMargin": to_float(row.get("isolatedMargin")),
        "positionSide": row.get("positionSide"),
    }


def _open(rows: Any) -> list[Mapping[str, Any]]:
    out = []
    for row in rows or []:
        if isinstance(row, Mapping) and abs(to_float(row.get("positionAmt")) or 0.0) > 0:
            out.append(row)
    return out


def read_account(
    credentials: BinanceCredentials | None,
    *,
    client_factory: Callable[[BinanceCredentials, RecordingTransport], Any] = build_account_client,
) -> dict[str, Any]:
    """Blocking read-only account snapshot in master's ``BinanceAccountInfo`` shape."""
    if credentials is None:
        return not_configured_account()
    transport = RecordingTransport()
    try:
        client = client_factory(credentials, transport)
        account = client.fetch_account()
    except Exception as exc:  # noqa: BLE001 - every failure becomes authenticated:false
        return _failure(exc, credentials, transport)

    position_mode_error = None
    try:
        dual: bool | None = bool(client.fetch_position_mode())
    except Exception as exc:  # noqa: BLE001 - unknown stays unknown
        dual = None
        position_mode_error = str(getattr(exc, "kind", type(exc).__name__))

    positions_source = "positionRisk"
    try:
        positions = [_position_from_risk(r) for r in _open(client.fetch_position_risk())]
    except Exception:  # noqa: BLE001 - fall back to the account rows
        positions_source = "account"
        positions = [_position_from_account(r) for r in _open(account.get("positions"))]

    can_trade = account.get("canTrade")
    payload = {
        "connected": True,
        "authenticated": True,
        "reason": None,
        "totalWalletBalance": to_float(account.get("totalWalletBalance")),
        "availableBalance": to_float(account.get("availableBalance")),
        "totalMarginBalance": to_float(account.get("totalMarginBalance")),
        "totalUnrealizedProfit": to_float(account.get("totalUnrealizedProfit")),
        "canTrade": can_trade if isinstance(can_trade, bool) else None,
        "positions": positions,
        "positionsSource": positions_source,
        "serverTime": _now_ms(),
        "outboundIp": None,
        "exactRejectedIp": None,
        "allDetectedIps": [],
        "apiKeyMasked": api_key_masked(credentials),
        "apiKeyFingerprint": credentials.fingerprint,
        "hasApiKey": True,
        "positionMode": None if dual is None else ("HEDGE" if dual else "ONE_WAY"),
        "dualSidePosition": dual,
        "environment": "mainnet",
        "readOnly": True,
        "source": ACCOUNT_SOURCE,
    }
    if position_mode_error:
        payload["positionModeError"] = position_mode_error
    return payload


def probe_futures_account(
    credentials: BinanceCredentials | None,
    *,
    client_factory: Callable[[BinanceCredentials, RecordingTransport], Any] = build_account_client,
) -> tuple[dict[str, Any], str | None]:
    """Signed read-only ``/fapi/v2/account`` probe -> (futuresStatus, rejected ip)."""
    if credentials is None:
        return {"ok": False, "code": None, "message": "credentials not configured", "probed": False}, None
    transport = RecordingTransport()
    try:
        client_factory(credentials, transport).fetch_account()
    except BinanceIncomeError as exc:
        code, msg = transport.binance_error()
        match = _IP_RE.search(msg) if msg else None
        return (
            {
                "ok": False,
                "code": code if code is not None else exc.http_status,
                "message": msg or exc.message,
                "kind": exc.kind,
                "probed": True,
            },
            match.group(1) if match else None,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "code": None, "message": type(exc).__name__, "kind": "UNEXPECTED_ERROR", "probed": True}, None
    return {"ok": True, "code": None, "message": None, "probed": True}, None


# --------------------------------------------------------------- leverage brackets

#: Signed USER_DATA GET: the account's notional tiers per symbol. Reading only;
#: changing leverage (``POST /fapi/v1/leverage``) stays outside every allowlist.
LEVERAGE_BRACKET_PATH = "/fapi/v1/leverageBracket"
LEVERAGE_BRACKET_SOURCE = "binance-fapi-signed-leverageBracket"


class LeverageBracketReadOnlyClient(FuturesReadOnlyAccountClient):
    """The read-only account client plus the leverage-bracket query (GET only)."""

    _read_only_endpoints = FuturesReadOnlyAccountClient._read_only_endpoints + (LEVERAGE_BRACKET_PATH,)

    def fetch_leverage_brackets(self, symbol: str) -> Any:
        return self._signed_get(LEVERAGE_BRACKET_PATH, {"symbol": symbol})


def build_bracket_client(
    credentials: BinanceCredentials, transport: RecordingTransport
) -> LeverageBracketReadOnlyClient:
    return LeverageBracketReadOnlyClient(
        credentials=credentials,
        timeout_s=ACCOUNT_TIMEOUT_S,
        max_retries=0,
        transport=transport,
    )


class LeverageBracketError(RuntimeError):
    """The brackets could not be read or were malformed (never replaced by a guess)."""


def parse_leverage_brackets(payload: Any, symbol: str) -> list[dict[str, Any]]:
    """Binance ``[{symbol, brackets: [...]}]`` (or one object) -> the symbol's tiers, bracket order.

    Each tier: ``bracket``, ``initialLeverage`` (the maximum leverage inside the tier),
    ``notionalFloor`` / ``notionalCap`` (USDT) and ``maintMarginRatio``. Raises
    :class:`LeverageBracketError` when the symbol is missing or any tier is malformed.
    """
    rows = payload if isinstance(payload, list) else [payload]
    for row in rows:
        if not isinstance(row, Mapping) or str(row.get("symbol") or "") != symbol:
            continue
        tiers = []
        for raw in row.get("brackets") or []:
            if not isinstance(raw, Mapping):
                raise LeverageBracketError("MALFORMED_TIER")
            tier = {
                "bracket": to_int(raw.get("bracket")),
                "initialLeverage": to_int(raw.get("initialLeverage")),
                "notionalFloor": to_float(raw.get("notionalFloor")),
                "notionalCap": to_float(raw.get("notionalCap")),
                "maintMarginRatio": to_float(raw.get("maintMarginRatio")),
            }
            if (
                tier["bracket"] is None
                or tier["initialLeverage"] is None
                or tier["initialLeverage"] < 1
                or tier["notionalFloor"] is None
                or tier["notionalCap"] is None
                or tier["notionalCap"] <= tier["notionalFloor"]
            ):
                raise LeverageBracketError("MALFORMED_TIER")
            tiers.append(tier)
        if not tiers:
            raise LeverageBracketError("NO_TIERS")
        return sorted(tiers, key=lambda t: t["bracket"])
    raise LeverageBracketError("SYMBOL_NOT_IN_RESPONSE")


def read_leverage_brackets(
    credentials: BinanceCredentials,
    symbol: str,
    *,
    client_factory: Callable[[BinanceCredentials, RecordingTransport], Any] = build_bracket_client,
) -> list[dict[str, Any]]:
    """Blocking signed read of one symbol's tiers; raises :class:`LeverageBracketError` on any failure."""
    transport = RecordingTransport()
    try:
        payload = client_factory(credentials, transport).fetch_leverage_brackets(symbol)
    except BinanceIncomeError as exc:
        code, msg = transport.binance_error()
        detail = f"{code} {msg}" if code is not None else exc.message
        raise LeverageBracketError(f"{exc.kind}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001 - reported, never guessed
        raise LeverageBracketError(type(exc).__name__) from exc
    return parse_leverage_brackets(payload, symbol)
