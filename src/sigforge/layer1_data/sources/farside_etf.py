"""Farside Investors ETF daily flow HTML parser (US$ millions tables)."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import httpx

ASSET_URLS = {
    "btc": "https://farside.co.uk/btc/",
    "eth": "https://farside.co.uk/eth/",
    "sol": "https://farside.co.uk/sol/",
    # /hyperliquid/ answers 404 since the site moved the page (2026-10-25).
    "hype": "https://farside.co.uk/hyp/",
}

_USER_AGENT = "SigForge-FarsideETF/1.0 (+https://github.com/sigforge)"
_DEFAULT_TIMEOUT = 30.0
# farside.co.uk blocks clients by TLS fingerprint: httpx gets 403 with any
# User-Agent, a browser-like handshake gets 200 (OI-30). curl_cffi provides one.
_IMPERSONATE = "chrome"


class FarsideUnavailable(RuntimeError):
    """The Farside page could not be fetched (HTTP error or blocked client)."""


def fetch_farside_page(url: str, *, timeout: float = _DEFAULT_TIMEOUT, retries: int = 2) -> tuple[int, str]:
    """GET a Farside page; returns ``(status, text)`` without raising on HTTP errors.

    Uses curl_cffi's browser impersonation when installed (``sigforge[news]``);
    without it falls back to httpx, which Farside answers with 403.
    """
    proxy = (
        os.getenv("HTTPS_PROXY", "")
        or os.getenv("https_proxy", "")
        or os.getenv("HTTP_PROXY", "")
        or os.getenv("http_proxy", "")
    )
    attempts = max(1, 1 + retries)
    try:
        from curl_cffi import requests as curl_requests
    except ImportError:
        for attempt in range(attempts):
            try:
                kwargs: dict[str, Any] = {
                    "headers": {"User-Agent": _USER_AGENT},
                    "timeout": timeout,
                    "follow_redirects": True,
                }
                if proxy:
                    kwargs["proxy"] = proxy
                resp = httpx.get(url, **kwargs)
                return resp.status_code, resp.text
            except httpx.TransportError:
                if attempt + 1 >= attempts:
                    raise
                time.sleep(0.5 * (attempt + 1))

    curl_kwargs: dict[str, Any] = {
        "impersonate": _IMPERSONATE,
        "timeout": timeout,
        "allow_redirects": True,
    }
    if proxy:
        curl_kwargs["proxies"] = {"https": proxy, "http": proxy}
    for attempt in range(attempts):
        try:
            resp = curl_requests.get(url, **curl_kwargs)
            return resp.status_code, resp.text
        except Exception as exc:  # noqa: BLE001 - curl_cffi transport/TLS errors
            name = type(exc).__name__.lower()
            transient = any(tok in name for tok in ("ssl", "timeout", "connect", "proxy", "request", "http"))
            if not transient or attempt + 1 >= attempts:
                raise
            time.sleep(0.5 * (attempt + 1))
    raise FarsideUnavailable(f"Failed to fetch {url}")

_DATE_RE = re.compile(
    r"^(?P<day>\d{1,2})\s+"
    r"(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
    r"(?P<year>\d{4})$",
    re.IGNORECASE,
)

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _parse_date(text: str) -> str | None:
    m = _DATE_RE.match(text.strip())
    if not m:
        return None
    mon = _MONTHS[m.group("mon").lower()]
    return f"{int(m.group('year')):04d}-{mon:02d}-{int(m.group('day')):02d}"


def _parse_millions(text: str) -> float | None:
    raw = text.strip().replace(",", "").replace("\xa0", "")
    if not raw or raw == "-":
        return None
    neg = False
    if raw.startswith("(") and raw.endswith(")"):
        neg = True
        raw = raw[1:-1].strip()
    try:
        value = float(raw)
    except ValueError:
        return None
    return -value if neg else value


class _TableCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_td = False
        self._cell_parts: list[str] = []
        self._current_row: list[str] | None = None
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._current_row = []
        elif t in ("td", "th") and self._current_row is not None:
            self._in_td = True
            self._cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_td and self._current_row is not None:
            self._current_row.append("".join(self._cell_parts).strip())
            self._in_td = False
            self._cell_parts = []
        elif t == "tr" and self._current_row is not None:
            if self._current_row:
                self.rows.append(self._current_row)
            self._current_row = None

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._cell_parts.append(data)


def parse_farside_html(html: str) -> list[dict[str, Any]]:
    """Return rows: {as_of, total_usd_millions, complete}."""
    collector = _TableCollector()
    collector.feed(html)
    collector.close()

    out: list[dict[str, Any]] = []
    for cells in collector.rows:
        if not cells:
            continue
        as_of = _parse_date(cells[0])
        if as_of is None:
            continue
        total_raw = cells[-1] if len(cells) > 1 else ""
        total = _parse_millions(total_raw)
        # Incomplete when Total is dash / unparsable, or any body cell is bare "-"
        has_dash = any(c.strip() == "-" for c in cells[1:])
        complete = total is not None and not has_dash
        out.append(
            {
                "as_of": as_of,
                "total_usd_millions": total if complete else None,
                "complete": complete,
            }
        )
    return out


def latest_complete_total_usd(rows: list[dict[str, Any]]) -> tuple[str, float]:
    """Raise ValueError if no complete row."""
    for row in reversed(rows):
        if row.get("complete") and row.get("total_usd_millions") is not None:
            return str(row["as_of"]), float(row["total_usd_millions"])
    raise ValueError("no complete Farside ETF total row")


def build_etf_payload(
    *,
    asset: str,
    as_of: str,
    total_usd_millions: float,
    lead_ticker: str = "",
) -> dict[str, Any]:
    synced_at = datetime.now(timezone.utc).isoformat()
    return {
        "etf_flow_24h_usd": float(total_usd_millions) * 1_000_000.0,
        "as_of": as_of,
        "unit_source": "usd_millions",
        "source": "farside",
        "asset": asset,
        "synced_at": synced_at,
        "lead_ticker": lead_ticker,
        "total_usd_millions": float(total_usd_millions),
    }


def fetch_farside_html(asset: str, *, timeout: float = _DEFAULT_TIMEOUT) -> str:
    key = asset.lower().strip()
    try:
        url = ASSET_URLS[key]
    except KeyError as exc:
        raise ValueError(f"unsupported Farside asset: {asset!r}") from exc
    status, text = fetch_farside_page(url, timeout=timeout)
    if not 200 <= status < 300:
        raise FarsideUnavailable(f"HTTP {status} for {url}")
    return text


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with open(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def sync_farside_asset(asset: str, *, out_dir: Path | str) -> Path:
    """Fetch, parse, and atomically write ``{asset}.json``. Last-good retained on failure."""
    key = asset.lower().strip()
    out_path = Path(out_dir) / f"{key}.json"
    html = fetch_farside_html(key)
    rows = parse_farside_html(html)
    as_of, total_m = latest_complete_total_usd(rows)
    payload = build_etf_payload(asset=key, as_of=as_of, total_usd_millions=total_m)
    _atomic_write_json(out_path, payload)
    return out_path


def sync_farside_all(
    assets: list[str] | tuple[str, ...] | None = None,
    *,
    out_dir: Path | str,
) -> dict[str, Any]:
    """Sync multiple assets; partial success allowed. Returns ok/fail summary."""
    keys = [a.lower().strip() for a in (assets if assets is not None else ASSET_URLS.keys())]
    results: dict[str, Any] = {"ok": [], "fail": {}}
    for key in keys:
        try:
            path = sync_farside_asset(key, out_dir=out_dir)
            results["ok"].append({"asset": key, "path": str(path)})
        except Exception as exc:  # noqa: BLE001 — CLI policy: continue on per-asset failure
            results["fail"][key] = str(exc)
    return results
