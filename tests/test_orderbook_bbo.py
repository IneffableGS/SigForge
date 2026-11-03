"""Offline TDD tests for the CryptoHFTData orderbook -> 5s BBO canonical pipeline."""

from __future__ import annotations

import io

import pandas as pd
import pytest

pa = pytest.importorskip("pyarrow", reason="pyarrow has no Windows ARM64 wheels; runs in the x64 .venv and in CI")
pq = pytest.importorskip("pyarrow.parquet")
import zstandard as zstd

from sigforge.research_data.orderbook_bbo import (
    CRYPTOHFTDATA_ADAPTER_CONTRACT,
    OrderbookBBOError,
    aggregate_5s_bbo,
    canonical_bbo_validation,
    decode_orderbook_bytes,
    fingerprint_of,
    object_key,
    replay_to_bbo,
    source_native_validation,
)


def _update_df(rows: list[tuple]) -> pd.DataFrame:
    """Build an update-stream DataFrame from tuples:
    (event_time, first_update_id, final_update_id, prev_final_update_id, side, price, qty)"""
    return pd.DataFrame(
        rows,
        columns=[
            "event_time", "first_update_id", "final_update_id",
            "prev_final_update_id", "side", "price", "quantity",
        ],
    )


def _snapshot_df(
    sides_px_qty: list[tuple[str, str, str]],
    event_time: int = 1000,
    last_update_id: int | None = None,
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "event_time": event_time,
                "first_update_id": None,
                "final_update_id": None,
                "prev_final_update_id": None,
                "last_update_id": last_update_id,
                "side": s,
                "price": p,
                "quantity": q,
            }
            for s, p, q in sides_px_qty
        ]
    )


def test_object_key():
    assert object_key("AVAXUSDT", "2026-08-28", 11) == (
        "binance_futures/2026-08-28/11/AVAXUSDT_orderbook.parquet"
    )


def test_decode_plain_and_zstd():
    df = _snapshot_df([("bid", "10.0", "1.0"), ("ask", "10.5", "2.0")])
    table = pa.Table.from_pandas(df)
    buf = io.BytesIO()
    pq.write_table(table, buf)
    plain = buf.getvalue()
    z = zstd.ZstdCompressor().compress(plain)
    out_plain = decode_orderbook_bytes(plain)
    out_z = decode_orderbook_bytes(z)
    assert len(out_plain) == 2
    assert len(out_z) == 2


def test_replay_snapshot_anchor_and_update():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"][0] == "100.0"
    assert bbo["best_ask"][0] == "101.0"
    # after update: best bid moved to 100.5
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_deletion_moves_best():
    df = pd.concat(
        [
            _snapshot_df(
                [("bid", "100.0", "5"), ("bid", "99.0", "2"), ("ask", "101.0", "5")],
                event_time=0,
            ),
            _update_df([(1, 201, 201, 200, "bid", "100.0", "0")]),  # remove best bid
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "99.0"


def test_replay_update_id_gap_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 500, 500, 499, "ask", "100.8", "4")]),  # gap: pu=499 != 101
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_duplicate_update_id_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 101, 101, 100, "ask", "100.8", "4")]),  # duplicate u=101
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_crossed_book_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "101.0", "5"), ("ask", "100.0", "5")], event_time=0),
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_requires_snapshot_anchor():
    df = _update_df([(1, 101, 101, 100, "bid", "100.5", "3")])
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_skips_prior_hour_tail():
    # Snapshot at hour_start re-anchors; tail events before hour_start are skipped.
    df = pd.concat(
        [
            _update_df([(-100, 1, 1, 0, "bid", "99.0", "3")]),  # prior-hour tail
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT", hour_start_ms=0)
    assert len(bbo) == 2
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_invalid_quantity_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "-3")]),
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_invalid_price_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(1, 101, 101, 100, "bid", "not-a-price", "3")]),
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_timestamp_disorder_fails():
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0),
            _update_df([(2, 102, 102, 101, "bid", "100.4", "3")]),
            _update_df([(1, 101, 101, 100, "ask", "100.8", "4")]),  # event_time goes back
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError):
        replay_to_bbo(df, symbol="T/USDT")


def test_decode_partial_object_fails():
    with pytest.raises(OrderbookBBOError):
        decode_orderbook_bytes(b"not-a-parquet-and-not-zstd")


