"""Rule-based point-in-time "crypto 20" index (加密 20 指数; symbol standard, CHG-2026-11-013).

The single source of the symbols SigForge researches, collects and shows
(``docs/governance/2026-11-04-symbol-standard-proposal.md`` §5–§6). Like the S&P 500 it is a
rule plus a reconstitution schedule plus a membership history, not a fixed list:

- eligible: a USDT spot pair (``pit_membership.eligible_symbol``: no stablecoin / fiat /
  wrapped / leveraged token) that also has a USDT-M perpetual onboarded before the month,
  has been listed on spot for at least ``seasoning_days``, and has a daily bar on at least
  ``completeness`` of the ``lookback_days`` before the month;
- ranked by the **median** daily spot quote volume over those days (a single spike cannot
  buy a place);
- reconstituted monthly with a buffer: a member stays while it ranks within ``exit_rank``,
  an outsider enters only when it ranks within ``enter_rank``; the book is then trimmed or
  filled by rank to ``size``;
- ``core`` = the ``core_size`` best-ranked members; ``watch`` = eligible non-members within
  ``watch_band`` (collected so a newcomer has history when it enters); ``collection`` =
  members and watch.

A month with fewer than ``size`` eligible pairs is ``UNDERFILLED``: it is never padded
with ineligible pairs. Everything here is pure; the generator lives in
``scripts/research/build_crypto_index.py``.
"""
from __future__ import annotations

import hashlib
import json
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from sigforge.layer0_universe.pit_membership import eligible_symbol

UNDERFILLED = "UNDERFILLED"


@dataclass(frozen=True)
class IndexRule:
    size: int = 20
    core_size: int = 10
    enter_rank: int = 15
    exit_rank: int = 25
    watch_band: int = 30
    seasoning_days: int = 180
    lookback_days: int = 90
    completeness: float = 0.95
    # Pegged assets beyond pit_membership's stablecoin / wrapped list (2026-11-04 audit):
    # U (stablecoin), XAUT / PAXG (gold), tokenized equities CRCLB / SNDKB / SPCXB / MUB.
    excluded_bases: tuple[str, ...] = ("U", "XAUT", "PAXG", "CRCLB", "SNDKB", "SPCXB", "MUB")
    # A pair whose daily closes over the lookback vary less than this (coefficient of
    # variation) behaves like a pegged asset and is excluded even when not listed above.
    pegged_max_close_cv: float = 0.005


@dataclass(frozen=True)
class IndexMonth:
    month: str  # "YYYY-MM"; membership in force from the first day of the month (UTC)
    members: tuple[str, ...]  # by rank
    core: tuple[str, ...]
    watch: tuple[str, ...]
    collection: tuple[str, ...]  # sorted
    ranks: dict[str, int] = field(default_factory=dict)  # members and watch
    flags: tuple[str, ...] = ()


def month_start(month: str) -> date:
    return date(int(month[:4]), int(month[5:7]), 1)


def _score(daily: Mapping[str, float], as_of: date, rule: IndexRule) -> float | None:
    window = [(as_of - timedelta(days=d)).isoformat() for d in range(1, rule.lookback_days + 1)]
    values = [float(daily[day]) for day in window if day in daily and daily[day] is not None]
    if len(values) < rule.completeness * rule.lookback_days:
        return None
    return float(statistics.median(values))


def _price_pegged(closes: Mapping[str, float] | None, as_of: date, rule: IndexRule) -> bool:
    if not closes:
        return False
    window = [float(closes[d]) for d in ((as_of - timedelta(days=k)).isoformat()
                                         for k in range(1, rule.lookback_days + 1)) if d in closes]
    if len(window) < 2:
        return False
    mean = statistics.fmean(window)
    return mean > 0 and statistics.pstdev(window) / mean < rule.pegged_max_close_cv


def _eligible(symbol: str, listing_day: Mapping[str, str], perp_onboard: Mapping[str, str | None], as_of: date,
              rule: IndexRule) -> bool:
    if not eligible_symbol(symbol) or symbol[:-4] in rule.excluded_bases:
        return False
    listed, perp = listing_day.get(symbol), perp_onboard.get(symbol)
    if not listed or not perp:
        return False
    return (as_of - date.fromisoformat(listed[:10])).days >= rule.seasoning_days and \
        date.fromisoformat(perp[:10]) <= as_of


