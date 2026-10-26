"""CryptoHFTData orderbook -> 5s BBO canonical pipeline (API-first, zero-raw).

Contract (approved M2-B, Model 2 evidence):
  - source: CryptoHFTData ``binance_futures`` orderbook hourly parquet objects
  - architecture: bounded hourly fetch -> in-memory snapshot/update replay ->
    per-event best bid/ask -> 5s BBO canonical parquet (per symbol per day)
  - no raw forecast layer retention; source-object sha256 captured at fetch
  - fail-closed: missing hour, missing anchor, update-id chain gap (grouped
    current.pu != previous.final u), non-advancing final id, duplicate-with-
    differing-rows, disorder, crossed book, invalid price/qty, source hash
    change all raise. No U == pu + 1 / X + 1 requirement (official reply
    2026-08-30); retry exact dedup and side='noop' sequence rows are
    tolerated; covered/stale events skipped by the provider are not gaps.
"""

from __future__ import annotations

import hashlib
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import zstandard as zstd

EXCHANGE = "binance_futures"
DATA_TYPE = "orderbook"
API_BASE = "https://api.cryptohftdata.com"
DOWNLOAD_ENDPOINT = f"{API_BASE}/download"
BBO_SECONDS = 5
BBO_MS = BBO_SECONDS * 1000
TRANSFORM_VERSION = "v1"
DECIMAL_TYPE = pa.decimal128(30, 12)


@dataclass(frozen=True)
class SourceAdapterContract:
    """Source-neutral contract every forecast layer source adapter must declare.

    Source-native validation (schema/snapshot/update/completeness) and
    canonical BBO validation (book invariants, 5s determinism) are two
    separate layers: proving L2 (book invariants) does NOT prove research layer/decision layer
    (event/source completeness).
    """

    source_id: str
    source_version: str
    object_identity: str
    event_time_field: str
    source_sequence_fields: tuple[str, ...]
    snapshot_semantics: str
    update_semantics: str
    completeness_semantics: str
    update_id_semantics: str
    completeness_claimed: bool


CRYPTOHFTDATA_ADAPTER_CONTRACT = SourceAdapterContract(
    source_id="cryptohftdata",
    source_version="0.7.0",
    object_identity="[exchange]/[YYYY-MM-DD]/[HH]/[symbol]_orderbook.parquet",
    event_time_field="event_time",
    source_sequence_fields=(
        "first_update_id",
        "final_update_id",
        "prev_final_update_id",
        "last_update_id",
    ),
    snapshot_semantics="event_type='snapshot' rows carry full-book levels at hour "
    "boundary with last_update_id; anchors replay within the hour",
    update_semantics="event_type='update' rows carry level changes (qty=0 deletes); "
    "applied in event_time order after snapshot anchor",
    completeness_semantics="per-symbol-hour completeness NOT PROVEN; "
    "/v1/status is exchange-hour min_objects only",
    update_id_semantics=(
        "binance-native pu-chain (grouped events): current.pu == previous.final "
        "u with current.final advancing; snapshot final_update_id is "
        "last_update_id alias; hour-start local checkpoints carry preceding "
        "hour final u; no U == pu + 1 requirement"
    ),
    completeness_claimed=False,
)


def source_native_validation(
    _meta: dict[str, Any],
) -> dict[str, bool]:
    """Declared source-native evidence levels for the CryptoHFTData adapter.

    Universe layer/data layer/forecast layer are achievable; research layer (event completeness) and decision layer (source
    completeness) are NOT claimed: the official reply confirms field semantics
    and the pu chain but explicitly provides no raw-frame completeness
    guarantee or per-symbol/hour completeness certificate.
    """
    return {
        "L0_metadata_existence": True,
        "L1_schema_parse_valid": True,
        "L2_book_state_invariants": True,
        "L3_event_completeness": False,
        "L4_source_completeness": False,
    }