def test_aggregate_5s_asof():
    bbo = pd.DataFrame(
        {
            "event_time": [0, 1000, 4999, 5000, 9999],
            "best_bid": ["10.0", "10.1", "10.1", "10.2", "10.3"],
            "best_bid_qty": ["1", "2", "2", "3", "4"],
            "best_ask": ["10.5", "10.5", "10.5", "10.4", "10.4"],
            "best_ask_qty": ["5", "5", "5", "6", "6"],
        }
    )
    out = aggregate_5s_bbo(bbo, day_start_ms=0, day_end_ms=10_000, bbo_seconds=5)
    assert len(out) == 2  # two 5s buckets
    assert out["bucket_start_ms"].tolist() == [0, 5000]
    assert out["best_bid"][0] == "10.1"  # as-of last event in [0,5000)
    assert out["best_bid"][1] == "10.3"


def test_aggregate_carry_forward():
    bbo = pd.DataFrame(
        {
            "event_time": [0],
            "best_bid": ["10.0"],
            "best_bid_qty": ["1"],
            "best_ask": ["10.5"],
            "best_ask_qty": ["5"],
        }
    )
    out = aggregate_5s_bbo(bbo, day_start_ms=0, day_end_ms=10_000, bbo_seconds=5)
    assert len(out) == 2
    assert out["best_bid"][1] == "10.0"  # carried forward


def test_fingerprint_deterministic():
    m = {"a": {"x": [1, 2]}, "b": "z"}
    assert fingerprint_of(m) == fingerprint_of(dict(m))
    assert len(fingerprint_of(m)) == 64


def test_adapter_contract_update_id_semantics_resolved():
    c = CRYPTOHFTDATA_ADAPTER_CONTRACT
    assert c.source_id == "cryptohftdata"
    assert c.source_version == "0.7.0"
    assert c.update_id_semantics.startswith("binance-native pu-chain")
    assert "UNRESOLVED" not in c.update_id_semantics
    assert c.completeness_claimed is False
    assert "first_update_id" in c.source_sequence_fields
    assert "final_update_id" in c.source_sequence_fields
    assert "prev_final_update_id" in c.source_sequence_fields
    assert "last_update_id" in c.source_sequence_fields


def test_source_native_validation_marks_levels():
    result = source_native_validation({})
    assert result["L0_metadata_existence"] is True
    assert result["L1_schema_parse_valid"] is True
    assert result["L2_book_state_invariants"] is True
    assert result["L3_event_completeness"] is False
    assert result["L4_source_completeness"] is False


# ---------------------------------------------------------------------------
# M2-C contract-change semantics (official reply 2026-08-30):
# grouped-event pu chain, snapshot anchoring, no X+1 / U==pu+1 rule.
# ---------------------------------------------------------------------------


