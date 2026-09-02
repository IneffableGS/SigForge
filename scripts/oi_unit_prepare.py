"""OI-only unit: build and validate the 8h research panel (data quality only).

Reads the immutable raw dataset written by ``oi_unit_collect.py`` under
``data/oi_research_unit/`` (OI 4h, funding 8h, OHLCV 1h), normalizes the Gate
funding +1s stamp to the exact 8h boundary, and emits a deterministic 8h-end
panel plus a validation report. This script performs NO edge / outcome
statistics: it only establishes the causal, leakage-safe research grid before
the pre-registration is frozen.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


OUT = Path("data/oi_research_unit")
H8_MS = 8 * 3600 * 1000
H4_MS = 4 * 3600 * 1000
H1_MS = 3600 * 1000


def _load_ts_rows(name: str, key: str) -> list[dict]:
    rows = []
    for line in (OUT / name).open(encoding="utf-8"):
        rows.append(json.loads(line))
    rows.sort(key=lambda r: r[key])
    return rows


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def continuity(ts_ms: list[int], step_ms: int, name: str) -> dict:
    gaps = [(b - a) for a, b in zip(ts_ms, ts_ms[1:])]
    tol = max(1000, step_ms // 100)  # funding carries a documented +1s stamp
    bad = [g for g in gaps if abs(g - step_ms) > tol]
    return {
        "name": name,
        "rows": len(ts_ms),
        "first_ts_ms": ts_ms[0],
        "last_ts_ms": ts_ms[-1],
        "step_ms": step_ms,
        "gaps_over_tolerance": len(bad),
        "max_gap_ms": max(gaps) if gaps else 0,
    }


def main() -> int:
    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    # Verify the raw dataset is byte-identical to the collected manifest.
    for name, info in files.items():
        actual = _sha(OUT / name)
        if actual != info["sha256"]:
            raise RuntimeError(f"raw dataset changed: {name} {actual} != {info['sha256']}")

    oi_rows = _load_ts_rows("oi_4h.jsonl", "ts_ms")
    fund_rows = _load_ts_rows("funding_8h.jsonl", "ts_ms")
    ohlcv_rows = _load_ts_rows("ohlcv_1h.jsonl", "ts_ms")

    oi_ts = [r["ts_ms"] for r in oi_rows]
    fund_raw_ts = [r["ts_ms"] for r in fund_rows]
    ohlcv_ts = [r["ts_ms"] for r in ohlcv_rows]

    # Gate stamps funding at boundary+1s; map to the exact 8h boundary.
    fund_norm: dict[int, float] = {}
    for r in fund_rows:
        boundary = (r["ts_ms"] // H8_MS) * H8_MS
        fund_norm[boundary] = float(r["funding_rate"])
    fund_ts = sorted(fund_norm)

    cont = [
        continuity(oi_ts, H4_MS, "oi_4h"),
        continuity(ohlcv_ts, H1_MS, "ohlcv_1h"),
        {
            **continuity(fund_ts, H8_MS, "funding_8h_normalized"),
            "raw_stamps_outside_boundary_ms": sum(
                1 for t in fund_raw_ts if t % H8_MS != 0
            ),
        },
    ]

    oi_set = set(oi_ts)
    close_at = {r["ts_ms"]: float(r["close"]) for r in ohlcv_rows}
    ohlcv_set = set(ohlcv_ts)

    # 8h-end boundaries present in all series (funding normalized).
    grid = sorted(
        t for t in ohlcv_set
        if t % H8_MS == 0 and t in oi_set and t in fund_norm
    )
    oi_by_ts = {r["ts_ms"]: float(r["open_interest"]) for r in oi_rows}

    panel: list[dict] = []
    missing: dict[str, int] = {}
    missing_interior: dict[str, int] = {}
    for e in grid:
        e_prev = e - H8_MS
        needs = {
            "oi_e": e in oi_by_ts,
            "oi_prev": e_prev in oi_by_ts,
            "close_entry": e in close_at,
            "close_exit": (e + 24 * H1_MS) in close_at,
            "fund_leg_1": (e + H8_MS) in fund_norm,
            "fund_leg_2": (e + 2 * H8_MS) in fund_norm,
            "fund_leg_3": (e + 3 * H8_MS) in fund_norm,
        }
        bad = [k for k, ok in needs.items() if not ok]
        for k in bad:
            missing[k] = missing.get(k, 0) + 1
            # Window-edge rows legitimately lack a full 24h horizon or the OI
            # row 8h before the first grid point; only interior missingness is
            # a data-quality failure.
            if e == grid[0] or e >= grid[-4]:
                continue
            missing_interior[k] = missing_interior.get(k, 0) + 1
        if bad:
            continue
        oi_prev = oi_by_ts[e_prev]
        oi_e = oi_by_ts[e]
        panel.append(
            {
                "ts_ms": e,
                "oi": oi_e,
                "oi_prev": oi_prev,
                "d_oi_ratio": oi_e / oi_prev - 1.0 if oi_prev > 0 else None,
                "close_entry": close_at[e],
                "close_exit": close_at[e + 24 * H1_MS],
                "fund_1": fund_norm[e + H8_MS],
                "fund_2": fund_norm[e + 2 * H8_MS],
                "fund_3": fund_norm[e + 3 * H8_MS],
            }
        )

    panel_path = OUT / "panel_8h.jsonl"
    with panel_path.open("w", encoding="utf-8") as f:
        for row in panel:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    panel_rows = sorted((r["ts_ms"] for r in panel))
    panel_sha = _sha(panel_path)
    report = {
        "unit": "oi-only",
        "raw_dataset_fingerprint": manifest["fingerprint"],
        "raw_manifest_sha_verified": True,
        "series": cont,
        "grid_8h_candidates": len(grid),
        "grid_first_ts_ms": grid[0],
        "grid_last_ts_ms": grid[-1],
        "panel_usable_rows": len(panel),
        "panel_first_ts_ms": panel_rows[0],
        "panel_last_ts_ms": panel_rows[-1],
        "missing_counts": missing,
        "missing_interior_counts": missing_interior,
        "panel_file": "panel_8h.jsonl",
        "panel_rows": len(panel),
        "panel_sha256": panel_sha,
        "quality_pass": all(c["gaps_over_tolerance"] == 0 for c in cont)
        and missing_interior == {}
        and len(panel) >= 150,
    }
    (OUT / "validation.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["quality_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
