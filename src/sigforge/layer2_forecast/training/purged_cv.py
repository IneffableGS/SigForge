from __future__ import annotations


def purged_train_end(
    test_index: int,
    *,
    purge_gap: int = 0,
    embargo_pct: float = 0.0,
    total_rows: int,
) -> int:
    """End index (exclusive) for training rows before an OOS point at test_index."""
    end = test_index - max(0, purge_gap)
    if embargo_pct > 0:
        embargo = int(total_rows * embargo_pct)
        end = min(end, max(0, test_index - embargo))
    return end


def walkforward_oos_indices(
    n_rows: int,
    *,
    min_train_samples: int,
    step: int,
    purge_gap: int = 0,
    embargo_pct: float = 0.0,
) -> list[tuple[int, int]]:
    """Return (train_end, test_index) pairs for purged walk-forward."""
    pairs: list[tuple[int, int]] = []
    start = min_train_samples
    for test_i in range(start, n_rows, step):
        train_end = purged_train_end(
            test_i,
            purge_gap=purge_gap,
            embargo_pct=embargo_pct,
            total_rows=n_rows,
        )
        if train_end < min_train_samples:
            continue
        pairs.append((train_end, test_i))
    return pairs
