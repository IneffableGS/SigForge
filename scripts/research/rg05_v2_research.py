"""RG-05 v2 Research Execution - 18-cell Sequential Direction grid.

Human Authorization: DEC-RESEARCH-ALPHA-2026-09-17
Preregistration: docs/research/rg-05/preregistration_v2.json
Fingerprint: 81f0f9dda88235582e7a47732d0c224721fa5e65cef566258e08945f5e05704c

This script executes the FULL preregistered 18-cell grid, in the frozen order
(threshold 3 cells first, threshold 5 cells second), with no early stopping, no
parameter choice and no post-hoc expansion. It is a research-only script: it
never imports the production runtime and never touches the execution spine.

Preconditions verified before any cell is evaluated (fail closed):

* preregistration v2 fingerprint recomputed from the canonical ``cells`` payload
* LOCK identity / fingerprint binding
* dataset presence, grid integrity, no missing bars, funding coverage

Evaluation contract (frozen, inherited - not redefined here):

* cost             : 14 bps round-trip + realized funding
* OOS window       : 2026-01-01T00:00:00Z -> data_end
* sampling         : non-overlap (every H-th bar)
* CI               : mean +/- 1.96 x SE (normal approximation)
* qualification    : ci_low_bps >= 22.0 AND n >= 50 AND net > 0
* multiplicity     : Holm step-down, unit-wise, alpha = 0.05, 18 cells = 1 family

Funding semantics (declared cost contract; no new assumption is introduced):

* realized funding settled at the funding timestamps strictly inside the
  holding window (entry bar close, exit bar close] - the alignment used by
  ``scripts/research/experiment1b_multisymbol.py``
* long pays a positive funding rate, short receives it (sign flip), consistent
  with ``application.canonical_cost.funding_cost_bps``
* the funding rate used for an alignment bar is the rate settled at the funding
  timestamp; the signal never reads a funding rate that had not settled yet
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RG05 = ROOT / "docs" / "research" / "rg-05"
PREREG_PATH = RG05 / "preregistration_v2.json"
LOCK_PATH = RG05 / "research_unit_lock.json"
OUT = ROOT / "data" / "rg05_v2_research"

GATE_ID = "DEC-RESEARCH-ALPHA-2026-09-17"
EXPECTED_FINGERPRINT = (
    "81f0f9dda88235582e7a47732d0c224721fa5e65cef566258e08945f5e05704c"
)
COST_RT = 0.0014  # 14 bps round-trip, frozen by the evaluation contract
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")
CI_Z = 1.96

DATA_FILES = {
    "SOL": ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv",
    "BTC": ROOT / "data/experiment1b_research/raw/BTCUSDT-1h.csv",
    "ETH": ROOT / "data/experiment1b_research/raw/ETHUSDT-1h.csv",
}
FUNDING_FILES = {
    "SOL": ROOT / "data/production_alpha/sol_usdt/raw/funding.csv",
    "BTC": ROOT / "data/experiment1b_research/raw/BTCUSDT-funding.csv",
    "ETH": ROOT / "data/experiment1b_research/raw/ETHUSDT-funding.csv",
}
ASSET_ORDER = ("SOL", "BTC", "ETH")


def canonical(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def epoch_ms(ts: pd.Timestamp) -> int:
    """Epoch milliseconds, robust to the pandas datetime64 resolution in use."""
    return int(ts.value) // 1_000_000


def load_bars(asset: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_FILES[asset])
    df["timestamp_utc"] = pd.to_datetime(
        df["timestamp_utc"], format="ISO8601", utc=True
    )
    df = (
        df.sort_values("timestamp_utc")
        .drop_duplicates("timestamp_utc")
        .set_index("timestamp_utc")
    )
    for col in ("close", "high", "low", "volume"):
        df[col] = df[col].astype(float)
    return df


def load_funding(asset: str) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(FUNDING_FILES[asset])
    df = df.sort_values("funding_time_ms").drop_duplicates("funding_time_ms")
    return (
        df["funding_time_ms"].to_numpy(dtype=np.int64),
        df["funding_rate"].to_numpy(dtype=float),
    )


def run_lengths(close: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Consecutive same-direction bar counts under the Human zero-return decision.

    direction[t] = +1 if return[t] > 0, -1 if return[t] < 0, 0 if return[t] == 0.
    A zero return BREAKS BOTH RUNS (never skipped, never carried forward).
    Only closed bars up to and including t are read: no look-ahead.
    """
    ret = close.pct_change().to_numpy()
    direction = np.sign(np.nan_to_num(ret, nan=0.0))
    n = len(close)
    run_up = np.zeros(n, dtype=np.int64)
    run_down = np.zeros(n, dtype=np.int64)
    up = down = 0
    for i in range(n):
        d = direction[i]
        if d > 0:
            up += 1
            down = 0
        elif d < 0:
            down += 1
            up = 0
        else:
            up = 0
            down = 0
        run_up[i] = up
        run_down[i] = down
    return run_up, run_down