def canonical_bbo_validation(df: pd.DataFrame) -> list[str]:
    """Source-agnostic canonical BBO invariants. Returns problem list."""
    problems: list[str] = []
    if df.empty:
        return ["empty canonical frame"]
    if "bucket_start_ms" not in df.columns:
        return ["missing bucket_start_ms"]
    ts = df["bucket_start_ms"].astype("int64").tolist()
    if ts != sorted(ts) or len(set(ts)) != len(ts):
        problems.append("bucket_start_ms not monotonic/unique")
    for idx, row in df.iterrows():
        bid = _dec(row["best_bid"])
        ask = _dec(row["best_ask"])
        bq = _dec(row["best_bid_qty"])
        aq = _dec(row["best_ask_qty"])
        if bid <= 0 or ask <= 0 or bq < 0 or aq < 0:
            problems.append(f"row {idx}: invalid price/qty")
        if bid >= ask:
            problems.append(f"row {idx}: crossed book bid={bid} ask={ask}")
    return problems

REQUIRED_COLUMNS = {
    "event_time",
    "first_update_id",
    "final_update_id",
    "prev_final_update_id",
    "side",
    "price",
    "quantity",
}


class OrderbookBBOError(RuntimeError):
    """Fail-closed pipeline error."""


class MissingHourError(OrderbookBBOError):
    """Source object does not exist (404)."""


def object_key(symbol: str, day: str, hour: int) -> str:
    return f"{EXCHANGE}/{day}/{hour:02d}/{symbol}_{DATA_TYPE}.parquet"


def fetch_hour_raw(
    key: str,
    *,
    api_key: str | None = None,
    timeout: int = 120,
    retries: int = 4,
    base_delay_s: float = 2.0,
    pacing_s: float = 0.0,
) -> bytes:
    """GET one hourly object; return raw stored bytes (compressed as stored).

    Fail-closed: 404 -> MissingHourError; 429/5xx -> retry with backoff;
    unrecoverable -> OrderbookBBOError. Never writes to disk.
    """
    params = {"file": key}
    if api_key:
        params["api_key"] = api_key
    query = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items())
    url = f"{DOWNLOAD_ENDPOINT}?{query}"
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        if pacing_s > 0 and attempt == 1:
            time.sleep(pacing_s)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sigforge-bbo"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise MissingHourError(f"missing source object: {key}") from exc
            if exc.code in (429, 500, 502, 503, 504):
                last = exc
                time.sleep(base_delay_s * attempt)
                continue
            raise OrderbookBBOError(f"HTTP {exc.code} for {key}") from exc
        except Exception as exc:  # noqa: BLE001 - network, retry
            last = exc
            time.sleep(base_delay_s * attempt)
    raise OrderbookBBOError(f"fetch failed after {retries} retries: {key}: {last}")


def decode_orderbook_bytes(raw: bytes) -> pd.DataFrame:
    """Decode an hourly orderbook object (plain parquet or .parquet.zst)."""
    try:
        df = pd.read_parquet(io.BytesIO(raw))
    except Exception:
        try:
            decompressed = zstd.ZstdDecompressor().decompress(raw)
        except zstd.ZstdError as exc:
            raise OrderbookBBOError("object is neither parquet nor zstd-parquet") from exc
        df = pd.read_parquet(io.BytesIO(decompressed))
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise OrderbookBBOError(f"missing required columns: {sorted(missing)}")
    return df


def _dec(value: object) -> Decimal:
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise OrderbookBBOError(f"invalid decimal value: {value!r}") from exc


def _is_snapshot_row(row: pd.Series) -> bool:
    evt = ""
    if "event_type" in row.index:
        evt = str(row.get("event_type", "")).strip().lower()
    if evt:
        return evt == "snapshot"
    return pd.isna(row.get("first_update_id"))