def test_replay_avax_official_anchor_pu_equals_x() -> None:
    """Official Q5 AVAX numbers: U > X with pu == X must anchor and pass."""
    x = 11412769769975
    u = 11412769774325
    f = 11412769774742
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=x),
            _update_df([(1, u, f, x, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="AVAXUSDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_near_official_anchor_pu_equals_x() -> None:
    """Official Q5 NEAR numbers: pu == X anchors even when U > X."""
    x = 11412769770869
    u = 11412769777543
    f = 11412769777624
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=x),
            _update_df([(1, u, f, x, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="NEARUSDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_first_update_u_gt_x_with_pu_anchor_passes() -> None:
    """Explicit: U > X is NOT a failure when pu == X (no X+1 rule)."""
    x = 500
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=x),
            _update_df([(1, 5000, 5100, x, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_snapshot_anchor_bridging_range_accepted() -> None:
    """Bridging anchor U <= X <= f is valid even when pu != X."""
    x = 500
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=x),
            _update_df([(1, 400, 600, 999, "bid", "100.5", "3")]),  # pu != X, U<=X<=f
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_anchor_rejects_unrelated_first_update() -> None:
    """First update that neither bridges nor has pu == X fails closed."""
    x = 500
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=x),
            _update_df([(1, 700, 800, 999, "bid", "100.5", "3")]),
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError, match="not anchored"):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_no_pu_plus_one_requirement() -> None:
    """U == pu + 1 is NOT the continuity rule; pu == previous.f is."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 5000, 5100, 101, "ask", "100.8", "4")]),  # U/f jump, pu chain holds
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_covered_stale_skip_not_misjudged_as_gap() -> None:
    """Provider may skip covered/stale events: U/f jumps with pu chain are OK."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 999999, 1000001, 101, "bid", "100.7", "2")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.7"


def test_replay_pu_mismatch_fails() -> None:
    """A mismatch between current pu and previous final u is the stream gap."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 200, 200, 499, "ask", "100.8", "4")]),  # pu=499 != previous f=101
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError, match="chain gap"):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_non_advancing_final_id_fails() -> None:
    """current.u must advance beyond the previous accepted final ID."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 102, 101, 101, "ask", "100.8", "4")]),  # f=101 not > 101
        ],
        ignore_index=True,
    )
    with pytest.raises(OrderbookBBOError, match="not advancing"):
        replay_to_bbo(df, symbol="T/USDT")


def test_replay_noop_preserves_sequence() -> None:
    """A synthetic side=noop row advances the sequence without touching the book."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 102, 102, 101, "noop", None, None)]),
            _update_df([(3, 103, 103, 102, "bid", "100.7", "2")]),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.7"


def test_replay_retry_exact_duplicate_event_tolerated() -> None:
    """Exact duplicate of an already-processed event (retry) is skipped, not a gap."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df([(1, 101, 101, 100, "bid", "100.5", "3")]),
            _update_df([(2, 102, 102, 101, "ask", "100.8", "4")]),
            _update_df([(3, 101, 101, 100, "bid", "100.5", "3")]),  # retried event 1
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_event_internal_row_dedup_tolerated() -> None:
    """Exact duplicate rows inside one event are applied once (retry dedup)."""
    df = pd.concat(
        [
            _snapshot_df([("bid", "100.0", "5"), ("ask", "101.0", "5")], event_time=0, last_update_id=100),
            _update_df(
                [
                    (1, 101, 101, 100, "bid", "100.5", "3"),
                    (1, 101, 101, 100, "bid", "100.5", "3"),
                    (1, 101, 101, 100, "ask", "100.8", "4"),
                ]
            ),
        ],
        ignore_index=True,
    )
    bbo = replay_to_bbo(df, symbol="T/USDT")
    assert bbo["best_bid"].iloc[-1] == "100.5"
    assert bbo["best_ask"].iloc[-1] == "100.8"


def test_replay_hour_boundary_chain() -> None:
    """h12 without a snapshot anchors on the h11 final u via pu == previous."""
    df = _update_df(
        [
            (1, 5000, 5100, 100, "bid", "100.5", "3"),
            (1, 5000, 5100, 100, "ask", "100.8", "4"),
        ]
    )
    bbo = replay_to_bbo(df, symbol="T/USDT", previous_hour_final_update_id=100)
    assert bbo["best_bid"].iloc[-1] == "100.5"


def test_replay_hour_boundary_pu_mismatch_fails() -> None:
    """Cross-hour chain must hold: first h12 pu must equal h11 final u."""
    df = _update_df(
        [
            (1, 5000, 5100, 999, "bid", "100.5", "3"),
            (1, 5000, 5100, 999, "ask", "100.8", "4"),
        ]
    )
    with pytest.raises(OrderbookBBOError, match="not anchored"):
        replay_to_bbo(df, symbol="T/USDT", previous_hour_final_update_id=100)


def test_replay_no_anchor_without_prior_hour_fails() -> None:
    """UNI/ADA/LINK-style hour with no snapshot and no prior hour fails closed."""
    df = _update_df(
        [
            (1, 5000, 5100, 100, "bid", "100.5", "3"),
            (1, 5000, 5100, 100, "ask", "100.8", "4"),
        ]
    )
    with pytest.raises(OrderbookBBOError, match="no snapshot and no prior hour"):
        replay_to_bbo(df, symbol="UNIUSDT")


def test_canonical_bbo_validation_ok():
    df = pd.DataFrame(
        {
            "bucket_start_ms": [0, 5000],
            "best_bid": ["10.0", "10.1"],
            "best_bid_qty": ["1", "2"],
            "best_ask": ["10.5", "10.4"],
            "best_ask_qty": ["5", "6"],
            "mid_price": [10.25, 10.25],
            "spread_bps": [500.0, 300.0],
            "microprice": [10.25, 10.25],
            "imbalance": [0.0, 0.0],
        }
    )
    assert canonical_bbo_validation(df) == []


def test_canonical_bbo_validation_fails_crossed_and_disorder():
    df = pd.DataFrame(
        {
            "bucket_start_ms": [0, 5000, 10000],
            "best_bid": ["10.0", "11.0", "10.1"],
            "best_bid_qty": ["1", "1", "2"],
            "best_ask": ["10.5", "10.4", "10.4"],
            "best_ask_qty": ["5", "5", "6"],
            "mid_price": [10.25, 10.25, 10.25],
            "spread_bps": [500.0, 300.0, 300.0],
            "microprice": [10.25, 10.25, 10.25],
            "imbalance": [0.0, 0.0, 0.0],
        }
    )
    problems = canonical_bbo_validation(df)
    assert any("crossed" in p for p in problems)
