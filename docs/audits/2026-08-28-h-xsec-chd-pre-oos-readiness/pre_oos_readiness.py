"""H-XSEC-4H-CHD-2026-08-R1 — Pre-OOS Readiness / Feasibility Check harness.

Pure structural check. It verifies the authenticated-hybrid canonical dataset,
loads it through the frozen H-XSEC loader contract, and derives the 9-cell
wave2a._window_bounds splits (k x h = {6,12,24} x {6,12,24}, oos_frac=0.6).
It reports IS/OOS boundaries, purge/embargo, valid OOS indices, decision
events, and pooled OOS sample capacity, and judges only whether the frozen
`OOS samples >= 50` gate is structurally reachable.

It does NOT compute returns, edge, CI, SNR, win-rate, or any Alpha/certification
statistic, and does not read any results to select or adjust cells.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve()
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer1_data.models import OHLCVBar  # noqa: E402
from sigforge.layer7_evolution.research.wave2a import _window_bounds  # noqa: E402
from sigforge.research_data.canonical import SYMBOLS_19, align_funding  # noqa: E402

DATASET_ROOT = REPO / "data" / "cryptohftdata_long_window_s3"
PREREG_PATH = REPO / "docs" / "research" / "2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md"
LOCK_PATH = REPO / "docs" / "audits" / "2026-08-27-h-xsec-cryptohftdata-preregistration-lock.json"
EXPECTED_FINGERPRINT = "ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a"
EXPECTED_BARS = 746
EXPECTED_FUNDING = 373
N = 746
HORIZONS = (6, 12, 24)
KS = (6, 12, 24)
OOS_FRAC = 0.6
MIN_OOS_SAMPLES_GATE = 50
LEGS_PER_DECISION = 6  # top-3 long + bottom-3 short per decision timestamp

FROZEN_PATHS = [
    "docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md",
    "docs/audits/2026-08-27-h-xsec-cryptohftdata-preregistration-lock.json",
    "src/sigforge/layer7_evolution/research/wave2a.py",
    "src/sigforge/layer7_evolution/research/evaluator.py",
    "src/sigforge/layer7_evolution/research/validation.py",
    "src/sigforge/research_data/canonical.py",
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_klines(root: Path, symbol: str) -> list[OHLCVBar]:
    exchange = f"{symbol}USDT"
    path = root / f"{exchange}-klines-4h.csv"
    bars: list[OHLCVBar] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bars.append(
                OHLCVBar(
                    timestamp=int(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return bars


def load_funding(root: Path, symbol: str) -> list[tuple[int, float]]:
    exchange = f"{symbol}USDT"
    path = root / "funding" / f"{exchange}.csv"
    rows: list[tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append((int(row["funding_time_ms"]), float(row["funding_rate"])))
    return rows


def main() -> int:
    problems: list[str] = []
    evidence: dict = {
        "kind": "pre_oos_readiness_feasibility",
        "family": "H-XSEC-4H-CHD-2026-08-R1",
        "mode": "structural only; no returns/edge/CI/SNR/win-rate/Alpha computed",
        "ran_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }

    # ------------------------------------------------------------- dataset facts
    root = DATASET_ROOT
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    stable_manifest = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt = hashlib.sha256(
        json.dumps(stable_manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()
    stored = (root / "fingerprint.txt").read_text(encoding="utf-8").strip()
    dataset_facts = {
        "root": str(root),
        "dataset_name": manifest.get("dataset"),
        "fingerprint_stored": stored,
        "fingerprint_rebuilt": rebuilt,
        "fingerprint_match": stored == rebuilt == EXPECTED_FINGERPRINT,
        "symbols": sorted(manifest.get("symbols", {})),
        "symbol_count": len(manifest.get("symbols", {})),
        "common_grid_bars": manifest.get("integrity", {}).get("common_grid_bars"),
        "window_start_utc": manifest.get("source", {}).get("requested_window_start_utc"),
        "window_end_utc": manifest.get("source", {}).get("requested_window_end_utc"),
        "candles_transport": manifest.get("source", {}).get("candles_transport"),
        "funding_transport": manifest.get("source", {}).get("funding_transport"),
        "no_key_fallback": manifest.get("source", {}).get("no_key_fallback"),
    }
    evidence["dataset"] = dataset_facts
    if not dataset_facts["fingerprint_match"]:
        problems.append(
            f"fingerprint mismatch: stored={stored} rebuilt={rebuilt} expected={EXPECTED_FINGERPRINT}"
        )
    if dataset_facts["symbol_count"] != 19 or set(dataset_facts["symbols"]) != {f"{s}USDT" for s in SYMBOLS_19}:
        problems.append("19-symbol set mismatch vs frozen universe")

    # ------------------------------------------------------- frozen loader check
    bars_by_symbol = {s: load_klines(root, s) for s in SYMBOLS_19}
    funding_raw = {s: load_funding(root, s) for s in SYMBOLS_19}
    grid = sorted(
        set.intersection(*[set(b.timestamp for b in bars_by_symbol[s]) for s in SYMBOLS_19])
    )
    grid_set = set(grid)
    aligned = {s: [b for b in bars_by_symbol[s] if b.timestamp in grid_set] for s in SYMBOLS_19}
    funding_aligned = {s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS_19}
    loader = {
        "symbols_loaded": len(SYMBOLS_19),
        "common_grid_bars": len(grid),
        "grid_first_utc": dt.datetime.fromtimestamp(grid[0] / 1000, tz=dt.timezone.utc).isoformat(),
        "grid_last_utc": dt.datetime.fromtimestamp(grid[-1] / 1000, tz=dt.timezone.utc).isoformat(),
        "per_symbol": {},
    }
    for s in SYMBOLS_19:
        bars = aligned[s]
        ts = [b.timestamp for b in bars]
        gaps = sum(1 for a, b in zip(ts, ts[1:]) if b - a != 14_400_000)
        dup = len(ts) - len(set(ts))
        missing = EXPECTED_BARS - len(ts)
        funding_none = sum(1 for r in funding_aligned[s] if r is None)
        loader["per_symbol"][s] = {
            "bars": len(ts),
            "duplicates": dup,
            "gaps": gaps,
            "missing_grid_bars": missing,
            "funding_rows": len(funding_raw[s]),
            "funding_none": funding_none,
        }
        if len(ts) != EXPECTED_BARS or gaps or dup or missing or len(funding_raw[s]) != EXPECTED_FUNDING or funding_none:
            problems.append(f"{s}: loader structural mismatch {loader['per_symbol'][s]}")
    if len(grid) != EXPECTED_BARS:
        problems.append(f"common grid bars={len(grid)} expected={EXPECTED_BARS}")
    if len(loader["per_symbol"]) != 19:
        problems.append("loader did not load 19 symbols")
    evidence["loader"] = loader

    # ------------------------------------------------------ 9-cell structural split
    cells: list[dict] = []
    for k in KS:
        for horizon in HORIZONS:
            min_bars, is_end, oos_start = _window_bounds(N, horizon, oos_frac=OOS_FRAC)
            purge = horizon
            embargo = max(horizon, int(N * 0.01))
            valid_oos = list(range(oos_start, N))
            decision_events_prereg = len(range(oos_start, N, horizon))
            evaluator_last = min(N - horizon - 2, N - 1)
            decision_events_evaluator = (
                len(range(oos_start, evaluator_last + 1, horizon)) if evaluator_last >= oos_start else 0
            )
            capacity_prereg = decision_events_prereg * LEGS_PER_DECISION
            capacity_evaluator = decision_events_evaluator * LEGS_PER_DECISION
            cells.append(
                {
                    "cell_id": f"H-XSEC-4H-CHD-2026-08-R1-k{k}-h{horizon}",
                    "k": k,
                    "horizon": horizon,
                    "min_bars": min_bars,
                    "is_end_inclusive": is_end,
                    "is_interval": [min_bars, is_end],
                    "purge": purge,
                    "embargo": embargo,
                    "oos_start_raw": int(N * OOS_FRAC),
                    "oos_start": oos_start,
                    "oos_interval": [oos_start, N - 1],
                    "valid_oos_index_count": len(valid_oos),
                    "valid_oos_indices": valid_oos,
                    "decision_events_prereg_semantics": decision_events_prereg,
                    "decision_events_evaluator_clipped": decision_events_evaluator,
                    "pooled_oos_capacity_legs_prereg_semantics": capacity_prereg,
                    "pooled_oos_capacity_legs_evaluator_clipped": capacity_evaluator,
                    "oos_samples_gate_50_structurally_reachable": capacity_prereg >= MIN_OOS_SAMPLES_GATE,
                    "note": (
                        "prereg section-8 semantics: decision timestamps step by horizon over [oos_start, n-1]; "
                        "evaluator_clipped: t+1 and t+1+horizon must exist in bars"
                    ),
                }
            )
    evidence["cells"] = cells
    if len(cells) != 9:
        problems.append(f"expected 9 cells, got {len(cells)}")

    # ------------------------------------------------------------------ spec hash
    spec_sha = _sha(PREREG_PATH)
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    lock_spec_sha = lock.get("spec_sha256")
    evidence["spec"] = {
        "spec_path": str(PREREG_PATH.relative_to(REPO)),
        "spec_sha256": spec_sha,
        "lock_spec_sha256": lock_spec_sha,
        "spec_sha256_match": spec_sha == lock_spec_sha,
        "frozen_baseline_git_head": lock.get("baseline_git_head"),
        "frozen_dataset_pin": lock.get("dataset", {}).get("fingerprint"),
        "note": (
            "frozen R1 prereg pins the bounded 54-bar dataset (a43f1ad4...); this feasibility "
            "check applies the identical frozen split/statistical semantics to the approved "
            "authenticated-hybrid long-window dataset (ee6a3864...) without modifying the prereg"
        ),
    }
    if spec_sha != lock_spec_sha:
        problems.append(f"spec sha mismatch: {spec_sha} != {lock_spec_sha}")

    # --------------------------------------------------------- git / frozen zone
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, check=True, capture_output=True, text=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain=v1"], cwd=REPO, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    changed_tracked = [
        line[3:] for line in status if line[:2] in (" M", "M ", "MM", "A ", "AM", "R ", "D ")
    ]
    frozen_changed = [p for p in changed_tracked if p.replace("\\", "/") in FROZEN_PATHS]
    evidence["git"] = {
        "head": head,
        "changed_tracked_count": len(changed_tracked),
        "changed_tracked_files": changed_tracked,
        "frozen_paths_changed": frozen_changed,
        "untracked_count": sum(1 for line in status if line[:2] == "??"),
        "pushed": False,
        "note": "read-only status; no push/PR; user WIP preserved",
    }
    if frozen_changed:
        problems.append(f"frozen paths changed in working tree: {frozen_changed}")

    evidence["verdict"] = "PASS" if not problems else "FAIL"
    evidence["problems"] = problems
    evidence["readiness"] = {
        "certification_sample_gate_50_structurally_reachable": all(
            c["oos_samples_gate_50_structurally_reachable"] for c in cells
        ),
        "per_cell_reachable": {c["cell_id"]: c["oos_samples_gate_50_structurally_reachable"] for c in cells},
        "note": "structural feasibility only; no OOS executed; gate not certified",
    }

    out_dir = ROOT.parent
    (out_dir / "evidence.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0 if evidence["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
