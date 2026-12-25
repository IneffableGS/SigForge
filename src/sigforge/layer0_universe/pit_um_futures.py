"""Point-in-time (PIT) Binance USD-M perpetual futures universe registry and causal dynamic pool engine.

Design principles:
  1. Strict causality (zero lookahead): querying eligibility or liquidity at ``as_of_ts_ms`` ONLY
     reads archive observations whose bar close / settlement precedes ``as_of_ts_ms``.
  2. Honest evidence taxonomy: every contract record carries an explicit confidence tier
     (``AUTHORITATIVE_OBSERVED`` / ``ARCHIVE_EVIDENCE_RECONSTRUCTED`` / ``INFERRED`` /
     ``UNVERIFIABLE`` / ``RETROSPECTIVE_ACTIVE_ONLY``) and records missing/unverifiable fields
     explicitly rather than fabricating complete exchange rule history.
  3. Read-only SQLite access (``mode=ro`` URI) and strict pre-Holdout isolation
     (``< 2026-12-01 UTC`` by default for research queries).
  4. Zero impact on Frozen Zone, Evidence Freeze, Phase 2-5 contracts, or signed workbench code.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sigforge.layer0_universe.pit_membership import LEVERAGED_SUFFIXES, STABLE_BASES

SCHEMA_VERSION = "sigforge_pit_um_futures/1"
HOLDOUT_CUTOFF_UTC = "2026-12-01"
HOLDOUT_CUTOFF_MS = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp() * 1000)
DAY_MS = 86_400_000

_DELIVERY_SUFFIX_RE = re.compile(r"_[0-9]{6}$")


class EvidenceConfidence(str, Enum):
    """Strict 5-level evidence provenance classification (never conflated)."""

    AUTHORITATIVE_OBSERVED = "AUTHORITATIVE_OBSERVED"
    ARCHIVE_EVIDENCE_RECONSTRUCTED = "ARCHIVE_EVIDENCE_RECONSTRUCTED"
    INFERRED = "INFERRED"
    UNVERIFIABLE = "UNVERIFIABLE"
    RETROSPECTIVE_ACTIVE_ONLY = "RETROSPECTIVE_ACTIVE_ONLY"


class LifecycleStatus(str, Enum):
    ACTIVE_TRADING = "ACTIVE_TRADING"
    DELISTED_IN_EXCHANGEINFO = "DELISTED_IN_EXCHANGEINFO"
    DELISTED_GONE_FROM_EXCHANGEINFO = "DELISTED_GONE_FROM_EXCHANGEINFO"
    MIGRATED_OR_REBRANDED = "MIGRATED_OR_REBRANDED"
    DELIVERY_CONTRACT = "DELIVERY_CONTRACT"
    PRE_MARKET_OR_NON_STANDARD = "PRE_MARKET_OR_NON_STANDARD"


class AssetClass(str, Enum):
    """Explicit asset-class taxonomy separating pure Crypto perpetuals from TradFi & indices."""

    CRYPTO_PERPETUAL = "CRYPTO_PERPETUAL"
    CRYPTO_INDEX_PERP = "CRYPTO_INDEX_PERP"
    TRADFI_EQUITY_PERP = "TRADFI_EQUITY_PERP"
    TRADFI_COMMODITY_PERP = "TRADFI_COMMODITY_PERP"
    TRADFI_FX_OR_PREMARKET_PERP = "TRADFI_FX_OR_PREMARKET_PERP"
    STABLECOIN_OR_WRAPPED = "STABLECOIN_OR_WRAPPED"
    LEVERAGED_TOKEN = "LEVERAGED_TOKEN"
    DELIVERY_CONTRACT = "DELIVERY_CONTRACT"


KNOWN_CRYPTO_INDEX_SYMBOLS: frozenset[str] = frozenset({
    "DEFIUSDT",
    "BTCDOMUSDT",
    "ALLUSDT",
    "BLUEBIRDUSDT",
    "FOOTBALLUSDT",
    "DOTECOUSDT",
})

# Historical crypto perpetuals whose ticker was later reused by Binance as a 2026 TRADIFI_PERPETUAL.
# Maps symbol -> UTC timestamp (ms) separating the old delisted Crypto contract from the reused TradFi contract.
KNOWN_TICKER_REUSE_SPLITS_MS: dict[str, int] = {
    # ANTUSDT: Aragon DAO crypto perp delisted Feb 2024; ticker later reused as 2026 TradFi equity perp.
    "ANTUSDT": int(datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000),
}


def classify_um_asset_class(
    symbol: str,
    *,
    contract_type: str | None = None,
    underlying_type: str | None = None,
    underlying_subtypes: Sequence[str] | None = None,
) -> AssetClass:
    """Classify a Binance USD-M contract cleanly into pure Crypto vs Index vs TradFi vs Delivery."""
    if is_delivery_symbol(symbol) or (contract_type in ("CURRENT_QUARTER", "NEXT_QUARTER", "DELIVERY")):
        return AssetClass.DELIVERY_CONTRACT
    if symbol in KNOWN_CRYPTO_INDEX_SYMBOLS or str(underlying_type or "").upper() == "INDEX":
        return AssetClass.CRYPTO_INDEX_PERP
    sub_set = {str(x).upper() for x in (underlying_subtypes or ())}
    ut = str(underlying_type or "").upper()
    ct = str(contract_type or "").upper()
    if ct == "TRADIFI_PERPETUAL" or "TRADFI" in sub_set or ut in (
        "EQUITY", "HK_EQUITY", "KR_EQUITY", "CN_EQUITY", "COMMODITY", "FX", "PREMARKET",
    ):
        if ut == "COMMODITY":
            return AssetClass.TRADFI_COMMODITY_PERP
        if ut in ("FX", "PREMARKET"):
            return AssetClass.TRADFI_FX_OR_PREMARKET_PERP
        return AssetClass.TRADFI_EQUITY_PERP
    if symbol.endswith("USDT"):
        base = symbol[: -len("USDT")]
        if base in STABLE_BASES:
            return AssetClass.STABLECOIN_OR_WRAPPED
        if base.endswith(LEVERAGED_SUFFIXES):
            return AssetClass.LEVERAGED_TOKEN
    return AssetClass.CRYPTO_PERPETUAL


@dataclass(frozen=True)
class SymbolMigration:
    old_symbol: str
    new_symbol: str | None
    migration_type: str  # REBRAND | MERGER | REDENOMINATION | COLLAPSE_DELIST
    effective_month_utc: str
    note: str
    confidence: str = EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value


# Documented major Binance USD-M perpetual rebrands, mergers, redenominations, and notable collapses.
# Used for lineage tracking and anti-double-counting during transition windows (never retroactively
# renames historical tickers in PIT snapshots).
KNOWN_UM_MIGRATIONS: tuple[SymbolMigration, ...] = (
    SymbolMigration("LENDUSDT", "AAVEUSDT", "REBRAND", "2020-10", "ETHLend -> Aave (100:1 token swap)"),
    SymbolMigration("BTTUSDT", "1000BTTCUSDT", "REDENOMINATION", "2022-01", "BTT -> BTTC 1:1000 redenomination"),
    SymbolMigration("LUNAUSDT", None, "COLLAPSE_DELIST", "2022-05", "Terra/LUNA collapse; Binance delisted LUNAUSDT perpetual 2022-05-12"),
    SymbolMigration("FTTUSDT", None, "COLLAPSE_DELIST", "2022-11", "FTX collapse; delisted Nov 2022"),
    SymbolMigration("SRMUSDT", None, "COLLAPSE_DELIST", "2022-11", "Serum / FTX ecosystem delisting"),
    SymbolMigration("COCOSUSDT", "COMBOUSDT", "REBRAND", "2023-05", "Cocos-BCX -> COMBO"),
    SymbolMigration("TOMOUSDT", "VICUSDT", "REBRAND", "2023-11", "TomoChain -> Viction"),
    SymbolMigration("MCUSDT", "BEAMXUSDT", "REBRAND", "2023-11", "Merit Circle -> Beam (1:100)"),
    SymbolMigration("ANTUSDT", None, "COLLAPSE_DELIST", "2024-02", "Aragon DAO dissolution / delisting"),
    SymbolMigration("OCEANUSDT", "FETUSDT", "MERGER", "2024-07", "ASI Alliance merger into FET"),
    SymbolMigration("AGIXUSDT", "FETUSDT", "MERGER", "2024-07", "ASI Alliance merger into FET"),
    SymbolMigration("RNDRUSDT", "RENDERUSDT", "REBRAND", "2024-07", "Render ticker migration RNDR -> RENDER"),
    SymbolMigration("GALUSDT", "GUSDT", "REBRAND", "2024-07", "Galxe -> Gravity (1:60)"),
    SymbolMigration("FRONTUSDT", "SLFUSDT", "REBRAND", "2024-08", "Frontier -> Self Chain"),
    SymbolMigration("MATICUSDT", "POLUSDT", "REBRAND", "2024-09", "Polygon MATIC -> POL"),
    SymbolMigration("KLAYUSDT", "KAIAUSDT", "MERGER", "2024-10", "Klaytn + Finschia -> Kaia"),
    SymbolMigration("FTMUSDT", "SUSDT", "REBRAND", "2025-01", "Fantom FTM -> Sonic S"),
    SymbolMigration("EOSUSDT", "AUSDT", "REBRAND", "2025-05", "EOS -> Vaulta (A)"),
)

KNOWN_UM_MIGRATION_MAP: dict[str, SymbolMigration] = {m.old_symbol: m for m in KNOWN_UM_MIGRATIONS}


def is_delivery_symbol(symbol: str) -> bool:
    return bool(_DELIVERY_SUFFIX_RE.search(symbol))


def is_eligible_um_usdt_perpetual(symbol: str, *, exclude_stables: bool = True) -> bool:
    """Return True if ``symbol`` is a standard USDT-margined perpetual (not delivery/stable/leveraged)."""
    if not symbol.endswith("USDT") or is_delivery_symbol(symbol):
        return False
    base = symbol[: -len("USDT")]
    if not base:
        return False
    if exclude_stables and base in STABLE_BASES:
        return False
    if base.endswith(LEVERAGED_SUFFIXES):
        return False
    return True


def _utc_iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts_ms(value: int | str | datetime) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    s = str(value).strip()
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        dt = datetime.fromisoformat(s + "T00:00:00+00:00")
    else:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _open_ro_sqlite(db_path: Path) -> sqlite3.Connection:
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"PIT UM futures database not found: {resolved}")
    uri = f"file:{quote(resolved.as_posix())}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    return conn


@dataclass(frozen=True)
class PitMemberEntry:
    symbol: str
    rank: int
    trailing_quote_volume_usdt: float
    active_days_in_lookback: int
    age_days_as_of: float
    first_archive_ts_ms: int
    last_archive_ts_ms: int
    lifecycle_status: str
    evidence_confidence: str
    funding_archive_available: bool
    mark_archive_available: bool


@dataclass(frozen=True)
class PitPoolSnapshot:
    schema_version: str
    as_of_ts_ms: int
    as_of_utc: str
    rule_fingerprint_sha256: str
    dataset_manifest_sha256: str | None
    params: dict[str, Any]
    total_alive_eligible: int
    members: list[PitMemberEntry]
    excluded_summary: dict[str, int]
    confidence_breakdown: dict[str, int]
    delisted_member_count: int
    warnings: list[str]

    @property
    def symbols(self) -> list[str]:
        return [m.symbol for m in self.members]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["symbols"] = self.symbols
        return d


class PitUmUniverseEngine:
    """Strictly causal, read-only query engine over a versioned Binance UM PIT SQLite snapshot."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        manifest_path: Path | str | None = None,
        enforce_holdout_cutoff: bool = True,
        holdout_cutoff_ms: int = HOLDOUT_CUTOFF_MS,
    ) -> None:
        self.db_path = Path(db_path)
        self.enforce_holdout_cutoff = enforce_holdout_cutoff
        self.holdout_cutoff_ms = int(holdout_cutoff_ms)
        self._manifest_path = Path(manifest_path) if manifest_path else self.db_path.with_name("pit_manifest.json")
        self._manifest_sha256: str | None = None
        if self._manifest_path.is_file():
            self._manifest_sha256 = hashlib.sha256(self._manifest_path.read_bytes()).hexdigest()

    @property
    def dataset_manifest_sha256(self) -> str | None:
        return self._manifest_sha256

    def _validate_as_of(self, ts_ms: int) -> int:
        if self.enforce_holdout_cutoff and ts_ms >= self.holdout_cutoff_ms:
            raise ValueError(
                f"PIT_HOLDOUT_VIOLATION: requested as_of={_utc_iso(ts_ms)} >= holdout cutoff {_utc_iso(self.holdout_cutoff_ms)}"
            )
        return ts_ms

    def list_contracts(self, *, only_usdt_perpetual: bool = True) -> list[dict[str, Any]]:
        """Return all contract metadata rows (read-only)."""
        with _open_ro_sqlite(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM contracts ORDER BY symbol").fetchall()
        out = [dict(r) for r in rows]
        if only_usdt_perpetual:
            out = [r for r in out if is_eligible_um_usdt_perpetual(str(r["symbol"]), exclude_stables=False)]
        return out

    def eligible_contracts_as_of(
        self,
        as_of: int | str | datetime,
        *,
        min_active_days: int = 0,
        exclude_stables: bool = True,
        require_recent_bar_days: int = 3,
    ) -> list[dict[str, Any]]:
        """Return contracts causally observed trading on or before ``as_of`` and not yet delisted.

        Strict causality rule:
          - Never uses ``last_archive_ts_ms`` (future delisting date!) to decide whether a contract
            is alive *at* ``as_of``. Instead, liveness at ``as_of`` is established strictly by
            observing at least one closed daily bar within ``[as_of - require_recent_bar_days, as_of)``.
          - First-seen age is computed strictly from bars closed strictly before ``as_of``.
        """
        ts_ms = self._validate_as_of(_parse_ts_ms(as_of))
        recent_floor_ms = ts_ms - max(1, int(require_recent_bar_days)) * DAY_MS

        with _open_ro_sqlite(self.db_path) as conn:
            # Purely causal query: ONLY touches daily_klines with close_ts_ms <= ts_ms
            # (bar open_ts + DAY_MS <= ts_ms  <=>  open_ts <= ts_ms - DAY_MS).
            max_open_ts = ts_ms - DAY_MS
            rows = conn.execute(
                """
                SELECT
                    c.symbol,
                    c.lifecycle_status,
                    c.evidence_confidence,
                    c.funding_archive_months,
                    c.mark_archive_months,
                    c.migration_target,
                    MIN(d.day_ts_ms) AS causal_first_ts_ms,
                    MAX(d.day_ts_ms) AS causal_last_ts_ms,
                    COUNT(*) AS causal_days_observed
                FROM daily_klines d
                JOIN contracts c ON c.symbol = d.symbol
                WHERE d.day_ts_ms <= ?
                GROUP BY c.symbol
                HAVING MAX(d.day_ts_ms) >= ?
                ORDER BY c.symbol
                """,
                (max_open_ts, recent_floor_ms),
            ).fetchall()

        out: list[dict[str, Any]] = []
        for r in rows:
            sym = str(r["symbol"])
            if not is_eligible_um_usdt_perpetual(sym, exclude_stables=exclude_stables):
                continue
            first_ts = int(r["causal_first_ts_ms"])
            age_days = (ts_ms - first_ts) / DAY_MS
            if age_days < float(min_active_days):
                continue
            out.append({
                "symbol": sym,
                "causal_first_ts_ms": first_ts,
                "causal_last_ts_ms": int(r["causal_last_ts_ms"]),
                "causal_days_observed": int(r["causal_days_observed"]),
                "age_days_as_of": round(age_days, 2),
                "lifecycle_status": str(r["lifecycle_status"]),
                "evidence_confidence": str(r["evidence_confidence"]),
                "funding_archive_available": int(r["funding_archive_months"] or 0) > 0,
                "mark_archive_available": int(r["mark_archive_months"] or 0) > 0,
                "migration_target": r["migration_target"],
            })
        return out

    def dynamic_pool(
        self,
        rebalance_as_of: int | str | datetime,
        *,
        top_n: int = 20,
        lookback_days: int = 30,
        min_active_days: int = 14,
        min_lookback_bar_ratio: float = 0.70,
        min_quote_volume_usdt: float = 0.0,
        require_recent_bar_days: int = 3,
        exclude_stables: bool = True,
        deduplicate_migrations: bool = True,
        allowed_asset_classes: Sequence[str] | None = (AssetClass.CRYPTO_PERPETUAL.value,),
    ) -> PitPoolSnapshot:
        """Construct a strictly causal PIT dynamic Top-N pool at ``rebalance_as_of``.

        Causality guarantee:
          - Only daily bars with ``day_ts_ms + DAY_MS <= rebalance_ts_ms`` (closed strictly before
            the rebalance timestamp) are read.
          - Ranking uses trailing ``[rebalance_ts_ms - lookback_days, rebalance_ts_ms)`` quote volume.
          - Pure-Crypto asset-class filtering respects ticker-reuse split timestamps (e.g., ANTUSDT
            was Aragon Crypto before 2024-06 and a TradFi equity perp afterward) so 2026 TradFi
            labels NEVER erase historical crypto contracts and NEVER leak TradFi contracts into
            pure-Crypto pools.
        """
        ts_ms = self._validate_as_of(_parse_ts_ms(rebalance_as_of))
        max_open_ts = ts_ms - DAY_MS
        lookback_start_ms = ts_ms - int(lookback_days) * DAY_MS
        recent_floor_ms = ts_ms - max(1, int(require_recent_bar_days)) * DAY_MS
        min_bars_req = max(1, int(lookback_days * float(min_lookback_bar_ratio)))
        allowed_ac = tuple(sorted(set(allowed_asset_classes))) if allowed_asset_classes is not None else None

        params = {
            "top_n": int(top_n),
            "lookback_days": int(lookback_days),
            "min_active_days": int(min_active_days),
            "min_lookback_bar_ratio": float(min_lookback_bar_ratio),
            "min_quote_volume_usdt": float(min_quote_volume_usdt),
            "require_recent_bar_days": int(require_recent_bar_days),
            "exclude_stables": bool(exclude_stables),
            "deduplicate_migrations": bool(deduplicate_migrations),
            "allowed_asset_classes": list(allowed_ac) if allowed_ac is not None else None,
        }
        rule_fp = hashlib.sha256(
            json.dumps({"schema": SCHEMA_VERSION, "params": params}, sort_keys=True).encode("utf-8")
        ).hexdigest()

        with _open_ro_sqlite(self.db_path) as conn:
            cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(contracts)").fetchall()}
            has_ac = "asset_class" in cols
            has_split = "ticker_reuse_split_ts_ms" in cols
            ac_expr = "c.asset_class" if has_ac else "NULL AS asset_class"
            split_expr = "c.ticker_reuse_split_ts_ms" if has_split else "NULL AS ticker_reuse_split_ts_ms"
            rows = conn.execute(
                f"""
                WITH causal_life AS (
                    SELECT symbol, MIN(day_ts_ms) AS causal_first_ts, MAX(day_ts_ms) AS causal_last_ts
                    FROM daily_klines
                    WHERE day_ts_ms <= ?
                    GROUP BY symbol
                ),
                trailing AS (
                    SELECT
                        symbol,
                        SUM(quote_volume) AS trailing_qv,
                        COUNT(*) AS bars_in_lookback,
                        MAX(day_ts_ms) AS recent_bar_ts
                    FROM daily_klines
                    WHERE day_ts_ms >= ? AND day_ts_ms <= ?
                    GROUP BY symbol
                )
                SELECT
                    t.symbol,
                    t.trailing_qv,
                    t.bars_in_lookback,
                    t.recent_bar_ts,
                    cl.causal_first_ts,
                    c.first_archive_ts_ms,
                    c.last_archive_ts_ms,
                    c.contract_type,
                    c.lifecycle_status,
                    c.evidence_confidence,
                    c.funding_archive_months,
                    c.mark_archive_months,
                    c.migration_target,
                    {ac_expr},
                    {split_expr}
                FROM trailing t
                JOIN causal_life cl ON cl.symbol = t.symbol
                JOIN contracts c ON c.symbol = t.symbol
                ORDER BY t.trailing_qv DESC, t.symbol ASC
                """,
                (max_open_ts, lookback_start_ms, max_open_ts),
            ).fetchall()

        excluded: dict[str, int] = {
            "non_usdt_or_delivery_or_stable": 0,
            "non_matching_asset_class": 0,
            "not_recently_trading_or_delisted": 0,
            "insufficient_listing_age": 0,
            "insufficient_lookback_bars": 0,
            "below_min_quote_volume": 0,
            "migration_overlap_deduped": 0,
        }

        candidates: list[dict[str, Any]] = []
        for r in rows:
            sym = str(r["symbol"])
            if not is_eligible_um_usdt_perpetual(sym, exclude_stables=exclude_stables):
                excluded["non_usdt_or_delivery_or_stable"] += 1
                continue
            # Effective asset class at ``ts_ms`` (honoring ticker-reuse split for e.g. ANTUSDT)
            raw_ac = str(r["asset_class"] or "") or classify_um_asset_class(
                sym, contract_type=r["contract_type"]
            ).value
            split_ms = r["ticker_reuse_split_ts_ms"]
            if split_ms is None and sym in KNOWN_TICKER_REUSE_SPLITS_MS:
                split_ms = KNOWN_TICKER_REUSE_SPLITS_MS[sym]
            eff_ac = AssetClass.CRYPTO_PERPETUAL.value if (split_ms is not None and ts_ms < int(split_ms)) else raw_ac
            if allowed_ac is not None and eff_ac not in allowed_ac:
                excluded["non_matching_asset_class"] += 1
                continue
            if int(r["recent_bar_ts"]) < recent_floor_ms:
                excluded["not_recently_trading_or_delisted"] += 1
                continue
            age_days = (ts_ms - int(r["causal_first_ts"])) / DAY_MS
            if age_days < float(min_active_days):
                excluded["insufficient_listing_age"] += 1
                continue
            bars = int(r["bars_in_lookback"])
            if bars < min_bars_req:
                excluded["insufficient_lookback_bars"] += 1
                continue
            qv = float(r["trailing_qv"] or 0.0)
            if qv < float(min_quote_volume_usdt):
                excluded["below_min_quote_volume"] += 1
                continue
            eff_lifecycle = (
                LifecycleStatus.DELISTED_GONE_FROM_EXCHANGEINFO.value
                if (split_ms is not None and ts_ms < int(split_ms))
                else str(r["lifecycle_status"])
            )
            candidates.append({
                "symbol": sym,
                "trailing_qv": qv,
                "bars_in_lookback": bars,
                "age_days": age_days,
                "first_archive_ts_ms": int(r["first_archive_ts_ms"]),
                "last_archive_ts_ms": int(r["last_archive_ts_ms"]),
                "lifecycle_status": eff_lifecycle,
                "evidence_confidence": str(r["evidence_confidence"]),
                "funding_archive_available": int(r["funding_archive_months"] or 0) > 0,
                "mark_archive_available": int(r["mark_archive_months"] or 0) > 0,
                "migration_target": r["migration_target"],
            })

        # Anti-double-counting: if both old and migrated new ticker are alive simultaneously during
        # a brief swap window, retain the higher-trailing-volume contract.
        final_candidates: list[dict[str, Any]] = []
        if deduplicate_migrations:
            seen_targets: set[str] = set()
            cand_syms = {c["symbol"] for c in candidates}
            for c in candidates:
                sym = c["symbol"]
                mig = KNOWN_UM_MIGRATION_MAP.get(sym)
                if mig and mig.new_symbol and mig.new_symbol in cand_syms:
                    canonical_key = mig.new_symbol
                else:
                    canonical_key = sym
                if canonical_key in seen_targets:
                    excluded["migration_overlap_deduped"] += 1
                    continue
                seen_targets.add(canonical_key)
                final_candidates.append(c)
        else:
            final_candidates = candidates

        selected = final_candidates[: int(top_n)]
        members: list[PitMemberEntry] = []
        conf_counts: dict[str, int] = {}
        delisted_cnt = 0
        for rank_idx, c in enumerate(selected, start=1):
            conf = c["evidence_confidence"]
            conf_counts[conf] = conf_counts.get(conf, 0) + 1
            if c["lifecycle_status"] != LifecycleStatus.ACTIVE_TRADING.value:
                delisted_cnt += 1
            members.append(
                PitMemberEntry(
                    symbol=c["symbol"],
                    rank=rank_idx,
                    trailing_quote_volume_usdt=round(c["trailing_qv"], 2),
                    active_days_in_lookback=c["bars_in_lookback"],
                    age_days_as_of=round(c["age_days"], 2),
                    first_archive_ts_ms=c["first_archive_ts_ms"],
                    last_archive_ts_ms=c["last_archive_ts_ms"],
                    lifecycle_status=c["lifecycle_status"],
                    evidence_confidence=conf,
                    funding_archive_available=c["funding_archive_available"],
                    mark_archive_available=c["mark_archive_available"],
                )
            )

        warnings: list[str] = []
        if len(members) < int(top_n):
            warnings.append(f"POOL_SIZE_BELOW_TOP_N:{len(members)}<{top_n}")

        return PitPoolSnapshot(
            schema_version=SCHEMA_VERSION,
            as_of_ts_ms=ts_ms,
            as_of_utc=_utc_iso(ts_ms),
            rule_fingerprint_sha256=rule_fp,
            dataset_manifest_sha256=self._manifest_sha256,
            params=params,
            total_alive_eligible=len(final_candidates),
            members=members,
            excluded_summary=excluded,
            confidence_breakdown=conf_counts,
            delisted_member_count=delisted_cnt,
            warnings=warnings,
        )

    def schedule_pools(
        self,
        rebalance_dates: Sequence[int | str | datetime],
        *,
        top_n: int = 20,
        lookback_days: int = 30,
        min_active_days: int = 14,
        min_lookback_bar_ratio: float = 0.70,
        min_quote_volume_usdt: float = 0.0,
        allowed_asset_classes: Sequence[str] | None = (AssetClass.CRYPTO_PERPETUAL.value,),
    ) -> list[PitPoolSnapshot]:
        """Generate reproducible PIT dynamic pool snapshots across a sequence of rebalance timestamps."""
        return [
            self.dynamic_pool(
                dt,
                top_n=top_n,
                lookback_days=lookback_days,
                min_active_days=min_active_days,
                min_lookback_bar_ratio=min_lookback_bar_ratio,
                min_quote_volume_usdt=min_quote_volume_usdt,
                allowed_asset_classes=allowed_asset_classes,
            )
            for dt in rebalance_dates
        ]


def compute_pool_turnover_and_overlap(
    snapshots: Sequence[PitPoolSnapshot],
    static_pool: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Summarize membership churn, delisted representation, and static-pool survivorship overlap."""
    if not snapshots:
        return {"n_snapshots": 0}
    distinct_syms: set[str] = set()
    delisted_syms: set[str] = set()
    churn_rates: list[float] = []
    overlaps: list[float] = []
    static_set = set(static_pool) if static_pool else None

    prev_set: set[str] | None = None
    for snap in snapshots:
        cur_set = set(snap.symbols)
        distinct_syms.update(cur_set)
        for m in snap.members:
            if m.lifecycle_status != LifecycleStatus.ACTIVE_TRADING.value:
                delisted_syms.add(m.symbol)
        if prev_set is not None and cur_set:
            added = len(cur_set - prev_set)
            churn_rates.append(added / len(cur_set))
        if static_set is not None and cur_set:
            overlaps.append(len(cur_set & static_set) / len(cur_set))
        prev_set = cur_set

    return {
        "n_snapshots": len(snapshots),
        "first_as_of_utc": snapshots[0].as_of_utc,
        "last_as_of_utc": snapshots[-1].as_of_utc,
        "distinct_symbols_ever_selected": len(distinct_syms),
        "delisted_symbols_ever_selected": sorted(delisted_syms),
        "delisted_symbol_count": len(delisted_syms),
        "mean_rebalance_turnover_ratio": round(sum(churn_rates) / len(churn_rates), 4) if churn_rates else 0.0,
        "mean_overlap_with_static_pool": round(sum(overlaps) / len(overlaps), 4) if overlaps else None,
        "min_overlap_with_static_pool": round(min(overlaps), 4) if overlaps else None,
        "max_overlap_with_static_pool": round(max(overlaps), 4) if overlaps else None,
    }