def funding_sum_ms(
    times_ms: np.ndarray, rates: np.ndarray, start_ms: int, end_ms: int
) -> float:
    """Sum of funding rates settled strictly inside (start_ms, end_ms]."""
    mask = (times_ms > start_ms) & (times_ms <= end_ms)
    if not mask.any():
        return 0.0
    return float(rates[mask].sum())


def evaluate_cell(
    *,
    bars: pd.DataFrame,
    funding_times_ms: np.ndarray,
    funding_rates: np.ndarray,
    position: np.ndarray,
    horizon: int,
    with_funding: bool,
) -> dict:
    """Evaluate one preregistered cell on the frozen OOS window.

    Sampling is identical to the established RG-05 lineage implementation:
    OOS bars, drop the tail without a complete forward label, then take every
    H-th observation. Flat bars are non-trades and are not counted.
    """
    close = bars["close"].to_numpy(dtype=float)
    # Binance bar close := open_time + 1 hour (the nominal interval end used by
    # the established funding alignment; Binance stamps closeTime - 1 ms).
    bar_open_ms = np.array(
        [epoch_ms(ts) for ts in bars.index], dtype=np.int64
    )
    bar_close_ms = bar_open_ms + 3_600_000

    fwd = np.full(len(close), np.nan)
    fwd[:-horizon] = close[horizon:] / close[:-horizon] - 1.0

    # Non-overlap sampling: every H-th bar of the OOS window (equivalent to the
    # established "drop incomplete label tail, then take every H-th row" order,
    # and explicitly excluding the final incomplete holding window so no partial
    # funding window can enter a cell).
    oos_first = int(np.argmax(bars.index >= OOS_START))
    oos_last = len(close) - horizon - 1
    if oos_last < oos_first:
        idx = np.array([], dtype=np.int64)
    else:
        idx = np.arange(oos_first, oos_last + 1, horizon, dtype=np.int64)
    pos = position[idx]
    active = pos != 0
    idx = idx[active]
    pos = pos[active]
    gross = pos * fwd[idx]

    funding = np.zeros(len(idx), dtype=float)
    if with_funding:
        for j, i in enumerate(idx):
            funding[j] = funding_sum_ms(
                funding_times_ms,
                funding_rates,
                bar_close_ms[i],
                bar_close_ms[i + horizon],
            )
    net = gross - COST_RT - funding * pos

    n = int(len(net))
    if n < 2:
        return {
            "n": n,
            "gross_bps": None,
            "cost_bps": None,
            "funding_bps": None,
            "net_bps": None,
            "ci_low_bps": None,
            "ci_high_bps": None,
            "std_bps": None,
        }
    mean = float(net.mean())
    std = float(net.std(ddof=1))
    se = std / math.sqrt(n) if std > 0 else 0.0
    return {
        "n": n,
        "gross_bps": round(float(gross.mean()) * 1e4, 4),
        "cost_bps": round(COST_RT * 1e4, 4),
        "funding_bps": round(float((funding * pos).mean()) * 1e4, 4),
        "net_bps": round(mean * 1e4, 4),
        "ci_low_bps": round((mean - CI_Z * se) * 1e4, 4),
        "ci_high_bps": round((mean + CI_Z * se) * 1e4, 4),
        "std_bps": round(std * 1e4, 4),
    }


