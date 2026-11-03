"""Regime label store + point-in-time annotation (ADR-0509 AD-1/AD-2, HR-3).

- RegimeLabelStore: persisted (ts, symbol, label, label_version, source) rows.
  ts granularity is calendar day (ISO date) - regime is a daily-scale
  concept (RegimeEngineV3 uses MA/vol over daily bars; rows with source
  'regime_engine_v2' are historical labels from the removed legacy engine); factor/signal slicing
  both query by the date part of the measurement ts.
- label_regime_from_bars: PURE point-in-time label from an OHLCV window.
  HR-3: the caller must supply bars ENDING at the label ts
  (label(ts) = f(data[:ts])); this function never looks at future data.
  fg/news are intentionally absent: the engine degrades event_risk to 0 and
  still yields trending / ranging / high_volatility from vol/MA features
  (P0 probe: regime-pit-data-probe.md).
- detect_training_regime (full-window training annotation) is NEVER used by
  this module (HR-3 / guardrail 2).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS regime_label (
    ts TEXT NOT NULL,
    symbol TEXT NOT NULL,
    label TEXT NOT NULL,
    label_version TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'regime_engine_v2',
    PRIMARY KEY (ts, symbol, label_version)
);
CREATE INDEX IF NOT EXISTS idx_regime_label_label ON regime_label(label, ts);
"""

DEFAULT_LABEL_VERSION = "pit_v3"
DEFAULT_LABEL_SOURCE = "regime_engine_v3"


class RegimeLabelStore:
    """Point-in-time regime labels (ADR-0509 D7=A). Upsert per (ts, symbol, version)."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._path = str(db_path)
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        with self._conn:
            self._conn.executescript(_SCHEMA)

    @property
    def path(self) -> str:
        return self._path

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "RegimeLabelStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def upsert(
        self,
        ts: str,
        symbol: str,
        label: str,
        *,
        label_version: str = DEFAULT_LABEL_VERSION,
        source: str = DEFAULT_LABEL_SOURCE,
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO regime_label"
                " (ts, symbol, label, label_version, source) VALUES (?, ?, ?, ?, ?)",
                (ts, symbol, label, label_version, source),
            )

    def label_for(
        self,
        ts: str,
        symbol: str,
        *,
        label_version: str = DEFAULT_LABEL_VERSION,
    ) -> str | None:
        row = self._conn.execute(
            "SELECT label FROM regime_label WHERE ts = ? AND symbol = ? AND label_version = ?",
            (ts, symbol, label_version),
        ).fetchone()
        return row[0] if row else None

    def list_ts(
        self,
        regime: str,
        symbol: str,
        *,
        label_version: str = DEFAULT_LABEL_VERSION,
    ) -> list[str]:
        rows = self._conn.execute(
            "SELECT ts FROM regime_label WHERE label = ? AND symbol = ?"
            " AND label_version = ? ORDER BY ts",
            (regime, symbol, label_version),
        ).fetchall()
        return [r[0] for r in rows]

    def label_map(
        self,
        symbol: str,
        *,
        label_version: str = DEFAULT_LABEL_VERSION,
    ) -> dict[str, str]:
        """ts -> label snapshot for one symbol/version (fast slicing lookups)."""
        rows = self._conn.execute(
            "SELECT ts, label FROM regime_label WHERE symbol = ? AND label_version = ?",
            (symbol, label_version),
        ).fetchall()
        return {r[0]: r[1] for r in rows}

    def label_provider(
        self,
        symbol: str,
        *,
        label_version: str = DEFAULT_LABEL_VERSION,
    ):
        """Callable[[str], str | None]: ts -> label (None = no annotation)."""
        labels = self.label_map(symbol, label_version=label_version)

        def provider(ts: str) -> str | None:
            return labels.get(str(ts)[:10])

        return provider


def label_regime_from_bars(
    ohlcv_bars,
    *,
    symbol: str = "SYNTHETIC",
    fear_greed_index: int | None = None,
) -> str:
    """Pure point-in-time state-only regime label from an OHLCV window (HR-3)."""
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    snapshot = MarketSnapshot(
        symbol=symbol,
        ohlcv=list(ohlcv_bars),
        fear_greed_index=fear_greed_index,
    )
    return RegimeEngineV3().assess(snapshot).dominant


def pit_momentum_trending(
    closes_up_to_t: list[float],
    *,
    lookback: int,
    threshold: float = 0.02,
) -> bool | None:
    """Generic PIT momentum-trend predicate (strict, no fallback).

    Trending iff ``abs(close[t] / close[t-lookback] - 1) > threshold`` where
    ``closes_up_to_t`` ends at t (PIT: only data[:t] is visible, so future
    data cannot leak by construction). Returns None when fewer than
    ``lookback + 1`` closes exist, on zero division, or on non-finite
    inputs — never a clamped/fallback label. No symbol, market, hypothesis,
    horizon, or engine concepts here; callers bind those.
    """
    import math

    if (
        not isinstance(lookback, int)
        or isinstance(lookback, bool)
        or lookback <= 0
    ):
        raise ValueError(f"lookback must be a positive int, got {lookback!r}")
    closes = list(closes_up_to_t)
    if len(closes) < lookback + 1:
        return None
    base = float(closes[-lookback - 1])
    last = float(closes[-1])
    if not base:
        return None
    momentum = last / base - 1.0
    if not math.isfinite(momentum):
        return None
    return abs(momentum) > float(threshold)


def annotate_regime_labels(
    store: RegimeLabelStore,
    symbol: str,
    *,
    ts_list: list[str],
    ohlcv_provider,
    fg_provider=None,
    label_version: str = DEFAULT_LABEL_VERSION,
    lookback_days: int = 70,
) -> dict[str, int]:
    """Incrementally annotate PIT regime labels (ADR-0510 AD-1/AD-5/AD-7).

    - ohlcv_provider(day, lookback_days) -> list[OHLCVBar] window ENDING at ts
      (data[:ts], HR-1); empty/raise = no annotation for that ts.
    - fg_provider(day) -> int | None (AD-3); missing fg is passed as None
      (event_risk degrades to 0 inside the engine - D7, never fabricated).
    - Only ts with a successful PIT window are written; missing/failed ts are
      NOT written and no fallback/unknown/future-backfill entries are created
      (D7: regime_label holds only real PIT labels).
    - Existing labels for the version are skipped (incremental idempotent).

    Returns {"labelled": n, "skipped_existing": n, "failed": n}.
    """
    annotated = 0
    skipped = 0
    failed = 0
    for ts in ts_list:
        day = str(ts)[:10]
        if store.label_for(day, symbol, label_version=label_version) is not None:
            skipped += 1
            continue
        try:
            bars = ohlcv_provider(day, lookback_days)
            if not bars:
                failed += 1
                continue
            fg_value = None
            if fg_provider is not None:
                fg_value = fg_provider(day)
            label = label_regime_from_bars(
                bars, symbol=symbol, fear_greed_index=fg_value
            )
        except Exception:
            failed += 1
            continue
        store.upsert(day, symbol, label, label_version=label_version)
        annotated += 1
    return {"labelled": annotated, "skipped_existing": skipped, "failed": failed}