def index_month(
    month: str,
    daily_quote_volume: Mapping[str, Mapping[str, float]],
    listing_day: Mapping[str, str],
    perp_onboard: Mapping[str, str | None],
    *,
    previous: IndexMonth | None,
    rule: IndexRule = IndexRule(),
    daily_close: Mapping[str, Mapping[str, float]] | None = None,
) -> IndexMonth:
    """Membership in force during ``month`` (data strictly before its first day).

    ``daily_close`` (symbol -> day -> close) enables the price-stability guard against
    pegged assets; without it only ``rule.excluded_bases`` applies.
    """
    as_of = month_start(month)
    scores = {}
    for symbol, daily in daily_quote_volume.items():
        if _eligible(symbol, listing_day, perp_onboard, as_of, rule) and                 not _price_pegged((daily_close or {}).get(symbol), as_of, rule):
            score = _score(daily, as_of, rule)
            if score is not None and score > 0:
                scores[symbol] = score
    ranked = sorted(scores, key=lambda s: (-scores[s], s))
    rank = {s: i + 1 for i, s in enumerate(ranked)}

    if previous is None:
        chosen = ranked[: rule.size]
    else:
        kept = [s for s in previous.members if rank.get(s, 10**9) <= rule.exit_rank]
        entering = [s for s in ranked if s not in previous.members and rank[s] <= rule.enter_rank]
        chosen = sorted(set(kept) | set(entering), key=rank.__getitem__)
        for s in ranked:  # fill to size by rank
            if len(chosen) >= rule.size:
                break
            if s not in chosen:
                chosen.append(s)
        chosen = sorted(chosen, key=rank.__getitem__)[: rule.size]
    members = tuple(chosen)
    watch = tuple(s for s in ranked if s not in members and rank[s] <= rule.watch_band)
    flags = (UNDERFILLED,) if len(members) < rule.size else ()
    return IndexMonth(month=month, members=members, core=members[: rule.core_size], watch=watch,
                      collection=tuple(sorted(set(members) | set(watch))),
                      ranks={s: rank[s] for s in members + watch}, flags=flags)


def build_index_history(
    months: Sequence[str],
    daily_quote_volume: Mapping[str, Mapping[str, float]],
    listing_day: Mapping[str, str],
    perp_onboard: Mapping[str, str | None],
    *,
    rule: IndexRule = IndexRule(),
    daily_close: Mapping[str, Mapping[str, float]] | None = None,
) -> list[IndexMonth]:
    out: list[IndexMonth] = []
    for month in sorted(months):
        out.append(index_month(month, daily_quote_volume, listing_day, perp_onboard,
                               previous=out[-1] if out else None, rule=rule, daily_close=daily_close))
    return out


def index_payload(history: Sequence[IndexMonth], rule: IndexRule,
                  perp_symbols: Mapping[str, str] | None = None) -> dict:
    return {"rule": asdict(rule), "perp_symbols": dict(sorted((perp_symbols or {}).items())),
            "months": [{"month": m.month, "members": list(m.members), "core": list(m.core), "watch": list(m.watch),
                        "collection": list(m.collection), "ranks": dict(sorted(m.ranks.items())),
                        "flags": list(m.flags)} for m in history]}