def main() -> int:
    print("RG-05 v2 Research Execution - 18-cell Sequential Direction grid")

    # -- preconditions ------------------------------------------------------
    artifact = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    cells_declared = artifact["cells"]
    fingerprint = sha256_hex(canonical(cells_declared))
    if fingerprint != EXPECTED_FINGERPRINT:
        print(f"BLOCKED: preregistration fingerprint mismatch: {fingerprint}")
        return 2
    if artifact["status"] != "FROZEN" or artifact["version"] != "rg05-prereg-v2":
        print("BLOCKED: preregistration identity/status mismatch")
        return 2

    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    if lock.get("preregistration_fingerprint") != fingerprint:
        print("BLOCKED: LOCK is not bound to the preregistration fingerprint")
        return 2
    lock_expected = sha256_hex(
        canonical({k: v for k, v in lock.items() if k != "lock_sha256"})
    )
    if lock_expected != lock.get("lock_sha256"):
        print("BLOCKED: LOCK self-fingerprint does not verify")
        return 2
    print(f"  preregistration fingerprint : {fingerprint}")
    print(f"  LOCK identity_sha256        : {lock['identity_sha256']}")
    print(f"  LOCK lock_sha256            : {lock['lock_sha256']}")
    print(f"  OOS start                   : {OOS_START}")
    print(f"  cost contract               : 14 bps RT + realized funding")

    # -- dataset audit ------------------------------------------------------
    bars = {a: load_bars(a) for a in ASSET_ORDER}
    funding = {a: load_funding(a) for a in ASSET_ORDER}
    dataset_audit: dict[str, dict] = {}
    for asset in ASSET_ORDER:
        df = bars[asset]
        times_ms, rates = funding[asset]
        gaps = df.index.to_series().diff().dropna()
        last_bar_close_ms = epoch_ms(df.index[-1]) + 3_600_000
        last_funding_ms = int(times_ms.max())
        post_funding_hours = (last_bar_close_ms - last_funding_ms) / 3_600_000
        audit = {
            "rows": int(len(df)),
            "first_bar_utc": df.index.min().isoformat(),
            "last_bar_utc": df.index.max().isoformat(),
            "missing_bars_vs_hourly_grid": int(
                (
                    (df.index.max() - df.index.min()).total_seconds() / 3600
                    + 1
                )
                - len(df)
            ),
            "max_gap_hours": float(gaps.max().total_seconds() / 3600),
            "duplicate_timestamps": int(df.index.duplicated().sum()),
            "nan_close": int(df["close"].isna().sum()),
            "non_positive_close": int((df["close"] <= 0).sum()),
            "zero_return_bars": int((df["close"].pct_change() == 0).sum()),
            "funding_rows": int(len(times_ms)),
            "funding_nan_rates": int(np.isnan(rates).sum()),
            "funding_first_utc": pd.Timestamp(
                int(times_ms.min()), unit="ms", tz="UTC"
            ).isoformat(),
            "funding_last_utc": pd.Timestamp(
                int(times_ms.max()), unit="ms", tz="UTC"
            ).isoformat(),
            "post_funding_hours": round(post_funding_hours, 6),
            "funding_coverage_ok": bool(
                times_ms.min() <= epoch_ms(df.index[0]) and post_funding_hours <= 8.0
            ),
        }
        dataset_audit[asset] = audit
        if (
            audit["missing_bars_vs_hourly_grid"] != 0
            or audit["duplicate_timestamps"] != 0
            or audit["nan_close"] != 0
            or audit["non_positive_close"] != 0
            or not audit["funding_coverage_ok"]
        ):
            print(f"BLOCKED: dataset audit failed for {asset}: {audit}")
            return 2
        print(
            f"  dataset {asset}: rows={audit['rows']} "
            f"missing=0 dups=0 zero_return_bars={audit['zero_return_bars']} "
            f"funding_rows={audit['funding_rows']}"
        )

    # -- pre-declared grid (enumeration happens before any result exists) ----
    grid = []
    for cell in cells_declared:
        grid.append(
            {
                "cell_id": cell["cell_id"],
                "family": cell["family"],
                "construction": cell["construction"],
                "sequential_threshold": cell["sequential_threshold"],
                "asset": cell["asset"],
                "label_horizon_hours": cell["label_horizon_hours"],
            }
        )
    if len(grid) != 18 or len({c["cell_id"] for c in grid}) != 18:
        print("BLOCKED: declared grid is not the exact 18-cell grid")
        return 2

    run = {
        a: run_lengths(bars[a]["close"]) for a in ASSET_ORDER
    }
    for asset in ASSET_ORDER:
        up, down = run[asset]
        print(
            f"  run_lengths {asset}: up>=3 {int((up >= 3).sum())} "
            f"down>=3 {int((down >= 3).sum())} "
            f"up>=5 {int((up >= 5).sum())} down>=5 {int((down >= 5).sum())}"
        )

    # -- execute the complete grid ------------------------------------------
    results = []
    for cell in grid:
        asset = cell["asset"]
        threshold = cell["sequential_threshold"]
        horizon = cell["label_horizon_hours"]
        up, down = run[asset]
        position = np.where(
            up >= threshold, 1, np.where(down >= threshold, -1, 0)
        ).astype(float)
        funded = evaluate_cell(
            bars=bars[asset],
            funding_times_ms=funding[asset][0],
            funding_rates=funding[asset][1],
            position=position,
            horizon=horizon,
            with_funding=True,
        )
        unfunded = evaluate_cell(
            bars=bars[asset],
            funding_times_ms=funding[asset][0],
            funding_rates=funding[asset][1],
            position=position,
            horizon=horizon,
            with_funding=False,
        )
        results.append(
            {
                **cell,
                **funded,
                "n_14bps_only": unfunded["n"],
                "net_14bps_only_bps": unfunded["net_bps"],
                "ci_low_14bps_only_bps": unfunded["ci_low_bps"],
                "ci_high_14bps_only_bps": unfunded["ci_high_bps"],
            }
        )
        print(
            f"  {cell['cell_id']}: {asset} N={threshold} H={horizon} "
            f"n={funded['n']} net={funded['net_bps']} "
            f"ci_low={funded['ci_low_bps']} ci_high={funded['ci_high_bps']}"
        )
    if len(results) != 18:
        print(f"BLOCKED: executed {len(results)} cells, expected 18")
        return 2

    # -- multiplicity (Holm step-down, unit-wise, alpha=0.05) ----------------
    sys.path.insert(0, str(ROOT / "src"))
    from sigforge.application.multiplicity_governance import (  # noqa: E402
        evaluate_multiplicity,
        holm_step_down,
        one_sided_p_value,
    )

    p_values = []
    for r in results:
        if r["n"] >= 2 and r["net_bps"] is not None and (r["std_bps"] or 0) > 0:
            p_values.append(one_sided_p_value(r["net_bps"], r["std_bps"], r["n"]))
        else:
            p_values.append(1.0)
    holm = holm_step_down(p_values, alpha=0.05)
    for r, p, h in zip(results, p_values, holm):
        r["p_value"] = round(p, 10)
        r["holm_significant"] = bool(h)
        r["n_ge_50"] = bool(r["n"] >= 50)
        r["net_gt_0"] = bool(r["net_bps"] is not None and r["net_bps"] > 0)
        r["ci_low_gt_0"] = bool(r["ci_low_bps"] is not None and r["ci_low_bps"] > 0)
        r["ci_low_ge_22bps"] = bool(
            r["ci_low_bps"] is not None and r["ci_low_bps"] >= 22.0
        )
        r["qualified_uncorrected"] = bool(
            r["ci_low_ge_22bps"] and r["n_ge_50"] and r["net_gt_0"]
        )

    governance = evaluate_multiplicity(
        tests_conducted=len(results),
        enumerated_attempt_count=len(grid),
        correction_method="HOLM_STEP_DOWN",
        correction_scope="RESEARCH_UNIT_WISE",
        adjusted_statistics_ref="data/rg05_v2_research/research_results.json",
    )

    summary = {
        "total_cells": len(results),
        "valid_cells": sum(1 for r in results if r["n"] >= 2),
        "invalid_cells": sum(1 for r in results if r["n"] < 2),
        "n_ge_50": sum(1 for r in results if r["n_ge_50"]),
        "ci_low_gt_0": sum(1 for r in results if r["ci_low_gt_0"]),
        "ci_low_ge_22bps": sum(1 for r in results if r["ci_low_ge_22bps"]),
        "net_gt_0": sum(1 for r in results if r["net_gt_0"]),
        "holm_significant": sum(1 for r in results if r["holm_significant"]),
        "qualified_cells": sum(1 for r in results if r["qualified_uncorrected"]),
        "best_ci_low_bps": max(
            (r["ci_low_bps"] for r in results if r["ci_low_bps"] is not None),
            default=None,
        ),
        "worst_ci_low_bps": min(
            (r["ci_low_bps"] for r in results if r["ci_low_bps"] is not None),
            default=None,
        ),
        "best_net_bps": max(
            (r["net_bps"] for r in results if r["net_bps"] is not None), default=None
        ),
        "worst_net_bps": min(
            (r["net_bps"] for r in results if r["net_bps"] is not None), default=None
        ),
    }
    best = max(results, key=lambda r: r["ci_low_bps"] or -1e9)
    worst = min(results, key=lambda r: r["ci_low_bps"] or 1e9)
    summary["best_cell_by_ci_low"] = best["cell_id"]
    summary["worst_cell_by_ci_low"] = worst["cell_id"]

    output = {
        "kind": "rg05_v2_research_results",
        "gate_id": GATE_ID,
        "human_authorization": "RG-05 v2 RESEARCH START = AUTHORIZED",
        "preregistration_path": "docs/research/rg-05/preregistration_v2.json",
        "preregistration_fingerprint": fingerprint,
        "lock_path": "docs/research/rg-05/research_unit_lock.json",
        "lock_identity_sha256": lock["identity_sha256"],
        "lock_sha256": lock["lock_sha256"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "research_unit": {
            "assets": ["SOL", "BTC", "ETH"],
            "timeframe": "1H",
            "scope": "single Research Unit; asset = attempt dimension",
        },
        "evaluation_contract": {
            "cost_rt_bps": COST_RT * 1e4,
            "cost_composition": "fee 5 bps/side + slippage 2 bps/side + realized funding",
            "oos_start": str(OOS_START),
            "oos_end": "data_end",
            "sampling": "non-overlap (every H-th bar)",
            "ci_method": "mean +/- 1.96 x SE (normal approximation)",
            "qualification_threshold": "ci_low_bps >= 22.0 AND n >= 50 AND net > 0",
        },
        "funding_semantics": (
            "realized funding summed over funding timestamps strictly inside "
            "(entry bar close, exit bar close]; long pays positive rate, short "
            "receives it"
        ),
        "multiplicity": {
            "method": governance.correction_method,
            "scope": governance.correction_scope,
            "alpha": 0.05,
            "status": governance.status,
            "tests_conducted": governance.tests_conducted,
            "enumerated_attempt_count": governance.enumerated_attempt_count,
            "correction_required": governance.correction_required,
            "units": "not_locked_no_lock_sha_for_units",
        },
        "dataset_audit": dataset_audit,
        "grid": grid,
        "results": results,
        "summary": summary,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out_path = OUT / "research_results.json"
    out_path.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")

    print("\n=== EXECUTION SUMMARY (14 bps RT + realized funding) ===")
    for key in (
        "total_cells",
        "valid_cells",
        "invalid_cells",
        "n_ge_50",
        "ci_low_gt_0",
        "ci_low_ge_22bps",
        "net_gt_0",
        "holm_significant",
        "qualified_cells",
        "best_ci_low_bps",
        "worst_ci_low_bps",
        "best_net_bps",
        "worst_net_bps",
    ):
        print(f"  {key:18s}: {summary[key]}")
    print(f"  best cell         : {best['cell_id']}")
    print(f"  worst cell        : {worst['cell_id']}")
    print(f"Results written to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