def replay_to_bbo(
    df: pd.DataFrame,
    symbol: str,
    *,
    hour_start_ms: int | None = None,
    previous_hour_final_update_id: int | None = None,
) -> pd.DataFrame:
    """Deterministic snapshot/update replay -> per-event best bid/ask.

    Returns DataFrame(event_time, best_bid, best_bid_qty, best_ask,
    best_ask_qty) with prices/quantities as canonical decimal strings.
    Raises (fail-closed) on: missing anchor, update-id chain gap
    (grouped current.pu != previous.final u), non-advancing final id,
    duplicate events with differing rows, disorder, delete-of-unknown level,
    negative qty, crossed book.

    Continuity is the official Binance Futures pu chain after event grouping:
    ``current.pu == previous.final_update_id`` and ``current.final_update_id``
    advances. No ``U == pu + 1`` / ``X + 1`` requirement. Snapshot anchoring
    accepts ``pu == snapshot.last_update_id`` or bridging
    ``U <= last_update_id <= f``. ``previous_hour_final_update_id`` anchors a
    no-snapshot hour to the prior hour's final u (hour-boundary coverage);
    without a snapshot and without a prior hour, replay fails closed.
    ``side='noop'`` rows advance the sequence without touching the book;
    exact retry duplicates are skipped, not treated as gaps.
    """
    cols = [
        c
        for c in df.columns
        if c in REQUIRED_COLUMNS or c in ("event_type", "last_update_id")
    ]
    sub = df[cols].copy()
    if sub.empty:
        raise OrderbookBBOError(f"{symbol}: empty hour frame")
    sub["_is_snap"] = sub.apply(_is_snapshot_row, axis=1)
    sub["_sort_ts"] = pd.to_numeric(sub["event_time"], errors="coerce")
    if sub["_sort_ts"].isna().any():
        raise OrderbookBBOError(f"{symbol}: non-numeric event_time")
    sub["_upd_id"] = pd.to_numeric(sub["first_update_id"], errors="coerce")
    if hour_start_ms is not None:
        # Tail events from the previous hour are redundant: the snapshot at
        # hour_start re-anchors the book. Skip them (they belong to the prior
        # hour's canonical buckets).
        sub = sub[sub["_sort_ts"] >= hour_start_ms]
    ts_arr = sub["_sort_ts"].to_numpy()
    if np.any(ts_arr[1:] < ts_arr[:-1]):
        raise OrderbookBBOError(f"{symbol}: event_time disorder in source order")
    sub = sub.sort_values(
        ["_sort_ts", "_is_snap", "_upd_id"],
        ascending=[True, False, True],
        kind="mergesort",
    ).reset_index(drop=True)

    events: list[tuple[str, Any, list[dict[str, Any]]]] = []
    open_key: tuple[str, Any] | None = None
    for _, row in sub.iterrows():
        is_snap = bool(row["_is_snap"])
        if is_snap:
            key: tuple[str, Any] = ("snap", int(row["_sort_ts"]))
        else:
            u = int(row["_upd_id"])
            f = int(row["final_update_id"])
            pu_raw = row["prev_final_update_id"]
            pu = int(pu_raw) if not pd.isna(pu_raw) else None
            key = ("upd", (u, f, pu, int(row["_sort_ts"])))
        side = str(row["side"]).strip()
        if side not in ("bid", "ask", "noop"):
            raise OrderbookBBOError(f"{symbol}: invalid side {side!r}")
        if side == "noop":
            price: Decimal | None = None
            qty: Decimal | None = None
        else:
            price = _dec(row["price"])
            qty = _dec(row["quantity"])
            if qty < 0:
                raise OrderbookBBOError(f"{symbol}: negative quantity")
        cursor: int | None = None
        if "last_update_id" in sub.columns:
            raw_cursor = row.get("last_update_id")
            if raw_cursor is not None and not pd.isna(raw_cursor):
                cursor = int(raw_cursor)
        rec = {
            "ts": int(row["_sort_ts"]),
            "side": side,
            "price": price,
            "qty": qty,
            "u": int(row["_upd_id"]) if not pd.isna(row["_upd_id"]) else None,
            "f": int(row["final_update_id"]) if not pd.isna(row["final_update_id"]) else None,
            "pu": int(row["prev_final_update_id"]) if not pd.isna(row["prev_final_update_id"]) else None,
            "cursor": cursor,
        }
        if open_key == key:
            if not any(
                r["side"] == rec["side"]
                and r["price"] == rec["price"]
                and r["qty"] == rec["qty"]
                for r in events[-1][2]
            ):
                events[-1][2].append(rec)
        else:
            events.append((key[0], key[1], [rec]))
            open_key = key

    # Retry dedup tolerance: an exact duplicate of an already-seen event
    # (same U/f and identical rows) is skipped; reusing U/f with differing
    # rows fails closed (duplicate with different content).
    deduped_events: list[tuple[str, Any, list[dict[str, Any]]]] = []
    seen_event_rows: dict[tuple[int, int], tuple[tuple[str, str, str], ...]] = {}
    for kind, key, rows in events:
        if kind == "upd":
            identity = (int(rows[0]["u"]), int(rows[0]["f"]))
            signature = tuple(
                sorted((r["side"], str(r["price"]), str(r["qty"])) for r in rows)
            )
            previous = seen_event_rows.get(identity)
            if previous is not None:
                if previous == signature:
                    continue
                raise OrderbookBBOError(
                    f"{symbol}: duplicate update event {identity} with differing rows"
                )
            seen_event_rows[identity] = signature
        deduped_events.append((kind, key, rows))
    events = deduped_events

    bid: dict[Decimal, Decimal] = {}
    ask: dict[Decimal, Decimal] = {}
    anchor_id: int | None = None
    anchored = False
    last_f: int | None = None
    out_ts: list[int] = []
    out_bid: list[str] = []
    out_bid_q: list[str] = []
    out_ask: list[str] = []
    out_ask_q: list[str] = []

    for kind, _key, rows in events:
        if kind == "snap":
            bid.clear()
            ask.clear()
            anchor_id = None
            for r in rows:
                target = bid if r["side"] == "bid" else ask
                if r["qty"] > 0:
                    target[r["price"]] = r["qty"]
                else:
                    target.pop(r["price"], None)
                if anchor_id is None and r["cursor"] is not None:
                    anchor_id = r["cursor"]
            anchored = True
            last_f = None
        else:
            u = rows[0]["u"]
            f = rows[0]["f"]
            pu = rows[0]["pu"]
            if any(r["u"] != u or r["f"] != f or r["pu"] != pu for r in rows):
                raise OrderbookBBOError(f"{symbol}: inconsistent event ids within event {u}")
            if not anchored:
                if previous_hour_final_update_id is None:
                    raise OrderbookBBOError(
                        f"{symbol}: update before any anchor (no snapshot and no prior hour)"
                    )
                anchor_id = previous_hour_final_update_id
            if last_f is None:
                # First event after a (re)anchor: pu == X or bridging U <= X <= f.
                if anchor_id is not None and not (
                    pu == anchor_id or (u <= anchor_id <= f)
                ):
                    raise OrderbookBBOError(
                        f"{symbol}: first update not anchored "
                        f"pu={pu} U={u} f={f} X={anchor_id}"
                    )
            else:
                if pu != last_f:
                    raise OrderbookBBOError(
                        f"{symbol}: update-id chain gap pu={pu} != previous final={last_f}"
                    )
                if f <= last_f:
                    raise OrderbookBBOError(
                        f"{symbol}: update final id not advancing f={f} <= previous={last_f}"
                    )
            last_f = f
            anchored = True
            for r in rows:
                if r["side"] == "noop":
                    continue
                target = bid if r["side"] == "bid" else ask
                if r["qty"] > 0:
                    target[r["price"]] = r["qty"]
                else:
                    if r["price"] not in target:
                        raise OrderbookBBOError(
                            f"{symbol}: delete-of-unknown level {r['price']} (gap indicator)"
                        )
                    target.pop(r["price"], None)
        if bid and ask:
            bb = max(bid)
            ba = min(ask)
            if bb >= ba:
                raise OrderbookBBOError(f"{symbol}: crossed book bid={bb} ask={ba}")
            out_ts.append(rows[0]["ts"])
            out_bid.append(str(bb))
            out_bid_q.append(str(bid[bb]))
            out_ask.append(str(ba))
            out_ask_q.append(str(ask[ba]))
    if not anchored:
        raise OrderbookBBOError(f"{symbol}: no snapshot anchor in hour")
    return pd.DataFrame(
        {
            "event_time": out_ts,
            "best_bid": out_bid,
            "best_bid_qty": out_bid_q,
            "best_ask": out_ask,
            "best_ask_qty": out_ask_q,
        }
    )