def index_fingerprint(history: Sequence[IndexMonth], rule: IndexRule,
                      perp_symbols: Mapping[str, str] | None = None) -> str:
    body = json.dumps(index_payload(history, rule, perp_symbols), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def to_pair(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC/USDT`` (the ccxt form used by research panels and the UI)."""
    return f"{symbol[:-4]}/USDT" if symbol.endswith("USDT") else symbol


# -- contract file ---------------------------------------------------------------------------

CONTRACT_NAME = "binance_index20_v1"
CONTRACT_RELPATH = "universe/binance_index20_v1.json"  # under the data directory
_PERP_MULTIPLIERS = ("1000000", "10000", "1000", "1M")


class IndexContractError(ValueError):
    """The index contract is missing, inconsistent or has no month in force."""


@dataclass(frozen=True)
class IndexContract:
    rule: IndexRule
    months: dict[str, IndexMonth]
    fingerprint: str
    generated_at: str
    sources: dict = field(default_factory=dict)
    limitations: tuple[str, ...] = ()
    perp_symbols: dict = field(default_factory=dict)  # spot symbol -> USDT-M perpetual symbol

    def perp_symbol(self, spot_symbol: str) -> str:
        return self.perp_symbols.get(spot_symbol, spot_symbol)

    @property
    def latest(self) -> IndexMonth:
        return self.months[max(self.months)]


def perp_spot_symbol(perp_symbol: str, spot_symbols: set[str] | frozenset[str] | None = None) -> str | None:
    """USDT-M perpetual symbol -> spot symbol (``1000PEPEUSDT`` -> ``PEPEUSDT``).

    With ``spot_symbols`` the answer is checked against the spot listing: a perpetual whose
    spot ticker keeps the multiplier (``1000SATSUSDT``) maps to itself, and a perpetual
    without any spot pair maps to ``None``. Without it the multiplier is stripped.
    """
    candidates = [perp_symbol]
    for prefix in _PERP_MULTIPLIERS:
        if perp_symbol.startswith(prefix) and len(perp_symbol) > len(prefix) + 4 and                 not perp_symbol[len(prefix)].isdigit():
            candidates.append(perp_symbol[len(prefix):])
            break
    if spot_symbols is None:
        return candidates[-1]
    return next((c for c in candidates if c in spot_symbols), None)


def write_index_contract(path, history: Sequence[IndexMonth], rule: IndexRule, *, generated_at: str,
                         sources: Mapping, limitations: Sequence[str] = (),
                         perp_symbols: Mapping[str, str] | None = None) -> dict:
    body = {"contract": CONTRACT_NAME, **index_payload(history, rule, perp_symbols),
            "fingerprint": index_fingerprint(history, rule, perp_symbols), "generated_at": generated_at,
            "sources": dict(sources), "limitations": list(limitations)}
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    return body


def load_index_contract(path) -> IndexContract:
    """Read and verify the contract (the fingerprint is recomputed, never trusted)."""
    try:
        body = json.loads(Path(path).read_text(encoding="utf-8"))
        raw_rule = dict(body["rule"])
        if "excluded_bases" in raw_rule:
            raw_rule["excluded_bases"] = tuple(raw_rule["excluded_bases"])
        rule = IndexRule(**raw_rule)
        perps = {str(k): str(v) for k, v in (body.get("perp_symbols") or {}).items()}
        history = [IndexMonth(month=m["month"], members=tuple(m["members"]), core=tuple(m["core"]),
                              watch=tuple(m["watch"]), collection=tuple(m["collection"]),
                              ranks={k: int(v) for k, v in m["ranks"].items()}, flags=tuple(m["flags"]))
                   for m in body["months"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise IndexContractError(f"index contract unreadable: {path}: {exc}") from exc
    if not history:
        raise IndexContractError("index contract has no months")
    if index_fingerprint(history, rule, perps) != body.get("fingerprint"):
        raise IndexContractError("index contract fingerprint mismatch")
    return IndexContract(rule=rule, months={m.month: m for m in history}, fingerprint=body["fingerprint"],
                         generated_at=str(body.get("generated_at", "")), sources=dict(body.get("sources") or {}),
                         limitations=tuple(body.get("limitations") or ()), perp_symbols=perps)


def month_view(contract: IndexContract, at) -> IndexMonth:
    """Membership in force at ``at`` (a UTC datetime); raises when that month is not in the contract."""
    month = at.strftime("%Y-%m")
    if month not in contract.months:
        raise IndexContractError(f"index contract has no month {month} (latest {max(contract.months)})")
    return contract.months[month]


INDEX_PARTS = ("core", "members", "collection")


def current_symbols(data_dir, *, part: str, perp: bool = False, now=None) -> list[str]:
    """Symbols of ``part`` in the month in force (spot symbols, or USDT-M perpetual symbols).

    Raises ``IndexContractError`` when the contract is missing, inconsistent or stale, so a
    caller fails closed instead of falling back to a hand-written list.
    """
    from datetime import datetime, timezone

    if part not in INDEX_PARTS:
        raise ValueError(f"part must be one of {INDEX_PARTS}")
    contract = load_index_contract(Path(data_dir) / CONTRACT_RELPATH)
    view = month_view(contract, now or datetime.now(timezone.utc))
    symbols = {"core": view.core, "members": view.members, "collection": view.collection}[part]
    return [contract.perp_symbol(s) for s in symbols] if perp else list(symbols)


# The amended derivative units (docs/research/2026-11-04-unit-amendment-sequential-evaluation.md)
# are still evaluated on universe v2, so collectors keep those symbols until the units end.
FROZEN_UNIT_UNIVERSE_RELPATH = "universe/binance_spot_v2.json"


def collection_symbols(data_dir, *, perp: bool, now=None) -> list[str]:
    """What the collectors gather: the index collection set in force + the universe v2 symbols."""
    symbols = current_symbols(data_dir, part="collection", perp=perp, now=now)
    try:
        v2 = json.loads((Path(data_dir) / FROZEN_UNIT_UNIVERSE_RELPATH).read_text(encoding="utf-8"))["symbols"]
    except (OSError, ValueError, KeyError) as exc:
        raise IndexContractError(f"universe v2 unreadable: {exc}") from exc
    return list(dict.fromkeys([*symbols, *(s.replace("/", "") for s in v2)]))


def collection_bases(data_dir, *, now=None) -> list[str]:
    """Base assets of ``collection_symbols`` (spot names), e.g. for news / announcement filters."""
    return list(dict.fromkeys(s[:-4] for s in collection_symbols(data_dir, perp=False, now=now) if s.endswith("USDT")))
