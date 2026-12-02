"""Experimental live trader of the H-LOWVOL-1W book (实验交易器; owner exception
``EXPERIMENTAL-LIVE-2026-11-04``, option A, ``docs/governance/2026-11-04-experimental-live-exception.md``).

An explicitly authorized exception to "real orders only via POST /trade": the production chain
trades single symbols with stops and cannot rebalance a weekly long-short book by differences,
so this small, separate trader does, inside the signed scope
(``docs/governance/2026-11-04-experimental-live-exception.json``):

- every call re-reads the scope: owner-approved, unexpired, environment allowed (demo / mainnet);
- gross notional <= ``gross_cap_usdt``, each symbol <= ``per_symbol_cap_usdt``; excluded symbols
  never traded; a symbol with a position the trader did not open is never touched;
- positions are opened on ISOLATED margin at ``symbol_leverage`` (set before opening), so a loss
  is bounded by the margin posted, never the rest of the account;
- only the differences to the target are traded, reductions before increases, quantities rounded
  down to the venue step, increases below the venue minimum skipped (never rounded up);
- a ``STOP`` file in the state directory refuses any new risk (flattening stays possible);
  ``stop_reached`` turns a cumulative loss of ``cumulative_stop_usdt`` into a full flatten;
- the backend Kill Switch (HG-EXP-KILL-1110, CHG-2026-11-064): where the scope names its store (``kill_switch``),
  ``read_kill_switch`` reads the persisted safety snapshot read only, and any state but normal, or a store that
  cannot be read, refuses new risk exactly like ``STOP``; closing never reads it. The trader never writes or
  creates the store, so resuming is the Kill Switch's own resume;
- every order carries ``<client_order_prefix>-...`` and is appended to ``ledger.jsonl``; an order
  failure stops the plan (no retry loop);
- closing never depends on the scope being unexpired (CHG-2026-11-040): ``load_scope(allow_expired=True)`` serves
  the reduce-only paths (the monitor, ``flatten``, the event guard); new risk still needs an unexpired scope;
- the venue is reached directly; when a connection fails (it did at times on 2026-11-05/06), the call goes once
  through ``fallback_request`` (the configured local proxy), alternating up to four attempts (CHG-2026-11-049),
  an order only after looking it up by its client order id, so it is never sent twice; a timestamp the venue
  refuses (-1021) resyncs the clock to the venue once.

The governance ``security_boundary`` check allows order calls in this file only while the scope
is approved and unexpired (``scope_is_active``).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any

from sigforge.application.sleeves import parse_sleeves
from sigforge.application.universe_quality import DailyBar, parse_universe_quality
from sigforge.layer5_execution.risk.leverage_engine import ABSOLUTE_MAX_LEVERAGE, VenueLeverageBracket

# HG-UNATTENDED-1105 (CHG-2026-11-022): the 2026-11-05 scope supersedes the 2026-11-04 one (kept as the record).
SCOPE_PATH = Path("docs/governance/2026-11-05-experimental-live-unattended-scope.json")
SYMBOL_NOT_OPEN = -4140  # venue: "Invalid symbol status for opening position"
_ROOT = Path(__file__).resolve().parents[3]
Request = Callable[[str, str, Mapping[str, str]], tuple[int, str]]


class ExperimentalLiveError(RuntimeError):
    def __init__(self, code: str, detail: str = "", *, venue_code: int | None = None) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.venue_code = venue_code


@dataclass(frozen=True)
class ExperimentalScope:
    exception_id: str
    approved_by: str
    approved_at: datetime
    expires_at: datetime
    environments: tuple[str, ...]
    rule: str
    venue: str
    equity_usdt: float
    gross_cap_usdt: float
    per_symbol_cap_usdt: float
    symbol_leverage: int
    margin_type: str
    excluded_symbols: tuple[str, ...]
    cumulative_stop_usdt: float
    plan_ttl_minutes: int
    client_order_prefix: str
    mainnet_requires_owner_approval_per_rebalance: bool = True
    # HG-UNATTENDED-1105: the risk envelope of unattended runs (None = the limit is not part of the scope)
    mainnet_unattended: bool = False
    unattended_requires_prior_attended_rebalance: bool = True
    warning_loss_usdt: float | None = None
    max_run_notional_usdt: float | None = None
    max_run_orders: int | None = None
    max_price_deviation: float | None = None
    consecutive_failure_limit: int | None = None
    monitor_max_age_minutes: int | None = None
    margin_buffer: float = 1.2
    # owner 2026-11-06 (CHG-2026-11-030): the book is sized to this ex-ante annual volatility x equity, never
    # above gross_cap_usdt (None = the fixed gross cap)
    target_annual_vol: float | None = None
    # the ex-ante estimate times this calibration factor (realized / predicted weekly volatility of the book)
    risk_multiplier: float = 1.0
    # CHG-2026-11-032: the strategies of the staged-capital ladder (application/sleeves.SleeveSpec); empty = the
    # single legacy book
    sleeves: tuple[Any, ...] = ()
    # HG-EXP-KILL-1110 (CHG-2026-11-064): the backend Kill Switch new risk obeys; None = the scope names none
    kill_switch: KillSwitchSpec | None = None
    # Dynamic weekly rebalance ceiling (up to 37x when explicitly enabled in scope)
    max_symbol_leverage: int | None = None
    # Universe & per-symbol dynamic leverage mode (owner 2026-11-29, CHG-2026-11-070)
    universe_source: str = "crypto_index_20"
    dynamic_leverage: bool = False
    # Owner 2026-11-30: council names still have to pass liquidity, range and wick gates (None = no extra gate)
    universe_quality: Any = None
    # When the last completed or the forming daily range exceeds this, leverage is at most intraday_range_max_leverage
    intraday_range_trigger: float | None = None
    intraday_range_max_leverage: int | None = None

    def is_expired(self, now: datetime) -> bool:
        return now.astimezone(timezone.utc) >= self.expires_at


# ---------------------------------------------------------------- backend Kill Switch (read only)

KILL_SWITCH_NORMAL, KILL_SWITCH_STOPPED, KILL_SWITCH_UNREADABLE = "normal", "stopped", "unreadable"
KILL_SWITCH_ON_UNREADABLE = "no_new_risk"  # owner decision 4: a store that cannot be read stops new risk
_SAFETY_STATE_KEY = "safety_state"  # layer5_execution/safety/store.py writes the snapshot under this app_state key
_SAFETY_SCHEMA_VERSIONS = frozenset({"1"})  # SafetySnapshot.schema_version values this reader knows


@dataclass(frozen=True)
class KillSwitchSpec:
    """Where the Kill Switch new risk obeys is stored: a path, absolute or relative to the repository root."""

    store: str
    on_unreadable: str = KILL_SWITCH_ON_UNREADABLE


@dataclass(frozen=True)
class KillSwitchReading:
    state: str  # normal / stopped / unreadable
    detail: str
    store: str
    read_at: str

    @property
    def blocks_new_risk(self) -> bool:
        return self.state != KILL_SWITCH_NORMAL

    def to_dict(self) -> dict[str, Any]:
        return {"state": self.state, "detail": self.detail, "store": self.store, "read_at": self.read_at}


def parse_kill_switch(raw: Any) -> KillSwitchSpec | None:
    """The scope's ``kill_switch`` (absent: None, today's behaviour); a malformed one raises ``ValueError``."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping) or not str(raw.get("store") or "").strip():
        raise ValueError("kill_switch needs a store")
    on_unreadable = str(raw.get("on_unreadable", KILL_SWITCH_ON_UNREADABLE))
    if on_unreadable != KILL_SWITCH_ON_UNREADABLE:  # the only behaviour the owner approved (fail-closed)
        raise ValueError(f"kill_switch.on_unreadable must be {KILL_SWITCH_ON_UNREADABLE!r}, not {on_unreadable!r}")
    return KillSwitchSpec(store=str(raw["store"]).strip(), on_unreadable=on_unreadable)