def aggregate_5s_bbo(
    event_bbo: pd.DataFrame,
    *,
    day_start_ms: int,
    day_end_ms: int,
    bbo_seconds: int = BBO_SECONDS,
) -> pd.DataFrame:
    """Aggregate per-event BBO into 5s canonical rows (as-of, carry-forward).

    One row per 5s bucket in [day_start_ms, day_end_ms). Buckets before the
    first event with no book state raise (no fabrication). Derived columns:
    mid_price, spread_bps, microprice, top-of-book imbalance (float64).
    """
    ms = bbo_seconds * 1000
    if day_end_ms <= day_start_ms or (day_end_ms - day_start_ms) % ms != 0:
        raise OrderbookBBOError("day window must be a whole number of buckets")
    ev = event_bbo.sort_values("event_time").reset_index(drop=True)
    rows: list[dict[str, Any]] = []
    state: dict[str, Any] | None = None
    ei = 0
    n = len(ev)
    for bucket_start in range(day_start_ms, day_end_ms, ms):
        while ei < n and int(ev["event_time"].iloc[ei]) < bucket_start + ms:
            row = ev.iloc[ei]
            state = {
                "bid": _dec(row["best_bid"]),
                "bid_qty": _dec(row["best_bid_qty"]),
                "ask": _dec(row["best_ask"]),
                "ask_qty": _dec(row["best_ask_qty"]),
            }
            ei += 1
        if state is None:
            raise OrderbookBBOError(f"no book state before bucket {bucket_start}")
        bid = state["bid"]
        ask = state["ask"]
        mid = (bid + ask) / 2
        spread_bps = (ask - bid) / bid * 10_000 if bid > 0 else Decimal("0")
        micro = (ask * state["bid_qty"] + bid * state["ask_qty"]) / (
            state["bid_qty"] + state["ask_qty"]
        )
        imb = (state["bid_qty"] - state["ask_qty"]) / (
            state["bid_qty"] + state["ask_qty"]
        )
        rows.append(
            {
                "bucket_start_ms": bucket_start,
                "best_bid": str(bid),
                "best_bid_qty": str(state["bid_qty"]),
                "best_ask": str(ask),
                "best_ask_qty": str(state["ask_qty"]),
                "mid_price": float(mid),
                "spread_bps": float(spread_bps),
                "microprice": float(micro),
                "imbalance": float(imb),
            }
        )
    return pd.DataFrame(rows)


