"""Research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 1, CHG-2026-11-023; research only).

The crypto 20 rule (``crypto_index.index_month``: eligibility, median-volume ranking, buffer bands,
monthly reconstitution, point in time) applied to **USDT-M perpetual** daily quote volume with 100
members. It widens the cross-section of factor research; trading stays on the crypto 20 index
(decision 2). Differences from the crypto 20 rule, all in ``RESEARCH_RULE``:

- universe: every USDT-M perpetual in the Data Vision bucket, delisted and renamed ones included (a
  history without them would be survivorship-biased again); a perpetual with no spot pair is eligible;
- listing: a perpetual listed (first monthly file) at least 90 days before the month;
- size 100, the 20 best-ranked are ``core``; an outsider enters within rank 80, a member leaves outside
  rank 120; ``watch`` = eligible non-members within rank 130;
- crypto only: the bucket also holds TradFi perpetuals (equities, commodities, FX; Binance
  ``contractType = TRADIFI_PERPETUAL``), composite-index perpetuals (``underlyingType = INDEX``) and pre-market
  perpetuals, all named like coins (TSLAUSDT, XAUUSDT, BTCDOMUSDT). ``non_crypto_symbols`` excludes every
  contract that ``exchangeInfo`` does not classify as a ``PERPETUAL`` on a ``COIN``, plus
  ``DELISTED_INDEX_PERPETUALS`` (index contracts no longer in ``exchangeInfo``); ``non_crypto_exclusion_months``
  scopes ``TRADIFI_PERPETUAL`` exclusions from ``TRADIFI_PERPETUAL_START_MONTH`` onward so delisted
  historical crypto perpetuals whose tickers were later reused (e.g. ``ANTUSDT``, ``NUUSDT``) stay intact
  in earlier months. A delisted contract that ``exchangeInfo`` never showed is treated as a coin (excluding
  it would bring survivorship bias back).

Pure: the data acquisition lives in ``scripts/research/build_research_universe.py``.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from sigforge.layer0_universe.crypto_index import (
    IndexContract,
    IndexMonth,
    IndexRule,
    build_index_history,
    index_fingerprint,
    index_month,
    index_payload,
)

RESEARCH_CONTRACT_NAME = "binance_perp_index100_v1"
RESEARCH_CONTRACT_RELPATH = "universe/binance_perp_index100_v1.json"  # under the data directory
RESEARCH_RULE = IndexRule(size=100, core_size=20, enter_rank=80, exit_rank=120, watch_band=130, seasoning_days=90)
TRADIFI_PERPETUAL_START_MONTH = "2025-12"
RESEARCH_LIMITATIONS = (
    "ranked by USDT-M perpetual quote volume (the trading index, crypto 20, ranks spot quote volume)",
    "listing day = first day of the first monthly kline file in the Data Vision bucket",
    "a ticker reused for a different asset is one symbol; the 95% completeness of the 90-day volume window "
    "keeps it out for about 90 days after a long gap",
    "non-crypto contracts (TradFi, composite index, pre-market) are excluded by their current exchangeInfo "
    "classification (TradFi excluded from 2025-12 onward to preserve earlier delisted crypto perpetuals with "
    "reused tickers); a delisted contract exchangeInfo never showed counts as a coin unless listed in "
    "DELISTED_INDEX_PERPETUALS",
)
# Composite-index perpetuals delisted before the first exchangeInfo snapshot of this build (2026-11-05):
# FOOTBALLUSDT (fan-token index, bucket from 2022-09) and BLUEBIRDUSDT (index, bucket from 2022-11). Both are
# Binance index contracts by name and launch announcement (INFERENCE: not re-verified against exchangeInfo,
# which no longer lists them).
DELISTED_INDEX_PERPETUALS = ("FOOTBALLUSDT", "BLUEBIRDUSDT")


def non_crypto_exclusion_months(rows: Iterable[tuple[str, str | None, str | None]]) -> dict[str, str | None]:
    """Symbol -> first ``YYYY-MM`` month from which it is excluded, or ``None`` for all months."""
    out: dict[str, str | None] = {}
    for sym, contract_type, underlying in rows:
        if contract_type == "PERPETUAL" and underlying == "COIN":
            continue
        if contract_type == "TRADIFI_PERPETUAL":
            out.setdefault(sym, TRADIFI_PERPETUAL_START_MONTH)
        else:
            out[sym] = None
    for sym in DELISTED_INDEX_PERPETUALS:
        out[sym] = None
    return out


def non_crypto_symbols(rows: Iterable[tuple[str, str | None, str | None]]) -> set[str]:
    """Symbols to exclude from ``(symbol, contractType, underlyingType)`` exchangeInfo rows."""
    return set(non_crypto_exclusion_months(rows))


def build_research_history(
    months: Sequence[str],
    daily_quote_volume: Mapping[str, Mapping[str, float]],
    listing_day: Mapping[str, str],
    daily_close: Mapping[str, Mapping[str, float]],
    *,
    rule: IndexRule = RESEARCH_RULE,
    excluded: Iterable[str] = (),
    excluded_from_month: Mapping[str, str | None] | None = None,
) -> list[IndexMonth]:
    """Monthly membership: every symbol is a perpetual, so the perpetual onboarding day is its listing day.
    ``excluded`` never enters; ``excluded_from_month`` excludes a symbol from the given month onward (None = all)."""
    drop_all = set(excluded)
    cutoffs: dict[str, str] = {}
    for sym, cutoff in (excluded_from_month or {}).items():
        if cutoff is None:
            drop_all.add(sym)
        else:
            cutoffs[sym] = cutoff
    base_volume = {s: v for s, v in daily_quote_volume.items() if s not in drop_all}
    if not cutoffs:
        return build_index_history(months, base_volume, listing_day, listing_day, rule=rule, daily_close=daily_close)
    out: list[IndexMonth] = []
    for month in sorted(months):
        active_cut = {s for s, cutoff in cutoffs.items() if month >= cutoff}
        volume = {s: v for s, v in base_volume.items() if s not in active_cut} if active_cut else base_volume
        out.append(index_month(month, volume, listing_day, listing_day,
                               previous=out[-1] if out else None, rule=rule, daily_close=daily_close))
    return out


def write_research_contract(path: str | Path, history: Sequence[IndexMonth], *, generated_at: str,
                            sources: Mapping, rule: IndexRule = RESEARCH_RULE) -> dict:
    """The ``crypto_index.write_index_contract`` layout under this contract's name (that module is in the
    H-LOWVOL-1W preregistration lock and stays byte-identical); ``load_index_contract`` reads and verifies it."""
    body = {"contract": RESEARCH_CONTRACT_NAME, **index_payload(history, rule, None),
            "fingerprint": index_fingerprint(history, rule, None), "generated_at": generated_at,
            "sources": dict(sources), "limitations": list(RESEARCH_LIMITATIONS)}
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(target)
    return body


def research_members(contract: IndexContract) -> dict[str, list[str]]:
    """month ("YYYY-MM") -> members by rank (the point-in-time membership research panels read)."""
    return {month: list(m.members) for month, m in contract.months.items()}


def changed_months(previous: Mapping[str, Sequence[str]], current: Mapping[str, Sequence[str]], *,
                   before: str) -> list[str]:
    """Months before ``before`` whose member set differs from the previous contract's. The contract is rebuilt
    on every run; a past month only changes when its input data changed (a late file, a reclassification),
    and a forward unit that already read that month would see a different sample, so each change is reported."""
    return [m for m in sorted(previous) if m < before and set(previous[m]) != set(current.get(m, ()))]