def kill_switch_path(spec: KillSwitchSpec, *, root: Path | str = _ROOT) -> Path:
    path = Path(spec.store)
    return path if path.is_absolute() else Path(root) / path


def read_kill_switch(spec: KillSwitchSpec, *, now: datetime, root: Path | str = _ROOT,
                     timeout_s: float = 5.0) -> KillSwitchReading:
    """The persisted Kill Switch, read only: ``normal`` only when the snapshot is NORMAL with neither the kill
    switch nor a flatten in progress; anything else is ``stopped``; a store that is missing, damaged, of an unknown
    version or locked beyond ``timeout_s`` is ``unreadable``. Never writes or creates the store (a missing store
    must not become "normal"), never instantiates the safety state machine (it writes on construction)."""
    from sigforge.layer5_execution.safety.state import SafetySnapshot, SafetyState

    path = kill_switch_path(spec, root=root)
    at = now.astimezone(timezone.utc).isoformat()

    def reading(state: str, detail: str) -> KillSwitchReading:
        return KillSwitchReading(state=state, detail=detail, store=str(path), read_at=at)

    if not path.is_file():
        return reading(KILL_SWITCH_UNREADABLE, "store missing")
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=timeout_s)
        try:
            row = conn.execute("SELECT value FROM app_state WHERE key = ?", (_SAFETY_STATE_KEY,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return reading(KILL_SWITCH_UNREADABLE, f"{type(exc).__name__}: {exc}")
    if row is None:
        return reading(KILL_SWITCH_UNREADABLE, "no safety_state in the store")
    try:
        raw = json.loads(row[0])
        if not isinstance(raw, dict):
            raise ValueError("the safety_state is not an object")
        version = str(raw.get("schema_version", "1"))
        if version not in _SAFETY_SCHEMA_VERSIONS:
            return reading(KILL_SWITCH_UNREADABLE, f"unknown schema_version {version!r}")
        snapshot = SafetySnapshot.from_dict(raw)
    except (TypeError, ValueError) as exc:
        return reading(KILL_SWITCH_UNREADABLE, f"{type(exc).__name__}: {exc}")
    if snapshot.state == SafetyState.NORMAL and not snapshot.kill_switch and not snapshot.flatten_active:
        return reading(KILL_SWITCH_NORMAL, "normal")
    why = [f"state {snapshot.state.value}"] + (["kill switch on"] if snapshot.kill_switch else []) \
        + (["flatten in progress"] if snapshot.flatten_active else [])
    reason = f" ({snapshot.last_reason})" if snapshot.last_reason else ""
    return reading(KILL_SWITCH_STOPPED, ", ".join(why) + reason)


def _read_scope(path: Path | str, root: Path) -> dict[str, Any]:
    full = Path(path) if Path(path).is_absolute() else root / path
    try:
        return json.loads(full.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExperimentalLiveError("SCOPE_MISSING", str(full)) from exc


def _opt(raw: Mapping[str, Any], key: str, kind: type) -> Any:
    return None if raw.get(key) is None else kind(raw[key])


def _parse_universe_quality(raw: Any) -> Any:
    return parse_universe_quality(raw)


def _intraday_cap(raw: Mapping[str, Any]) -> tuple[float | None, int | None]:
    body = raw.get("intraday_leverage_cap")
    if body is None:
        return None, None
    if not isinstance(body, Mapping):
        raise ValueError("intraday_leverage_cap must be an object")
    trigger, cap = float(body["range"]), int(body["max_leverage"])
    if not 0 < trigger < 1 or not 1 <= cap <= ABSOLUTE_MAX_LEVERAGE:
        raise ValueError(f"intraday_leverage_cap range {trigger} leverage {cap}")
    return trigger, cap


def load_scope(path: Path | str = SCOPE_PATH, *, now: datetime, environment: str,
               root: Path | str = _ROOT, allow_expired: bool = False) -> ExperimentalScope:
    """The signed scope. ``allow_expired``: for reduce-only paths only (closing never needs an unexpired scope)."""
    raw = _read_scope(path, Path(root))
    try:
        range_trigger, range_cap = _intraday_cap(raw)
        scope = ExperimentalScope(
            exception_id=str(raw["exception_id"]), approved_by=str(raw["approved_by"]),
            approved_at=datetime.fromisoformat(raw["approved_at"]), expires_at=datetime.fromisoformat(raw["expires_at"]),
            environments=tuple(raw["environments"]), rule=str(raw["rule"]), venue=str(raw["venue"]),
            equity_usdt=float(raw["equity_usdt"]), gross_cap_usdt=float(raw["gross_cap_usdt"]),
            per_symbol_cap_usdt=float(raw["per_symbol_cap_usdt"]), symbol_leverage=int(raw["symbol_leverage"]),
            margin_type=str(raw["margin_type"]), excluded_symbols=tuple(raw["excluded_symbols"]),
            cumulative_stop_usdt=float(raw["cumulative_stop_usdt"]), plan_ttl_minutes=int(raw["plan_ttl_minutes"]),
            client_order_prefix=str(raw["client_order_prefix"]),
            mainnet_requires_owner_approval_per_rebalance=bool(raw.get("mainnet_requires_owner_approval_per_rebalance",
                                                                       True)),
            mainnet_unattended=bool(raw.get("mainnet_unattended", False)),
            unattended_requires_prior_attended_rebalance=bool(raw.get("unattended_requires_prior_attended_rebalance",
                                                                      True)),
            warning_loss_usdt=_opt(raw, "warning_loss_usdt", float),
            max_run_notional_usdt=_opt(raw, "max_run_notional_usdt", float),
            max_run_orders=_opt(raw, "max_run_orders", int),
            max_price_deviation=_opt(raw, "max_price_deviation", float),
            consecutive_failure_limit=_opt(raw, "consecutive_failure_limit", int),
            monitor_max_age_minutes=_opt(raw, "monitor_max_age_minutes", int),
            target_annual_vol=_opt(raw, "target_annual_vol", float),
            risk_multiplier=float(raw.get("risk_multiplier", 1.0)),
            sleeves=parse_sleeves(raw.get("sleeves")),
            margin_buffer=float(raw.get("margin_buffer", 1.2)),
            kill_switch=parse_kill_switch(raw.get("kill_switch")),
            max_symbol_leverage=_opt(raw, "max_symbol_leverage", int),
            universe_source=str(raw.get("universe_source") or "crypto_index_20"),
            dynamic_leverage=bool(raw.get("dynamic_leverage", False)),
            universe_quality=_parse_universe_quality(raw.get("universe_quality")),
            intraday_range_trigger=range_trigger,
            intraday_range_max_leverage=range_cap)
    except (KeyError, TypeError, ValueError) as exc:
        raise ExperimentalLiveError("SCOPE_MALFORMED", str(exc)) from exc
    if not scope.approved_by.strip():
        raise ExperimentalLiveError("SCOPE_NOT_APPROVED")
    if scope.is_expired(now) and not allow_expired:
        raise ExperimentalLiveError("SCOPE_EXPIRED", scope.expires_at.isoformat())
    if environment not in scope.environments:
        raise ExperimentalLiveError("ENVIRONMENT_NOT_IN_SCOPE", environment)
    eff_lev_cap = min(
        ABSOLUTE_MAX_LEVERAGE,
        scope.max_symbol_leverage if scope.max_symbol_leverage is not None else 3,
    )
    if scope.intraday_range_max_leverage is not None and scope.intraday_range_max_leverage > eff_lev_cap:
        raise ExperimentalLiveError("SCOPE_UNSAFE", "intraday leverage cap above the scope ceiling")
    if scope.margin_type != "ISOLATED" or eff_lev_cap < 1 or not 1 <= scope.symbol_leverage <= eff_lev_cap:
        raise ExperimentalLiveError(
            "SCOPE_UNSAFE",
            f"isolated margin and leverage 1..{eff_lev_cap} required",
        )
    return scope


def scope_is_active(path: Path | str = SCOPE_PATH, *, now: datetime, root: Path | str = _ROOT) -> bool:
    try:
        raw = _read_scope(path, Path(root))
        return bool(str(raw.get("approved_by", "")).strip()) and now < datetime.fromisoformat(raw["expires_at"])
    except (ExperimentalLiveError, KeyError, ValueError):
        return False


# ---------------------------------------------------------------- venue client


def _open(opener: urllib.request.OpenerDirector, method: str, url: str,
          headers: Mapping[str, str]) -> tuple[int, str]:
    request = urllib.request.Request(url, headers=dict(headers), method=method)
    try:
        with opener.open(request, timeout=20) as response:
            return int(response.status), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", "replace")


def _default_request(method: str, url: str, headers: Mapping[str, str]) -> tuple[int, str]:
    """Direct: no proxy, whatever the environment says."""
    return _open(urllib.request.build_opener(urllib.request.ProxyHandler({})), method, url, headers)


def proxy_request(proxy_url: str) -> Request:
    """The second route: through an HTTP(S) proxy (``data_proxy`` in ``config/sigforge.yaml``)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    return lambda method, url, headers: _open(opener, method, url, headers)


TIMESTAMP_OUTSIDE_WINDOW = -1021
ORDER_DOES_NOT_EXIST = -2013
LOOKUP_WAIT_SECONDS = 2.0  # an order sent on a failed connection may still be in flight
# 2026-11-06 (measured): fapi.binance.com answered 1 of 15 direct and 7 of 15 through the proxy
ROUTE_ATTEMPTS = 4


@dataclass(frozen=True)
class SymbolFilter:
    step: Decimal
    min_qty: Decimal
    min_notional: float
    status: str = "TRADING"
    tick: Decimal = Decimal(0)  # PRICE_FILTER tickSize: the grid of trigger prices


@dataclass(frozen=True)
class VenuePosition:
    symbol: str
    amount: float  # signed
    position_side: str  # BOTH (one-way), LONG / SHORT (hedge)
    unrealized_usdt: float
    mark_price: float = 0.0
    entry_price: float = 0.0
    liquidation_price: float = 0.0
    isolated_margin: float = 0.0
    leverage: int = 0


class ExperimentalFuturesClient:
    """Signed USD-M client; ``request`` is injectable (tests never reach the network)."""

    def __init__(self, *, api_key: str, api_secret: str, base_url: str, request: Request | None = None,
                 clock_ms: Callable[[], int] | None = None, recv_window_ms: int = 5000,
                 fallback_request: Request | None = None, sleep: Callable[[float], None] | None = None) -> None:
        import time

        self._key, self._secret = api_key, api_secret
        self._base = base_url.rstrip("/")
        self._request = request or _default_request
        self._fallback = fallback_request
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._sleep = sleep or time.sleep
        self._recv = recv_window_ms
        self._offset_ms = 0  # venue time - local time, set when the venue refuses a timestamp
        self.route_stats: Counter[str] = Counter()  # <route>_ok / <route>_fail per call (the monitor records them)

    def __repr__(self) -> str:  # never render credentials
        return f"ExperimentalFuturesClient(base_url={self._base!r})"

    def _send(self, request: Request, method: str, path: str, params: Mapping[str, Any] | None,
              signed: bool) -> Any:
        query = {k: params[k] for k in sorted(params or {}) if params[k] is not None}
        headers: dict[str, str] = {}
        if signed:
            query["recvWindow"] = self._recv
            query["timestamp"] = int(self._clock_ms()) + self._offset_ms
            encoded = urllib.parse.urlencode(query)
            signature = hmac.new(self._secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
            url = f"{self._base}{path}?{encoded}&signature={signature}"
            headers["X-MBX-APIKEY"] = self._key
        else:
            url = f"{self._base}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        status, body = request(method, url, headers)
        try:
            data = json.loads(body) if body else None
        except ValueError:
            data = None
        if status != 200:
            code = data.get("code") if isinstance(data, dict) else None
            raise ExperimentalLiveError(f"HTTP_{status}", str(data)[:200], venue_code=code)
        return data

    def _on(self, request: Request, method: str, path: str, params: Mapping[str, Any] | None, signed: bool) -> Any:
        try:
            return self._send(request, method, path, params, signed)
        except ExperimentalLiveError as exc:  # refused, never executed: safe to send again once
            if not signed or exc.venue_code != TIMESTAMP_OUTSIDE_WINDOW:
                raise
            server = self._send(request, "GET", "/fapi/v1/time", None, False)["serverTime"]
            self._offset_ms = int(server) - int(self._clock_ms())
            return self._send(request, method, path, params, signed)

    def _counted(self, name: str, request: Request, method: str, path: str, params: Mapping[str, Any] | None,
                 signed: bool) -> Any:
        try:
            out = self._on(request, method, path, params, signed)
        except OSError:
            self.route_stats[f"{name}_fail"] += 1
            raise
        self.route_stats[f"{name}_ok"] += 1
        return out

    def _call(self, method: str, path: str, params: Mapping[str, Any] | None = None, *, signed: bool = True) -> Any:
        """Direct first; with a second route, up to ``ROUTE_ATTEMPTS`` attempts alternating the two (a failed
        connection returned nothing). An order is looked up by its client id before it is sent again, so it is
        never sent twice; an exit order is never sent again (the trader cancels the symbol's and places anew)."""
        if self._fallback is None:
            return self._counted("direct", self._request, method, path, params, signed)
        routes = (("direct", self._request), ("fallback", self._fallback))
        errors: list[str] = []
        for i in range(ROUTE_ATTEMPTS):
            name, request = routes[i % 2]
            try:
                if i and method == "POST" and path == "/fapi/v1/order":
                    self._sleep(LOOKUP_WAIT_SECONDS)
                    try:  # did the venue get it? then it is never sent twice
                        return self._counted(name, request, "GET", "/fapi/v1/order",
                                             {"symbol": (params or {})["symbol"],
                                              "origClientOrderId": (params or {})["newClientOrderId"]}, True)
                    except ExperimentalLiveError as exc:
                        if exc.venue_code != ORDER_DOES_NOT_EXIST:
                            raise
                return self._counted(name, request, method, path, params, signed)
            except OSError as exc:
                reason = getattr(exc, "reason", exc)
                errors.append(f"{name}: {type(reason).__name__}: {reason}"[:160])
                if method == "POST" and path == "/fapi/v1/algoOrder":
                    raise ExperimentalLiveError("VENUE_UNREACHABLE", "; ".join(errors)) from exc
                if i < ROUTE_ATTEMPTS - 1:
                    self._sleep(min(float(i + 1), 3.0))
        raise ExperimentalLiveError("VENUE_UNREACHABLE", "; ".join(errors))

    def hedge_mode(self) -> bool:
        return bool(self._call("GET", "/fapi/v1/positionSide/dual")["dualSidePosition"])

    def filters(self) -> dict[str, SymbolFilter]:
        out = {}
        for s in self._call("GET", "/fapi/v1/exchangeInfo", signed=False)["symbols"]:
            f = {x["filterType"]: x for x in s.get("filters", [])}
            if "LOT_SIZE" in f:
                out[s["symbol"]] = SymbolFilter(step=Decimal(f["LOT_SIZE"]["stepSize"]),
                                                min_qty=Decimal(f["LOT_SIZE"]["minQty"]),
                                                min_notional=float((f.get("MIN_NOTIONAL") or {}).get("notional", 5)),
                                                status=str(s.get("status", "TRADING")),
                                                tick=Decimal((f.get("PRICE_FILTER") or {}).get("tickSize", "0")))
        return out

    def marks(self) -> dict[str, float]:
        return {r["symbol"]: float(r["markPrice"]) for r in self._call("GET", "/fapi/v1/premiumIndex", signed=False)}

    def positions(self) -> list[VenuePosition]:
        return [VenuePosition(
                    r["symbol"],
                    float(r["positionAmt"]),
                    r.get("positionSide", "BOTH"),
                    float(r.get("unRealizedProfit") or 0),
                    mark_price=float(r.get("markPrice") or 0),
                    entry_price=float(r.get("entryPrice") or 0),
                    liquidation_price=float(r.get("liquidationPrice") or 0),
                    isolated_margin=float(r.get("isolatedMargin") or r.get("isolatedWallet") or 0),
                    leverage=int(float(r.get("leverage") or 0)),
                )
                for r in self._call("GET", "/fapi/v2/positionRisk") if float(r["positionAmt"]) != 0]

    def available_balance_usdt(self) -> float:
        for row in self._call("GET", "/fapi/v2/balance"):
            if row.get("asset") == "USDT":
                return float(row["availableBalance"])
        raise ExperimentalLiveError("BALANCE_UNKNOWN", "no USDT row in /fapi/v2/balance")

    def wallet_balance_usdt(self) -> float:
        """The USDT wallet balance (free and posted margin; the event strategy's funding check, CHG-2026-11-038)."""
        for row in self._call("GET", "/fapi/v2/balance"):
            if row.get("asset") == "USDT":
                return float(row["balance"])
        raise ExperimentalLiveError("BALANCE_UNKNOWN", "no USDT row in /fapi/v2/balance")

    def contracts(self) -> list[dict[str, Any]]:
        """The exchangeInfo rows (public): status, contract and underlying type, onboard date of each contract."""
        return list(self._call("GET", "/fapi/v1/exchangeInfo", signed=False)["symbols"])

    def prev_daily_close(self, symbol: str) -> float:
        """Close of the last completed 1d candle (public market data)."""
        rows = self._call("GET", "/fapi/v1/klines", {"symbol": symbol, "interval": "1d", "limit": 2}, signed=False)
        if not rows or len(rows) < 2:
            raise ExperimentalLiveError("KLINES_UNAVAILABLE", symbol)
        return float(rows[-2][4])

    def daily_closes(self, symbol: str, *, limit: int = 100) -> dict[str, float]:
        """Completed UTC daily closes keyed as ``YYYY-MM-DDT00:00:00+00:00`` (matching daily_bars.db)."""
        rows = self._call("GET", "/fapi/v1/klines", {"symbol": symbol, "interval": "1d", "limit": max(2, int(limit))},
                          signed=False)
        if not rows:
            return {}
        now_ms = int(self._clock_ms()) + self._offset_ms
        out: dict[str, float] = {}
        for row in rows:
            try:
                open_ms = int(row[0])
                close_px = float(row[4])
                close_ms = int(row[6]) if len(row) > 6 else open_ms + 86_400_000 - 1
            except (IndexError, TypeError, ValueError):
                continue
            if close_px <= 0 or close_ms >= now_ms:
                continue
            day = datetime.fromtimestamp(open_ms / 1000.0, tz=timezone.utc).date().isoformat()
            out[f"{day}T00:00:00+00:00"] = close_px
        return out

    def daily_ohlc(self, symbol: str, *, limit: int = 100) -> list[DailyBar]:
        """UTC daily bars, newest last. The still-forming candle is included with ``complete=False``."""
        rows = self._call("GET", "/fapi/v1/klines", {"symbol": symbol, "interval": "1d", "limit": max(2, int(limit))},
                          signed=False)
        now_ms = int(self._clock_ms()) + self._offset_ms
        out: list[DailyBar] = []
        for row in rows or []:
            try:
                open_ms = int(row[0])
                close_ms = int(row[6]) if len(row) > 6 else open_ms + 86_400_000 - 1
                bar = DailyBar(
                    day=datetime.fromtimestamp(open_ms / 1000.0, tz=timezone.utc).date().isoformat(),
                    open=float(row[1]), high=float(row[2]), low=float(row[3]), close=float(row[4]),
                    quote_volume=float(row[7]) if len(row) > 7 else 0.0,
                    complete=close_ms < now_ms,
                )
            except (IndexError, TypeError, ValueError):
                continue
            if bar.close > 0 and bar.high >= bar.low:
                out.append(bar)
        return out

    def income(self, *, start_ms: int) -> list[dict[str, Any]]:
        return self._call("GET", "/fapi/v1/income", {"startTime": start_ms, "limit": 1000})

    def set_margin_type(self, symbol: str, margin_type: str) -> None:
        try:
            self._call("POST", "/fapi/v1/marginType", {"symbol": symbol, "marginType": margin_type})
        except ExperimentalLiveError as exc:
            if exc.venue_code != -4046:  # "No need to change margin type"
                raise

    def set_leverage(self, symbol: str, leverage: int) -> None:
        self._call("POST", "/fapi/v1/leverage", {"symbol": symbol, "leverage": leverage})

    def leverage_brackets(self, symbol: str | None = None) -> dict[str, tuple[VenueLeverageBracket, ...]]:
        """Query Binance notional & leverage brackets (``/fapi/v1/leverageBracket``)."""
        raw = self._call("GET", "/fapi/v1/leverageBracket", {"symbol": symbol} if symbol else None)
        rows = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
        out: dict[str, tuple[VenueLeverageBracket, ...]] = {}
        for row in rows:
            sym = str(row.get("symbol") or "").strip().upper()
            brackets: list[VenueLeverageBracket] = []
            for b in row.get("brackets") or []:
                brackets.append(
                    VenueLeverageBracket(
                        bracket_id=int(b.get("bracket") or 1),
                        notional_floor=Decimal(str(b.get("notionalFloor") or "0")),
                        notional_cap=Decimal(str(b.get("notionalCap") or "0")),
                        max_leverage=max(1, int(b.get("initialLeverage") or 1)),
                        maint_margin_rate=Decimal(str(b.get("maintMarginRatio") or "0.005")),
                        maint_amount=Decimal(str(b.get("cum") or "0")),
                    )
                )
            if sym and brackets:
                out[sym] = tuple(sorted(brackets, key=lambda x: x.notional_floor))
        return out

    def create_exit_order(self, *, symbol: str, kind: str, side: str, trigger_price: str,
                          client_algo_id: str) -> dict[str, Any]:
        """An exchange-side exit (CHG-2026-11-045): a conditional algo order (``/fapi/v1/algoOrder``, Binance's
        conditional-order service since 2025-12) that closes the whole position when the mark price reaches
        ``trigger_price``: ``kind`` stop -> STOP_MARKET, take -> TAKE_PROFIT_MARKET. It never opens a position
        (``closePosition``) and runs on the venue whether this machine is on or not."""
        order_type = {"stop": "STOP_MARKET", "take": "TAKE_PROFIT_MARKET"}[kind]
        return self._call("POST", "/fapi/v1/algoOrder", {
            "algoType": "CONDITIONAL", "symbol": symbol, "side": side, "type": order_type, "triggerPrice": trigger_price,
            "workingType": "MARK_PRICE", "closePosition": "true", "priceProtect": "true", "clientAlgoId": client_algo_id})

    def cancel_exit_orders(self, symbol: str) -> None:
        """Cancel every open conditional (algo) order of ``symbol`` (idempotent)."""
        self._call("DELETE", "/fapi/v1/algoOpenOrders", {"symbol": symbol})

    def create_order(self, *, symbol: str, side: str, quantity: str, position_side: str, reduce_only: bool,
                     client_order_id: str) -> dict[str, Any]:
        params = {"symbol": symbol, "side": side, "type": "MARKET", "quantity": quantity,
                  "newClientOrderId": client_order_id, "newOrderRespType": "RESULT"}
        if position_side != "BOTH":
            params["positionSide"] = position_side
        elif reduce_only:
            params["reduceOnly"] = "true"
        return self._call("POST", "/fapi/v1/order", params)


# ---------------------------------------------------------------- planning


@dataclass(frozen=True)
class OrderPlan:
    symbol: str
    side: str  # BUY / SELL
    quantity: str
    position_side: str
    reduce_only: bool
    notional_usdt: float
    purpose: str  # reduce / increase


@dataclass(frozen=True)
class RebalancePlan:
    orders: tuple[OrderPlan, ...]
    notes: tuple[str, ...]
    hedge: bool
    opens: tuple[str, ...]  # symbols opened from flat (margin type and leverage set first)
    targets_usdt: dict[str, float] = field(default_factory=dict)


def _floor(qty: float, step: Decimal) -> Decimal:
    q = (Decimal(str(abs(qty))) / step).to_integral_value(rounding=ROUND_DOWN) * step
    return q.normalize() if q else Decimal(0)


def _fmt(q: Decimal) -> str:
    return format(q, "f")


def _orders_for_side(symbol: str, current: float, target: float, *, position_side: str, hedge: bool, mark: float,
                     flt: SymbolFilter, notes: list[str]) -> list[OrderPlan]:
    """Orders moving one position (signed amount; in hedge mode one side) from ``current`` to ``target``."""
    legs: list[tuple[float, bool]] = []  # (signed quantity, reduces)
    if current and (target == 0 or (target > 0) != (current > 0)):
        legs.append((-current, True))  # close in full
        if target:
            legs.append((target, False))
    else:
        delta = target - current
        if delta:
            legs.append((delta, bool(current) and abs(target) < abs(current)))
    out = []
    for qty, reduces in legs:
        q = _floor(qty, flt.step)
        closing_in_full = reduces and abs(float(q) - abs(current)) < float(flt.step)
        notional = float(q) * mark
        if q < flt.min_qty or q == 0:
            notes.append(f"{symbol}: {qty:+.6f} rounds below the venue step, skipped")
            continue
        if notional < flt.min_notional and not closing_in_full:
            notes.append(f"{symbol}: {notional:.2f} USDT below the {flt.min_notional:g} USDT minimum order, skipped")
            continue
        out.append(OrderPlan(symbol=symbol, side="BUY" if qty > 0 else "SELL", quantity=_fmt(q),
                             position_side=position_side, reduce_only=reduces and not hedge,
                             notional_usdt=notional, purpose="reduce" if reduces else "increase"))
    return out


def plan_rebalance(client: ExperimentalFuturesClient, targets: Mapping[str, float], *, scope: ExperimentalScope,
                   own_symbols: Iterable[str]) -> RebalancePlan:
    """Orders from the current positions to ``targets`` (signed USDT notionals) inside ``scope``."""
    own = set(own_symbols)
    hedge = client.hedge_mode()
    filters, marks = client.filters(), client.marks()
    held: dict[str, list[VenuePosition]] = {}
    for p in client.positions():
        held.setdefault(p.symbol, []).append(p)
    notes: list[str] = []
    clean: dict[str, float] = {}
    for sym, notional in targets.items():
        if sym in scope.excluded_symbols:
            notes.append(f"{sym}: excluded by the scope, not traded")
            continue
        if abs(notional) > scope.per_symbol_cap_usdt:
            notes.append(f"{sym}: {notional:+.2f} clipped to the {scope.per_symbol_cap_usdt:g} USDT per-symbol cap")
            notional = scope.per_symbol_cap_usdt * (1 if notional > 0 else -1)
        clean[sym] = notional
    gross = sum(abs(v) for v in clean.values())
    if gross > scope.gross_cap_usdt:
        factor = scope.gross_cap_usdt / gross
        notes.append(f"book scaled by {factor:.4f} to the {scope.gross_cap_usdt:g} USDT gross cap")
        clean = {s: v * factor for s, v in clean.items()}
    reduces, increases, opens = [], [], []
    for sym in sorted(set(clean) | (own & set(held))):
        positions = held.get(sym, [])
        if positions and sym not in own:
            notes.append(f"{sym}: foreign position (not opened by this trader), not touched")
            continue
        if sym not in marks or sym not in filters:
            notes.append(f"{sym}: no mark price or filter, skipped")
            continue
        target_qty = clean.get(sym, 0.0) / marks[sym]
        if hedge:
            long_now = sum(p.amount for p in positions if p.position_side == "LONG")
            short_now = sum(p.amount for p in positions if p.position_side == "SHORT")
            orders = (_orders_for_side(sym, long_now, max(target_qty, 0.0), position_side="LONG", hedge=True,
                                       mark=marks[sym], flt=filters[sym], notes=notes)
                      + _orders_for_side(sym, short_now, min(target_qty, 0.0), position_side="SHORT", hedge=True,
                                         mark=marks[sym], flt=filters[sym], notes=notes))
        else:
            current = sum(p.amount for p in positions)
            orders = _orders_for_side(sym, current, target_qty, position_side="BOTH", hedge=False, mark=marks[sym],
                                      flt=filters[sym], notes=notes)
        if filters[sym].status != "TRADING" and any(o.purpose == "increase" for o in orders):
            notes.append(f"{sym}: venue status {filters[sym].status}, no new risk")
            orders = [o for o in orders if o.purpose == "reduce"]
        if not positions and any(o.purpose == "increase" for o in orders):
            opens.append(sym)
        reduces += [o for o in orders if o.purpose == "reduce"]
        increases += [o for o in orders if o.purpose == "increase"]
    return RebalancePlan(orders=tuple(reduces + increases), notes=tuple(notes), hedge=hedge, opens=tuple(opens),
                         targets_usdt=clean)


def flatten_plan(client: ExperimentalFuturesClient, *, own_symbols: Iterable[str]) -> RebalancePlan:
    """Close every position the trader owns (reduce-only), whatever the scope's caps."""
    own = set(own_symbols)
    hedge = client.hedge_mode()
    filters = client.filters()
    orders = []
    for p in client.positions():
        if p.symbol not in own or p.symbol not in filters:
            continue
        q = _floor(p.amount, filters[p.symbol].step)
        if q:
            orders.append(OrderPlan(symbol=p.symbol, side="SELL" if p.amount > 0 else "BUY", quantity=_fmt(q),
                                    position_side=p.position_side if hedge else "BOTH", reduce_only=not hedge,
                                    notional_usdt=0.0, purpose="reduce"))
    return RebalancePlan(orders=tuple(orders), notes=(), hedge=hedge, opens=())


# ---------------------------------------------------------------- unattended risk envelope (HG-UNATTENDED-1105)


def run_limit_violations(plan: RebalancePlan, scope: ExperimentalScope) -> list[str]:
    """Per-run caps: the one-way notional of all orders and their count."""
    out = []
    traded = sum(abs(o.notional_usdt) for o in plan.orders)
    if scope.max_run_notional_usdt is not None and traded > scope.max_run_notional_usdt + 1e-9:
        out.append(f"RUN_NOTIONAL_CAP: {traded:.2f} > {scope.max_run_notional_usdt:g} USDT")
    if scope.max_run_orders is not None and len(plan.orders) > scope.max_run_orders:
        out.append(f"RUN_ORDER_CAP: {len(plan.orders)} > {scope.max_run_orders}")
    return out


def required_margin_usdt(plan: RebalancePlan, scope: ExperimentalScope,
                         leverage: Mapping[str, int] | None = None) -> float:
    """New isolated margin the increases need (reductions free margin, not counted), each at its own leverage."""
    lev = dict(leverage or {})
    return sum(abs(o.notional_usdt) / lev.get(o.symbol, scope.symbol_leverage)
               for o in plan.orders if o.purpose == "increase")


def price_deviations(marks: Mapping[str, float], prev_closes: Mapping[str, float], max_deviation: float) -> list[str]:
    out = []
    for symbol, close in sorted(prev_closes.items()):
        mark = marks.get(symbol)
        if mark is None or close <= 0:
            out.append(f"PRICE_DEVIATION: {symbol} has no mark or close")
        elif abs(mark / close - 1) > max_deviation:
            out.append(f"PRICE_DEVIATION: {symbol} mark {mark:g} vs yesterday {close:g} "
                       f"({mark / close - 1:+.1%} beyond {max_deviation:.0%})")
    return out


def reductions_only(plan: RebalancePlan, why: str = "WARNING_LINE") -> RebalancePlan:
    kept = tuple(o for o in plan.orders if o.purpose == "reduce")
    dropped = len(plan.orders) - len(kept)
    return RebalancePlan(orders=kept, notes=plan.notes + (f"{why}: {dropped} increases dropped",),
                         hedge=plan.hedge, opens=(), targets_usdt=plan.targets_usdt)


def stop_reached(pnl_usdt: float, scope: ExperimentalScope) -> bool:
    return pnl_usdt <= -scope.cumulative_stop_usdt


def experiment_pnl(client: ExperimentalFuturesClient, *, start_ms: int, own_symbols: Iterable[str]) -> float:
    """Realized PnL, commissions and funding of the trader's symbols since ``start_ms``, plus open PnL."""
    own = set(own_symbols)
    realized = sum(float(r.get("income") or 0) for r in client.income(start_ms=start_ms)
                   if r.get("symbol") in own and r.get("incomeType") in ("REALIZED_PNL", "COMMISSION", "FUNDING_FEE"))
    return realized + sum(p.unrealized_usdt for p in client.positions() if p.symbol in own)


def plan_twap_slices(
    order: OrderPlan,
    *,
    slices: int,
    step: Decimal = Decimal("0.001"),
    min_qty: Decimal = Decimal("0"),
    min_notional: float = 0.0,
    mark: float = 0.0,
) -> list[OrderPlan]:
    """Deterministically split an ``OrderPlan`` into <= ``slices`` step-aligned child orders conserving quantity.

    Falls back to fewer slices (or single order) cleanly if splitting drops child qty/notional below venue minimums.
    """
    if slices <= 1:
        return [order]
    total_qty = Decimal(str(order.quantity))
    if step <= 0 or total_qty <= 0:
        return [order]
    total_steps = int((total_qty / step).to_integral_value(rounding=ROUND_DOWN))
    if total_steps <= 1:
        return [order]
    eff_slices = min(slices, total_steps)
    while eff_slices > 1:
        base, rem = divmod(total_steps, eff_slices)
        min_child_qty = Decimal(base) * step
        min_child_notional = float(min_child_qty) * mark if mark > 0 else order.notional_usdt * float(min_child_qty / total_qty)
        if min_child_qty >= min_qty and (min_notional <= 0 or min_child_notional >= min_notional):
            break
        eff_slices -= 1
    if eff_slices <= 1:
        return [order]
    base, rem = divmod(total_steps, eff_slices)
    out: list[OrderPlan] = []
    for idx in range(eff_slices):
        child_steps = base + (1 if idx < rem else 0)
        child_qty = Decimal(child_steps) * step
        child_notional = order.notional_usdt * float(child_qty / total_qty)
        out.append(
            OrderPlan(
                symbol=order.symbol,
                side=order.side,
                quantity=_fmt(child_qty.normalize()),
                position_side=order.position_side,
                reduce_only=order.reduce_only,
                notional_usdt=child_notional,
                purpose=order.purpose,
            )
        )
    return out


# ---------------------------------------------------------------- execution


def execute_plan(client: ExperimentalFuturesClient, plan: RebalancePlan, *, scope: ExperimentalScope,
                 state_dir: Path | str, plan_id: str = "",
                 leverage: Mapping[str, int] | None = None,
                 max_leverage: int | None = None,
                 twap_slices: int = 1,
                 twap_interval_sec: float = 0.0,
                 step_sizes: Mapping[str, Decimal] | None = None) -> list[dict[str, Any]]:
    """``leverage``: per-symbol isolated leverage bounded by ``cap`` (1..3 legacy or 1..37 dynamic)."""
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    increases = any(o.purpose == "increase" for o in plan.orders)
    if (state / "STOP").exists() and increases:
        raise ExperimentalLiveError("KILL_SWITCH", "STOP file present: no new risk")
    if scope.kill_switch is not None and increases:  # the last line before new risk; closing never reads it
        reading = read_kill_switch(scope.kill_switch, now=datetime.now(timezone.utc))
        if reading.blocks_new_risk:
            raise ExperimentalLiveError("KILL_SWITCH", f"backend Kill Switch {reading.state}: {reading.detail}")
    lev_symbols = list(plan.opens)
    if leverage:
        seen = set(lev_symbols)
        for o in plan.orders:
            if o.purpose == "increase" and o.symbol in leverage and o.symbol not in seen:
                lev_symbols.append(o.symbol)
                seen.add(o.symbol)
    lev = {sym: int((leverage or {}).get(sym, scope.symbol_leverage)) for sym in lev_symbols}
    lev_cap = min(
        ABSOLUTE_MAX_LEVERAGE,
        max_leverage if max_leverage is not None else (scope.max_symbol_leverage if scope.max_symbol_leverage is not None else 3),
    )
    unsafe = {s: v for s, v in lev.items() if not 1 <= v <= lev_cap}
    if unsafe:
        raise ExperimentalLiveError("LEVERAGE_UNSAFE", f"isolated leverage 1..{lev_cap} only: {unsafe}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    tag = (plan_id or stamp)[:16]
    opens_set = set(plan.opens)
    for sym in lev_symbols:
        if sym in opens_set:
            client.set_margin_type(sym, scope.margin_type)
        client.set_leverage(sym, lev[sym])
    expanded: list[tuple[str, OrderPlan]] = []
    for i, order in enumerate(plan.orders):
        if twap_slices > 1 and step_sizes and order.symbol in step_sizes:
            children = plan_twap_slices(order, slices=twap_slices, step=step_sizes[order.symbol])
            for s_idx, child in enumerate(children):
                suffix = f"{i}-{s_idx}" if len(children) > 1 else f"{i}"
                expanded.append((f"{scope.client_order_prefix}-{tag}-{suffix}", child))
        else:
            expanded.append((f"{scope.client_order_prefix}-{tag}-{i}", order))
    acks = []
    with (state / "ledger.jsonl").open("a", encoding="utf-8") as ledger:
        for idx, (cid, order) in enumerate(expanded):
            if idx > 0 and twap_slices > 1 and twap_interval_sec > 0:
                client._sleep(twap_interval_sec)
            try:
                ack = client.create_order(symbol=order.symbol, side=order.side, quantity=order.quantity,
                                          position_side=order.position_side, reduce_only=order.reduce_only,
                                          client_order_id=cid)
            except ExperimentalLiveError as exc:
                if exc.venue_code == SYMBOL_NOT_OPEN and order.purpose == "increase":
                    # the venue refuses new positions in this symbol (PUMPUSDT on demo, 2026-11-04):
                    # skip it and keep the rest of the plan
                    ledger.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "client_order_id": cid,
                                             "order": order.__dict__, "skipped": str(exc)}) + "\n")
                    continue
                ledger.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "client_order_id": cid,
                                         "order": order.__dict__, "error": str(exc)}) + "\n")
                raise ExperimentalLiveError("ORDER_FAILED", f"{order.symbol}: {exc}") from exc
            ack = {**ack, "clientOrderId": ack.get("clientOrderId", cid), "symbol": ack.get("symbol", order.symbol)}
            ledger.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "client_order_id": cid,
                                     "order": order.__dict__, "ack": ack}) + "\n")
            acks.append(ack)
    return acks
