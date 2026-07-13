"""Farside Investors ETF daily flow HTML parser (US$ millions tables)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any

ASSET_URLS = {
    "btc": "https://farside.co.uk/btc/",
    "eth": "https://farside.co.uk/eth/",
    "sol": "https://farside.co.uk/sol/",
    "hype": "https://farside.co.uk/hyperliquid/",
}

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
