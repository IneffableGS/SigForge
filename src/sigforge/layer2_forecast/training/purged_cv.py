from __future__ import annotations

import itertools
import math
from dataclasses import dataclass


def effective_purge_gap(
    purge_gap: int = 0,
    label_horizon: int | None = None,
) -> int:
    """Return effective purge gap, ensuring at least ``label_horizon`` when declared."""
    gap = int(purge_gap)
    if gap < 0:
        raise ValueError("PURGE_GAP_NEGATIVE")
    if label_horizon is not None:
        horizon = int(label_horizon)
        if horizon < 0:
            raise ValueError("LABEL_HORIZON_NEGATIVE")
        return max(gap, horizon)
    return gap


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
    label_horizon: int | None = None,
) -> list[tuple[int, int]]:
    """Return (train_end, test_index) pairs for purged walk-forward."""
    if label_horizon is not None and int(purge_gap) < int(label_horizon):
        raise ValueError(
            f"PURGE_GAP_BELOW_LABEL_HORIZON: purge_gap={purge_gap} < label_horizon={label_horizon}"
        )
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


@dataclass(frozen=True)
class PurgedKFoldSplit:
    """One contiguous K-fold split with pre-test purge and post-test embargo."""

    fold: int
    test_start: int
    test_end: int
    train_before_indices: tuple[int, ...]
    train_after_indices: tuple[int, ...]
    train_indices: tuple[int, ...]
    test_indices: tuple[int, ...]
    purged_indices: tuple[int, ...]
    embargoed_indices: tuple[int, ...]
    purge_gap: int
    embargo_bars: int
    label_horizon: int


def purged_kfold_splits(
    n_rows: int,
    *,
    n_splits: int = 5,
    label_horizon: int = 0,
    purge_gap: int = 0,
    embargo_bars: int = 0,
    embargo_pct: float = 0.0,
) -> list[PurgedKFoldSplit]:
    """Generate K-fold splits with pre-test label purge and post-test embargo.

    - Purge removes ``max(purge_gap, label_horizon)`` training samples immediately
      BEFORE ``test_start`` so training labels overlapping the test block do not leak.
    - Embargo removes ``max(embargo_bars, ceil(n_rows * embargo_pct))`` training
      samples immediately AFTER ``test_end`` so serial correlation after the test
      block does not leak into post-test training folds.
    """
    if n_splits < 2:
        raise ValueError("N_SPLITS_LT_2")
    if n_rows < n_splits:
        raise ValueError("FEWER_ROWS_THAN_SPLITS")
    if label_horizon < 0 or purge_gap < 0 or embargo_bars < 0:
        raise ValueError("NEGATIVE_PURGE_OR_EMBARGO")
    if not (0.0 <= float(embargo_pct) < 1.0):
        raise ValueError("EMBARGO_PCT_OUT_OF_RANGE")

    eff_purge = effective_purge_gap(purge_gap, label_horizon)
    eff_embargo = max(
        int(embargo_bars),
        int(math.ceil(n_rows * float(embargo_pct))) if float(embargo_pct) > 0.0 else 0,
    )

    base, rem = divmod(n_rows, n_splits)
    splits: list[PurgedKFoldSplit] = []
    cursor = 0
    for fold in range(n_splits):
        size = base + (1 if fold < rem else 0)
        test_start = cursor
        test_end = cursor + size
        cursor = test_end

        purge_start = max(0, test_start - eff_purge)
        embargo_end = min(n_rows, test_end + eff_embargo)

        train_before = tuple(range(0, purge_start))
        purged = tuple(range(purge_start, test_start))
        test = tuple(range(test_start, test_end))
        embargoed = tuple(range(test_end, embargo_end))
        train_after = tuple(range(embargo_end, n_rows))
        splits.append(
            PurgedKFoldSplit(
                fold=fold,
                test_start=test_start,
                test_end=test_end,
                train_before_indices=train_before,
                train_after_indices=train_after,
                train_indices=train_before + train_after,
                test_indices=test,
                purged_indices=purged,
                embargoed_indices=embargoed,
                purge_gap=eff_purge,
                embargo_bars=eff_embargo,
                label_horizon=int(label_horizon),
            )
        )
    return splits


