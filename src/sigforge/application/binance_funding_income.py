"""HG12-A-LIVE: real Binance USDⓈ-M realized-funding income adapter (read-only).

AUTHORIZATION (Human Gate HG12-A-LIVE)
--------------------------------------
READ-ONLY access to private account income/funding history is authorized, using
the existing configured credentials. Every request goes through
:data:`READ_ONLY_ENDPOINTS`; any other path is refused before a socket is
opened, so no order/position-changing endpoint can be reached from this module.

CREDENTIAL SAFETY
-----------------
``BINANCE_API_KEY`` / ``BINANCE_API_SECRET`` are the documented legacy MAINNET
pair (``config/integrations.yaml``); the demo/testnet profiles never read them.
The values are never logged, printed, persisted or embedded: the only identity
this module exposes is a short SHA-256 fingerprint prefix. ``BinanceCredentials``
redacts itself in ``repr``/``str``.

REUSE (no second funding or pagination model)
---------------------------------------------
Rows are normalized into the existing ``funding_income_adapter.VenueIncomeRecord``
and paged through the existing ``IncomePage`` / ``collect_income_window``
contracts, so coverage, dedup and window semantics stay identical to HG12-A.

ERROR TAXONOMY (never folded into "no events")
----------------------------------------------
NETWORK_ERROR / AUTH_ERROR / RATE_LIMIT / SERVER_ERROR / MALFORMED_RESPONSE /
INVALID_REQUEST are distinct; retries are bounded with backoff. None of them can
produce ``ZERO_ASSERTED`` - only complete coverage can.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from sigforge.application.funding_income_adapter import (
    EVIDENCE_CLASS_ACCOUNT_STATEMENT,
    IncomePage,
    IncomeWindow,
    REASON_ADAPTER_UNAVAILABLE,
    REASON_COVERAGE_INCOMPLETE,
    SignConventionEvidence,
    SignConventionSample,
    VenueIncomeRecord,
    collect_income_window,
    normalize_income_rows,
    verify_sign_convention,
)
from sigforge.application.funding_truth import (
    INCOME_TYPE_FUNDING_FEE,
    SOURCE_CLASS_ACCOUNTING_TRUTH,
    FundingAttribution,
    RealizedFundingSource,
    attribute_lifecycle_funding,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp

BINANCE_FAPI_BASE = "https://fapi.binance.com"
BINANCE_INCOME_PATH = "/fapi/v1/income"
BINANCE_TIME_PATH = "/fapi/v1/time"
BINANCE_VENUE = "binance_usdm"

#: The complete set of endpoints this module may call (read-only).
READ_ONLY_ENDPOINTS = (BINANCE_INCOME_PATH, BINANCE_TIME_PATH)

MAX_INCOME_LIMIT = 1000
DEFAULT_RECV_WINDOW_MS = 5000
DEFAULT_TIMEOUT_S = 15.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_S = 0.75

ERROR_NETWORK = "NETWORK_ERROR"
ERROR_AUTH = "AUTH_ERROR"
ERROR_RATE_LIMIT = "RATE_LIMIT"
ERROR_SERVER = "SERVER_ERROR"
ERROR_MALFORMED = "MALFORMED_RESPONSE"
ERROR_INVALID = "INVALID_REQUEST"
ERROR_FORBIDDEN_ENDPOINT = "FORBIDDEN_ENDPOINT"

_RETRYABLE = (ERROR_NETWORK, ERROR_RATE_LIMIT, ERROR_SERVER)


def _normalize_binance_rows(
    rows: Sequence[Mapping[str, Any]], *, symbol: str
) -> list[dict[str, Any]]:
    """Map raw USDⓈ-M income rows onto the shared normalized field names.

    Two venue-specific facts are handled explicitly (never guessed):

    * ``time`` is an **epoch millisecond** value and becomes the canonical UTC
      timestamp of the normalized record;
    * the venue ``symbol`` is the compact form (``BTCUSDT``) and is only
      rewritten to the requested canonical symbol when it actually matches that
      symbol - a different symbol is passed through unchanged so downstream
      symbol validation fails closed instead of silently re-labelling it.
    """
    out: list[dict[str, Any]] = []
    for row in rows:
        occurred = row.get("time")
        if occurred is None:
            out.append(dict(row))
            continue
        try:
            iso = _ms_to_iso(int(occurred))
        except (TypeError, ValueError):
            out.append(dict(row))
            continue
        mapped = dict(row)
        mapped["occurred_at_utc"] = iso
        mapped["symbol"] = _to_canonical_symbol(row.get("symbol"), symbol)
        out.append(mapped)
    return out


def _to_canonical_symbol(venue_symbol: Any, symbol: str) -> str:
    if venue_symbol is None:
        return ""
    compact_expected = str(symbol).replace("/", "").upper()
    compact_actual = str(venue_symbol).replace("/", "").upper()
    return str(symbol) if compact_actual == compact_expected else str(venue_symbol)


class BinanceIncomeError(RuntimeError):
    """Typed, secret-free failure from the read-only income client."""

    def __init__(
        self,
        kind: str,
        message: str,
        *,
        http_status: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(f"{kind}:{message}")
        self.kind = kind
        self.message = message
        self.http_status = http_status
        self.retryable = retryable


@dataclass(frozen=True)
class BinanceCredentials:
    """Mainnet read-only API pair; never rendered, never logged."""

    api_key: str
    api_secret: str
    environment: str = "mainnet"
    source: str = "BINANCE_API_KEY/BINANCE_API_SECRET (mainnet legacy source)"

    def __repr__(self) -> str:  # pragma: no cover - defensive redaction
        return (
            f"BinanceCredentials(api_key=<redacted:{self.fingerprint}>"
            f", api_secret=<redacted>, environment={self.environment})"
        )

    __str__ = __repr__

    @property
    def fingerprint(self) -> str:
        digest = hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()
        return digest[:8]

    def to_payload(self) -> dict[str, str]:
        """Audit-safe description (no key, no secret)."""
        return {
            "api_key_fingerprint": self.fingerprint,
            "api_secret": "<redacted>",
            "environment": self.environment,
            "source": self.source,
        }


def resolve_binance_credentials(
    environ: Mapping[str, str] | None = None,
) -> BinanceCredentials | None:
    """Resolve the configured mainnet pair, or ``None`` (never a guess)."""
    import os

    env = os.environ if environ is None else environ
    key = (env.get("BINANCE_API_KEY") or "").strip()
    secret = (env.get("BINANCE_API_SECRET") or "").strip()
    if not key or not secret:
        return None
    return BinanceCredentials(api_key=key, api_secret=secret)


def _hex_signature(secret: str, query: str) -> str:
    return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()


Transport = Callable[[str, Mapping[str, str], float], tuple[int, str]]


def _default_transport(
    url: str, headers: Mapping[str, str], timeout_s: float
) -> tuple[int, str]:
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return int(response.status), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # pragma: no cover - exercised live
        return int(exc.code), exc.read().decode("utf-8", "replace")


class BinanceReadOnlyIncomeClient:
    """Minimal signed read-only client for ``/fapi/v1/income``."""

    #: Endpoint allowlist; a subclass may extend it with further READ-ONLY
    #: endpoints only. Order/position-changing endpoints are unreachable here.
    _read_only_endpoints: tuple[str, ...] = READ_ONLY_ENDPOINTS

    def __init__(
        self,
        *,
        credentials: BinanceCredentials | None,
        base_url: str = BINANCE_FAPI_BASE,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_s: float = DEFAULT_BACKOFF_S,
        recv_window_ms: int = DEFAULT_RECV_WINDOW_MS,
        transport: Transport | None = None,
        clock_ms: Callable[[], int] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._credentials = credentials
        self._base_url = base_url.rstrip("/")
        self._timeout_s = float(timeout_s)
        self._max_retries = max(0, int(max_retries))
        self._backoff_s = max(0.0, float(backoff_s))
        self._recv_window_ms = int(recv_window_ms)
        self._transport = transport or _default_transport
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._sleep = sleep or time.sleep

    @property
    def available(self) -> bool:
        return self._credentials is not None

    def _signed_get(self, path: str, params: Mapping[str, Any]) -> Any:
        if path not in self._read_only_endpoints:
            raise BinanceIncomeError(
                ERROR_FORBIDDEN_ENDPOINT,
                f"{path} is not in the read-only allowlist",
            )
        if self._credentials is None:
            raise BinanceIncomeError(ERROR_AUTH, "credentials not configured")
        ordered = {key: params[key] for key in sorted(params) if params[key] is not None}
        ordered["recvWindow"] = self._recv_window_ms
        ordered["timestamp"] = int(self._clock_ms())
        query = urllib.parse.urlencode(ordered)
        signature = _hex_signature(self._credentials.api_secret, query)
        url = f"{self._base_url}{path}?{query}&signature={signature}"
        headers = {"X-MBX-APIKEY": self._credentials.api_key}
        attempts = 0
        while True:
            attempts += 1
            try:
                status, body = self._transport(url, headers, self._timeout_s)
            except Exception as exc:  # noqa: BLE001 - transport failure is typed below
                if attempts <= self._max_retries:
                    self._sleep(self._backoff_s * attempts)
                    continue
                raise BinanceIncomeError(ERROR_NETWORK, type(exc).__name__) from exc
            if status == 200:
                try:
                    return json.loads(body)
                except json.JSONDecodeError as exc:
                    raise BinanceIncomeError(ERROR_MALFORMED, "non-json body") from exc
            kind, retryable = _classify_http(status, body)
            if retryable and attempts <= self._max_retries:
                self._sleep(self._backoff_s * attempts)
                continue
            raise BinanceIncomeError(
                kind, f"http {status}", http_status=status, retryable=retryable
            )

    def server_time_ms(self) -> int:
        payload = self._signed_get(BINANCE_TIME_PATH, {})
        if not isinstance(payload, dict) or "serverTime" not in payload:
            raise BinanceIncomeError(ERROR_MALFORMED, "serverTime missing")
        return int(payload["serverTime"])

    def fetch_income_rows(
        self,
        *,
        start_ms: int,
        end_ms: int,
        limit: int = MAX_INCOME_LIMIT,
        income_type: str = INCOME_TYPE_FUNDING_FEE,
        symbol: str | None = None,
    ) -> list[dict[str, Any]]:
        payload = self._signed_get(
            BINANCE_INCOME_PATH,
            {
                "startTime": int(start_ms),
                "endTime": int(end_ms),
                "limit": min(int(limit), MAX_INCOME_LIMIT),
                "incomeType": income_type,
                "symbol": symbol,
            },
        )
        if not isinstance(payload, list):
            raise BinanceIncomeError(ERROR_MALFORMED, "income payload is not a list")
        if any(not isinstance(row, dict) for row in payload):
            raise BinanceIncomeError(ERROR_MALFORMED, "income row is not an object")
        return payload


class BinanceFundingIncomeAdapter:
    """HG12 ``FundingIncomeAdapter`` implementation over the read-only client."""

    def __init__(
        self,
        *,
        client: BinanceReadOnlyIncomeClient,
        symbol: str,
        account_scope: str,
        page_limit: int = MAX_INCOME_LIMIT,
        real_venue: bool = False,
    ) -> None:
        self._client = client
        self.symbol = symbol
        self.account_scope = account_scope
        self._page_limit = min(int(page_limit), MAX_INCOME_LIMIT)
        # ``real_venue`` may only be set by the production entry point that uses
        # the default transport with resolved credentials; offline fixtures and
        # injected transports must leave it False so they can never claim
        # account-statement evidence.
        self.real_venue = bool(real_venue)
        self.source_ref = (
            "binance:fapi/v1/income:"
            f"scope={account_scope}:"
            f"key={_client_key_fingerprint(client)}"
        )
        self.venue = BINANCE_VENUE
        self.available = client.available
        self.error: BinanceIncomeError | None = None
        self._venue_symbol = str(symbol).replace("/", "").upper()
        self._initial_cursor: str | None = None

    def set_query_window(self, *, start_utc: str, end_utc: str) -> None:
        """Declare the window this adapter will page through (required first)."""
        self._initial_cursor = income_window_cursor(start_utc=start_utc, end_utc=end_utc)

    def fetch_page(self, cursor: str | None) -> IncomePage:
        """Fetch one ascending page inside the window encoded by ``cursor``."""
        if not self.available:
            return IncomePage(source_ref=self.source_ref)
        window = _decode_cursor(cursor if cursor is not None else self._initial_cursor)
        if window is None:
            raise BinanceIncomeError(
                ERROR_INVALID,
                "query window not set (call set_query_window before fetching)",
            )
        start_ms, end_ms = window
        try:
            rows = self._client.fetch_income_rows(
                start_ms=start_ms,
                end_ms=end_ms,
                limit=self._page_limit,
                symbol=self._venue_symbol,
            )
        except BinanceIncomeError as exc:
            self.error = exc
            raise
        records = normalize_income_rows(
            _normalize_binance_rows(rows, symbol=self.symbol),
            venue=BINANCE_VENUE,
            account_scope=self.account_scope,
            source_ref=self.source_ref,
        )
        has_more = len(rows) >= self._page_limit and bool(rows)
        next_cursor = None
        if has_more:
            last_ms = int(rows[-1].get("time") or start_ms)
            if last_ms + 1 <= end_ms:
                next_cursor = f"{last_ms + 1}:{end_ms}"
            else:
                has_more = False
        return IncomePage(
            records=records,
            coverage_start_utc=_ms_to_iso(start_ms),
            coverage_end_utc=_ms_to_iso(end_ms),
            next_cursor=next_cursor,
            has_more=has_more,
            source_ref=self.source_ref,
        )

    def evidence_class(self) -> str:
        return (
            EVIDENCE_CLASS_ACCOUNT_STATEMENT
            if self.real_venue and self.available and self.error is None
            else "FIXTURE"
        )


def attribute_binance_funding(
    adapter: BinanceFundingIncomeAdapter | None,
    *,
    symbol: str,
    entry_ts_utc: str,
    exit_ts_utc: str,
    lifecycle_side: str | None = None,
    max_pages: int = 20,
) -> tuple[FundingAttribution, IncomeWindow, SignConventionEvidence]:
    """End-to-end: page the venue window, prove coverage, attribute funding.

    Returns ``(attribution, window, sign_evidence)``. Any unavailable/incomplete
    path yields an UNKNOWN attribution - never ``ZERO_ASSERTED``. Sign evidence
    is only produced from rows the adapter declares as account statements.
    """
    if adapter is None or not adapter.available:
        return (
            FundingAttribution(
                status="UNKNOWN", reasons=(REASON_ADAPTER_UNAVAILABLE,)
            ),
            IncomeWindow(
                records=(),
                coverage_start_utc="",
                coverage_end_utc="",
                pages_fetched=0,
                complete=False,
                reasons=(REASON_ADAPTER_UNAVAILABLE,),
                adapter_available=False,
            ),
            verify_sign_convention(()),
        )

    adapter.set_query_window(start_utc=entry_ts_utc, end_utc=exit_ts_utc)
    window = collect_income_window(
        adapter, start_utc=entry_ts_utc, end_utc=exit_ts_utc, max_pages=max_pages
    )
    samples: list[SignConventionSample] = []
    if (
        adapter.evidence_class() == EVIDENCE_CLASS_ACCOUNT_STATEMENT
        and lifecycle_side in ("long", "short")
    ):
        samples = [
            SignConventionSample(
                side=lifecycle_side,
                venue_amount=record.amount,
                evidence_class=EVIDENCE_CLASS_ACCOUNT_STATEMENT,
                evidence_ref=record.event_id,
            )
            for record in window.records
        ]
    evidence = verify_sign_convention(samples)

    if not window.complete:
        return (
            FundingAttribution(
                status="UNKNOWN",
                reasons=tuple(window.reasons) or (REASON_COVERAGE_INCOMPLETE,),
                source_ref=window.source_ref,
            ),
            window,
            evidence,
        )

    source = RealizedFundingSource(
        source_ref=window.source_ref,
        venue=adapter.venue,
        coverage_start_utc=window.coverage_start_utc,
        coverage_end_utc=window.coverage_end_utc,
        available=True,
        source_class=SOURCE_CLASS_ACCOUNTING_TRUTH,
    )
    attribution = attribute_lifecycle_funding(
        symbol=symbol,
        venue=adapter.venue,
        entry_ts_utc=entry_ts_utc,
        exit_ts_utc=exit_ts_utc,
        source=source,
        events=tuple(record.to_realized_funding_event() for record in window.records),
    )
    return attribution, window, evidence


def income_window_cursor(*, start_utc: str, end_utc: str) -> str:
    """Encode a requested window as the adapter's initial cursor."""
    return f"{_iso_to_ms(start_utc)}:{_iso_to_ms(end_utc)}"


