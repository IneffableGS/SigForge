"""Read-only data hygiene and ``tradable_mask`` filtering for offline research.

Provides deterministic, non-silent filtering of perpetual bar datasets without
modifying any SQLite schema or writing to repository stores:
- Excludes zero/null/non-finite volume bars (e.g. pre-listing zero-volume rows).
- Excludes non-positive or non-finite close prices.
- Isolates known delisted/reused ticker anomalies (``ANTUSDT``, ``NUUSDT``).
- Excludes non-crypto contracts (TradFi, composite index, pre-market perpetuals).
- Emits an explicit ``DataHygieneSummary`` with per-reason exclusion counts.
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer0_universe.research_universe import DELISTED_INDEX_PERPETUALS

KNOWN_SYMBOL_REUSE_EXCLUSIONS: frozenset[str] = frozenset({"ANTUSDT", "NUUSDT"})
NON_CRYPTO_CONTRACT_MARKERS: tuple[str, ...] = ("TRADIFI", "TRADFI", "PRE_MARKET", "INDEX")
STORE_RELPATH = Path("research") / "universe100" / "perp_daily.db"


@dataclass(frozen=True)
class DataHygieneSummary:
    """Explicit, non-silent audit summary of tradable_mask exclusions."""

    total_rows_scanned: int
    tradable_rows: int
    excluded_zero_or_null_volume_rows: int
    excluded_invalid_close_rows: int
    excluded_reuse_symbol_rows: int
    excluded_non_crypto_rows: int
    excluded_reuse_symbols: tuple[str, ...]
    excluded_non_crypto_symbols: tuple[str, ...]
    symbols_retained: int
    volume_column_checked: bool

    def reason_counts(self) -> dict[str, int]:
        return {
            "zero_or_null_volume": self.excluded_zero_or_null_volume_rows,
            "invalid_close": self.excluded_invalid_close_rows,
            "symbol_reuse_anomaly": self.excluded_reuse_symbol_rows,
            "non_crypto_contract": self.excluded_non_crypto_rows,
        }

    def total_excluded_rows(self) -> int:
        return (
            self.excluded_zero_or_null_volume_rows
            + self.excluded_invalid_close_rows
            + self.excluded_reuse_symbol_rows
            + self.excluded_non_crypto_rows
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "stat_kind": "EXPLORATORY",
            "total_rows_scanned": self.total_rows_scanned,
            "tradable_rows": self.tradable_rows,
            "total_excluded_rows": self.total_excluded_rows(),
            "excluded_zero_or_null_volume_rows": self.excluded_zero_or_null_volume_rows,
            "excluded_invalid_close_rows": self.excluded_invalid_close_rows,
            "excluded_reuse_symbol_rows": self.excluded_reuse_symbol_rows,
            "excluded_non_crypto_rows": self.excluded_non_crypto_rows,
            "excluded_reuse_symbols": list(self.excluded_reuse_symbols),
            "excluded_non_crypto_symbols": list(self.excluded_non_crypto_symbols),
            "excluded_non_crypto_count": len(self.excluded_non_crypto_symbols),
            "symbols_retained": self.symbols_retained,
            "volume_column_checked": self.volume_column_checked,
            "reason_counts": self.reason_counts(),
        }


@dataclass(frozen=True)
class TradableDailyBars:
    """Filtered read-only daily closes/volumes with explicit hygiene report."""

    closes: dict[str, dict[str, float]]
    quote_volumes: dict[str, dict[str, float]]
    tradable_mask: dict[str, dict[str, bool]] | None
    hygiene: DataHygieneSummary


def is_non_crypto_contract(
    symbol: str,
    *,
    contract_type: str | None = None,
    underlying_type: str | None = None,
) -> bool:
    """Classify non-crypto contracts (TradFi, composite index, pre-market)."""
    sym = str(symbol).strip().upper()
    if sym in DELISTED_INDEX_PERPETUALS:
        return True
    ctype = str(contract_type or "").strip().upper()
    utype = str(underlying_type or "").strip().upper()
    if ctype == "PERPETUAL" and utype == "COIN":
        return False
    if any(marker in ctype for marker in NON_CRYPTO_CONTRACT_MARKERS):
        return True
    if utype and utype != "COIN":
        return True
    if ctype and ctype != "PERPETUAL":
        return True
    return False


def _normalize_contract_types(
    contract_types: Mapping[str, Any] | None,
) -> dict[str, tuple[str | None, str | None]]:
    out: dict[str, tuple[str | None, str | None]] = {}
    if not contract_types:
        return out
    for raw_sym, raw_val in contract_types.items():
        sym = str(raw_sym).strip().upper()
        if not sym:
            continue
        if isinstance(raw_val, tuple) and len(raw_val) >= 2:
            out[sym] = (
                str(raw_val[0]) if raw_val[0] is not None else None,
                str(raw_val[1]) if raw_val[1] is not None else None,
            )
        elif isinstance(raw_val, Mapping):
            out[sym] = (
                str(raw_val.get("contract_type")) if raw_val.get("contract_type") is not None else None,
                str(raw_val.get("underlying_type")) if raw_val.get("underlying_type") is not None else None,
            )
        else:
            out[sym] = (str(raw_val) if raw_val is not None else None, None)
    return out


def build_tradable_mask(
    closes_by_symbol: Mapping[str, Sequence[float]],
    *,
    volumes_by_symbol: Mapping[str, Sequence[float]] | None = None,
    contract_types: Mapping[str, Any] | None = None,
    reuse_exclusions: Iterable[str] = KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    exclude_non_crypto: bool = True,
    min_volume: float = 0.0,
) -> tuple[dict[str, np.ndarray], DataHygieneSummary]:
    """Build per-symbol boolean ``tradable_mask`` over aligned price/volume arrays.

    Every excluded symbol or bar is explicitly accounted for in ``DataHygieneSummary``.
    """
    reuse_set = {str(s).strip().upper() for s in reuse_exclusions if str(s).strip()}
    ctype_map = _normalize_contract_types(contract_types)
    vol_lookup = (
        {str(s).strip().upper(): vals for s, vals in volumes_by_symbol.items() if str(s).strip()}
        if volumes_by_symbol is not None
        else None
    )

    masks: dict[str, np.ndarray] = {}
    total_rows = 0
    tradable_rows = 0
    excl_zero_vol = 0
    excl_bad_close = 0
    excl_reuse_rows = 0
    excl_non_crypto_rows = 0
    excl_reuse_syms: set[str] = set()
    excl_non_crypto_syms: set[str] = set()
    volume_checked = vol_lookup is not None

    for raw_sym in sorted(closes_by_symbol, key=lambda s: str(s).strip().upper()):
        sym = str(raw_sym).strip().upper()
        if not sym:
            continue
        close_arr = np.asarray(closes_by_symbol[raw_sym], dtype=np.float64)
        n = int(close_arr.size)
        total_rows += n

        if sym in reuse_set:
            excl_reuse_syms.add(sym)
            excl_reuse_rows += n
            masks[sym] = np.zeros(n, dtype=bool)
            continue

        ct, ut = ctype_map.get(sym, (None, None))
        if exclude_non_crypto and is_non_crypto_contract(sym, contract_type=ct, underlying_type=ut):
            excl_non_crypto_syms.add(sym)
            excl_non_crypto_rows += n
            masks[sym] = np.zeros(n, dtype=bool)
            continue

        valid_close = np.isfinite(close_arr) & (close_arr > 0.0)
        bad_close_count = int(np.sum(~valid_close))
        excl_bad_close += bad_close_count

        if vol_lookup is not None and sym in vol_lookup:
            vol_arr = np.asarray(vol_lookup[sym], dtype=np.float64)
            if vol_arr.size != n:
                raise ValueError(f"volume length {vol_arr.size} != close length {n} for {sym}")
            valid_vol = np.isfinite(vol_arr) & (vol_arr > float(min_volume))
            # Count zero/null volume rows among otherwise price-valid bars to avoid double counting
            excl_zero_vol += int(np.sum(valid_close & (~valid_vol)))
            mask = valid_close & valid_vol
        else:
            mask = valid_close

        masks[sym] = mask
        tradable_rows += int(np.sum(mask))

    symbols_retained = sum(1 for m in masks.values() if bool(np.any(m)))
    summary = DataHygieneSummary(
        total_rows_scanned=total_rows,
        tradable_rows=tradable_rows,
        excluded_zero_or_null_volume_rows=excl_zero_vol,
        excluded_invalid_close_rows=excl_bad_close,
        excluded_reuse_symbol_rows=excl_reuse_rows,
        excluded_non_crypto_rows=excl_non_crypto_rows,
        excluded_reuse_symbols=tuple(sorted(excl_reuse_syms)),
        excluded_non_crypto_symbols=tuple(sorted(excl_non_crypto_syms)),
        symbols_retained=symbols_retained,
        volume_column_checked=volume_checked,
    )
    return masks, summary


def _ro_connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_tradable_daily_bars(
    data_dir: Path | str,
    *,
    reuse_exclusions: Iterable[str] = KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    exclude_non_crypto: bool = True,
    min_quote_volume: float = 0.0,
    include_mask: bool = False,
) -> TradableDailyBars:
    """Read ``perp_daily.db`` strictly ``mode=ro`` and apply ``tradable_mask`` hygiene."""
    db_path = Path(data_dir) / STORE_RELPATH
    reuse_set = {str(s).strip().upper() for s in reuse_exclusions if str(s).strip()}

    closes: dict[str, dict[str, float]] = {}
    quote_volumes: dict[str, dict[str, float]] = {}
    mask_map: dict[str, dict[str, bool]] | None = {} if include_mask else None

    total_rows = 0
    tradable_rows = 0
    excl_zero_vol = 0
    excl_bad_close = 0
    excl_reuse_rows = 0
    excl_non_crypto_rows = 0
    excl_reuse_syms: set[str] = set()
    excl_non_crypto_syms: set[str] = set()
    non_crypto_catalog: set[str] = set()

    with closing(_ro_connect(db_path)) as conn:
        tables = {
            str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "daily_bars" not in tables:
            raise sqlite3.OperationalError("missing table daily_bars")

        if exclude_non_crypto and "contract_types" in tables:
            ct_cols = {
                str(r[1]) for r in conn.execute("PRAGMA table_info(contract_types)")
            }
            if "underlying_type" in ct_cols:
                ct_rows = conn.execute(
                    "SELECT symbol, contract_type, underlying_type FROM contract_types"
                )
                for sym, ctype, utype in ct_rows:
                    s_up = str(sym).strip().upper()
                    if is_non_crypto_contract(s_up, contract_type=ctype, underlying_type=utype):
                        non_crypto_catalog.add(s_up)
            elif "contract_type" in ct_cols:
                for sym, ctype in conn.execute("SELECT symbol, contract_type FROM contract_types"):
                    s_up = str(sym).strip().upper()
                    if is_non_crypto_contract(s_up, contract_type=ctype):
                        non_crypto_catalog.add(s_up)

        bar_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(daily_bars)")}
        has_qvol = "quote_volume" in bar_cols
        query = (
            "SELECT symbol, day, close, quote_volume FROM daily_bars"
            if has_qvol
            else "SELECT symbol, day, close, NULL FROM daily_bars"
        )

        for raw_sym, raw_day, raw_close, raw_qvol in conn.execute(query):
            total_rows += 1
            sym = str(raw_sym).strip().upper()
            day = str(raw_day)

            if sym in reuse_set:
                excl_reuse_syms.add(sym)
                excl_reuse_rows += 1
                if mask_map is not None:
                    mask_map.setdefault(sym, {})[day] = False
                continue

            if exclude_non_crypto and (sym in non_crypto_catalog or sym in DELISTED_INDEX_PERPETUALS):
                excl_non_crypto_syms.add(sym)
                excl_non_crypto_rows += 1
                if mask_map is not None:
                    mask_map.setdefault(sym, {})[day] = False
                continue

            try:
                cval = float(raw_close) if raw_close is not None else float("nan")
            except (TypeError, ValueError):
                cval = float("nan")
            if not math.isfinite(cval) or cval <= 0.0:
                excl_bad_close += 1
                if mask_map is not None:
                    mask_map.setdefault(sym, {})[day] = False
                continue

            if has_qvol:
                try:
                    qv = float(raw_qvol) if raw_qvol is not None else float("nan")
                except (TypeError, ValueError):
                    qv = float("nan")
                if not math.isfinite(qv) or qv <= float(min_quote_volume):
                    excl_zero_vol += 1
                    if mask_map is not None:
                        mask_map.setdefault(sym, {})[day] = False
                    continue
                quote_volumes.setdefault(sym, {})[day] = qv

            closes.setdefault(sym, {})[day] = cval
            tradable_rows += 1
            if mask_map is not None:
                mask_map.setdefault(sym, {})[day] = True

    hygiene = DataHygieneSummary(
        total_rows_scanned=total_rows,
        tradable_rows=tradable_rows,
        excluded_zero_or_null_volume_rows=excl_zero_vol,
        excluded_invalid_close_rows=excl_bad_close,
        excluded_reuse_symbol_rows=excl_reuse_rows,
        excluded_non_crypto_rows=excl_non_crypto_rows,
        excluded_reuse_symbols=tuple(sorted(excl_reuse_syms)),
        excluded_non_crypto_symbols=tuple(sorted(excl_non_crypto_syms)),
        symbols_retained=len(closes),
        volume_column_checked=has_qvol,
    )
    return TradableDailyBars(
        closes=closes,
        quote_volumes=quote_volumes,
        tradable_mask=mask_map,
        hygiene=hygiene,
    )


__all__ = [
    "DataHygieneSummary",
    "KNOWN_SYMBOL_REUSE_EXCLUSIONS",
    "NON_CRYPTO_CONTRACT_MARKERS",
    "STORE_RELPATH",
    "TradableDailyBars",
    "build_tradable_mask",
    "is_non_crypto_contract",
    "load_tradable_daily_bars",
]