@dataclass(frozen=True)
class CPCVSplit:
    """One Combinatorial Purged Cross-Validation (CPCV) split across K test groups."""

    split_id: int
    test_groups: tuple[int, ...]
    train_indices: tuple[int, ...]
    test_indices: tuple[int, ...]
    purged_indices: tuple[int, ...]
    embargoed_indices: tuple[int, ...]
    purge_gap: int
    embargo_bars: int
    label_horizon: int
    n_groups: int
    k_test_groups: int


def cpcv_path_count(n_groups: int, k_test_groups: int) -> int:
    """Number of complete combinatorial backtest paths phi(N, k) = C(N - 1, k - 1)."""
    if n_groups < 2 or not (1 <= k_test_groups < n_groups):
        raise ValueError("INVALID_CPCV_GROUP_COUNTS")
    return math.comb(n_groups - 1, k_test_groups - 1)


def combinatorial_purged_cv_splits(
    n_rows: int,
    *,
    n_groups: int = 6,
    k_test_groups: int = 2,
    label_horizon: int = 0,
    purge_gap: int = 0,
    embargo_bars: int = 0,
    embargo_pct: float = 0.0,
) -> list[CPCVSplit]:
    """Generate all C(N, k) CPCV splits with per-boundary pre-test purge & post-test embargo."""
    if n_groups < 2 or not (1 <= k_test_groups < n_groups):
        raise ValueError("INVALID_CPCV_GROUP_COUNTS")
    if n_rows < n_groups:
        raise ValueError("FEWER_ROWS_THAN_GROUPS")
    if label_horizon < 0 or purge_gap < 0 or embargo_bars < 0:
        raise ValueError("NEGATIVE_PURGE_OR_EMBARGO")
    if not (0.0 <= float(embargo_pct) < 1.0):
        raise ValueError("EMBARGO_PCT_OUT_OF_RANGE")

    eff_purge = effective_purge_gap(purge_gap, label_horizon)
    eff_embargo = max(
        int(embargo_bars),
        int(math.ceil(n_rows * float(embargo_pct))) if float(embargo_pct) > 0.0 else 0,
    )

    base, rem = divmod(n_rows, n_groups)
    bounds: list[tuple[int, int]] = []
    cursor = 0
    for g in range(n_groups):
        size = base + (1 if g < rem else 0)
        bounds.append((cursor, cursor + size))
        cursor += size

    splits: list[CPCVSplit] = []
    for split_id, test_group_ids in enumerate(itertools.combinations(range(n_groups), k_test_groups)):
        test_set: set[int] = set()
        for g in test_group_ids:
            g_start, g_end = bounds[g]
            test_set.update(range(g_start, g_end))

        purged_set: set[int] = set()
        embargo_set: set[int] = set()
        for g in test_group_ids:
            g_start, g_end = bounds[g]
            for idx in range(max(0, g_start - eff_purge), g_start):
                if idx not in test_set:
                    purged_set.add(idx)
            for idx in range(g_end, min(n_rows, g_end + eff_embargo)):
                if idx not in test_set:
                    embargo_set.add(idx)

        excluded = test_set | purged_set | embargo_set
        train_indices = tuple(i for i in range(n_rows) if i not in excluded)
        splits.append(
            CPCVSplit(
                split_id=split_id,
                test_groups=tuple(test_group_ids),
                train_indices=train_indices,
                test_indices=tuple(sorted(test_set)),
                purged_indices=tuple(sorted(purged_set)),
                embargoed_indices=tuple(sorted(embargo_set)),
                purge_gap=eff_purge,
                embargo_bars=eff_embargo,
                label_horizon=int(label_horizon),
                n_groups=int(n_groups),
                k_test_groups=int(k_test_groups),
            )
        )
    return splits