def write_canonical_day(df: pd.DataFrame, path: Path) -> None:
    """Write one symbol-day 5s BBO canonical parquet (decimal-exact prices)."""
    schema = pa.schema(
        [
            ("bucket_start_ms", pa.int64()),
            ("best_bid", DECIMAL_TYPE),
            ("best_bid_qty", DECIMAL_TYPE),
            ("best_ask", DECIMAL_TYPE),
            ("best_ask_qty", DECIMAL_TYPE),
            ("mid_price", pa.float64()),
            ("spread_bps", pa.float64()),
            ("microprice", pa.float64()),
            ("imbalance", pa.float64()),
        ]
    )
    arrays = [
        pa.array(df["bucket_start_ms"].astype("int64").tolist(), type=pa.int64()),
        pa.array([_dec(v) for v in df["best_bid"]], type=DECIMAL_TYPE),
        pa.array([_dec(v) for v in df["best_bid_qty"]], type=DECIMAL_TYPE),
        pa.array([_dec(v) for v in df["best_ask"]], type=DECIMAL_TYPE),
        pa.array([_dec(v) for v in df["best_ask_qty"]], type=DECIMAL_TYPE),
        pa.array(df["mid_price"].astype("float64").tolist(), type=pa.float64()),
        pa.array(df["spread_bps"].astype("float64").tolist(), type=pa.float64()),
        pa.array(df["microprice"].astype("float64").tolist(), type=pa.float64()),
        pa.array(df["imbalance"].astype("float64").tolist(), type=pa.float64()),
    ]
    table = pa.Table.from_arrays(arrays, schema=schema)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path, compression="zstd")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint_of(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