def _classify_http(status: int, body: str) -> tuple[str, bool]:
    if status == 429 or status == 418:
        return ERROR_RATE_LIMIT, True
    if status in (401, 403):
        return ERROR_AUTH, False
    if status == 400:
        return ERROR_INVALID, False
    if status >= 500:
        return ERROR_SERVER, True
    if 200 <= status < 300:
        return ERROR_MALFORMED, False
    _ = body
    return ERROR_INVALID, False


def _decode_cursor(cursor: str | None) -> tuple[int, int] | None:
    if not cursor:
        return None
    try:
        start_text, end_text = str(cursor).split(":", 1)
        start_ms, end_ms = int(start_text), int(end_text)
    except (TypeError, ValueError):
        return None
    if start_ms <= 0 or end_ms <= start_ms:
        return None
    return start_ms, end_ms


def _client_key_fingerprint(client: BinanceReadOnlyIncomeClient) -> str:
    credentials = getattr(client, "_credentials", None)
    return "none" if credentials is None else credentials.fingerprint


def _ms_to_iso(ms: int) -> str:
    from datetime import datetime, timezone

    return canonical_timestamp(
        datetime.fromtimestamp(int(ms) / 1000.0, tz=timezone.utc).isoformat()
    )


def _iso_to_ms(value: str) -> int:
    from datetime import datetime

    text = canonical_timestamp(value).replace("Z", "+00:00")
    return int(datetime.fromisoformat(text).timestamp() * 1000)
