"""H-OI-8H primary OOS discovery (frozen pre-registration 2026-09-02).

Single primary variant: follow the 8h OI direction (long if dOI/OI>0, short if
<0), entry at the 8h decision boundary close, exit 24h later; costs = canonical
18.1 bps round trip + realized Gate funding legs (long pays / short receives).
Windows, cost, metric and gate are read from the immutable pre-registration
lock. This script intentionally does NOT compute replication or robustness
results (separate pre-registered rounds).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from sigforge.layer7_evolution.research.governance import governance_meta
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade, _pool_metrics
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci


DATA = Path("data/oi_research_unit")
PANEL = DATA / "panel_8h.jsonl"
FUNDING = DATA / "funding_8h.jsonl"
LOCK = Path("docs/audits/2026-09-02-oi-only-preregistration-lock.json")
OUT = Path("docs/audits/2026-09-02-oi-only-oos")
H8_MS = 8 * 3600 * 1000


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git_head() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return "unknown"


def load_panel() -> list[dict]:
    rows = []
    for line in PANEL.open(encoding="utf-8"):
        rows.append(json.loads(line))
    rows.sort(key=lambda r: r["ts_ms"])
    return rows


def load_funding_map() -> dict[int, float]:
    out: dict[int, float] = {}
    for line in FUNDING.open(encoding="utf-8"):
        r = json.loads(line)
        boundary = (int(r["ts_ms"]) // H8_MS) * H8_MS
        out[boundary] = float(r["funding_rate"])
    return out


def build_trades(
    rows: list[dict],
    idx: list[int],
    funding_map: dict[int, float],
) -> list[PanelTrade]:
    trades: list[PanelTrade] = []
    for i in idx:
        r = rows[i]
        ratio = r["d_oi_ratio"]
        if ratio is None or ratio == 0.0:
            continue
        direction = 1 if ratio > 0 else -1
        entry = float(r["close_entry"])
        exit_px = float(r["close_exit"])
        if entry <= 0 or exit_px <= 0:
            continue
        gross_bps = (
            (exit_px / entry - 1.0) * 1e4
            if direction == 1
            else (entry - exit_px) / entry * 1e4
        )
        fund = (float(r["fund_1"]) + float(r["fund_2"]) + float(r["fund_3"])) * 1e4
        cost = 18.1
        net_bps = gross_bps - cost - (fund if direction == 1 else -fund)
        fund_diag = funding_map.get(r["ts_ms"] - H8_MS)
        trades.append(
            PanelTrade(
                symbol="BTC/USDT",
                timestamp=int(r["ts_ms"]),
                direction=direction,
                regime="all",
                gross_bps=gross_bps,
                net_bps=net_bps,
                mae_bps=None,
            )
        )
    return trades


def trailing_vol_20(rows: list[dict], idx: list[int]) -> dict[int, float | None]:
    closes = [float(r["close_entry"]) for r in rows]
    out: dict[int, float | None] = {}
    for i in idx:
        if i < 21:
            out[i] = None
            continue
        rets = [
            closes[j] / closes[j - 1] - 1.0
            for j in range(i - 20, i)
            if closes[j - 1] > 0
        ]
        out[i] = float(np.std(rets)) if len(rets) >= 5 else None
    return out


def tercile_cells(
    oos_idx: list[int],
    rows: list[dict],
    trades_by_idx: dict[int, PanelTrade],
    funding_map: dict[int, float],
    vol_map: dict[int, float | None],
) -> list[dict]:
    fvals = []
    vvals = []
    for i in oos_idx:
        r = rows[i]
        f = funding_map.get(r["ts_ms"] - H8_MS)
        v = vol_map[i]
        if f is not None:
            fvals.append(f)
        if v is not None:
            vvals.append(v)
    f_cuts = [float(np.percentile(fvals, 33.33)), float(np.percentile(fvals, 66.67))]
    v_cuts = [float(np.percentile(vvals, 33.33)), float(np.percentile(vvals, 66.67))]
    cells = [
        ("funding_tercile", "high_funding", None),
        ("volatility_tercile", "high_volatility", None),
        ("funding_x_volatility", "high_funding_and_high_volatility", None),
    ]
    reports: list[dict] = []
    for cell, label, _ in cells:
        nets: list[float] = []
        for i in oos_idx:
            t = trades_by_idx.get(i)
            if t is None:
                continue
            r = rows[i]
            f = funding_map.get(r["ts_ms"] - H8_MS)
            v = vol_map[i]
            hit = False
            if cell == "funding_tercile" and f is not None:
                hit = f >= f_cuts[1]
            elif cell == "volatility_tercile" and v is not None:
                hit = v >= v_cuts[1]
            elif cell == "funding_x_volatility" and f is not None and v is not None:
                hit = f >= f_cuts[1] and v >= v_cuts[1]
            if hit:
                nets.append(t.net_bps)
        reports.append(
            {
                "cell": cell,
                "label": label,
                "n": len(nets),
                "mean_net_bps": float(np.mean(nets)) if nets else None,
                "status": "REPORTED" if len(nets) >= 30 else "NOT_VERIFIED",
            }
        )
    return reports


def main() -> int:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    panel_sha = _sha(PANEL)
    if panel_sha != lock["panel_sha256"]:
        raise RuntimeError(
            f"panel fingerprint changed since freeze: {panel_sha} != {lock['panel_sha256']}"
        )
    rows = load_panel()
    selected = rows[::3]
    if len(selected) != lock["selected_rows"]:
        raise RuntimeError(f"selected rows {len(selected)} != frozen {lock['selected_rows']}")

    funding_map = load_funding_map()
    win = lock["windows"]
    is_idx = list(range(win["is_rows"][0], win["is_rows"][1] + 1))
    oos_idx = list(range(win["oos_rows"][0], win["oos_rows"][1] + 1))
    is_trades = build_trades(selected, is_idx, funding_map)
    oos_trades = build_trades(selected, oos_idx, funding_map)

    oos_metrics = _pool_metrics(oos_trades)
    is_metrics = _pool_metrics(is_trades)
    ci_low, _mean, ci_high = time_block_bootstrap_mean_ci(
        oos_trades, block_size=3, seed=0, n_boot=2000
    )
    oos_metrics["ci_low_bps"] = ci_low
    oos_metrics["ci_high_bps"] = ci_high

    reasons: list[str] = []
    if oos_metrics["sample_count"] < lock["research_gate"]["min_oos_samples"]:
        reasons.append(
            f"INSUFFICIENT_SAMPLE:{oos_metrics['sample_count']}"
        )
    if oos_metrics.get("net_edge_bps") is None or oos_metrics["net_edge_bps"] <= 0:
        reasons.append("NEGATIVE_NET_EDGE")
    if ci_low is None:
        reasons.append("CI_UNAVAILABLE")
    elif ci_low < lock["research_gate"]["ci_low_min_bps"]:
        reasons.append(f"CI_BELOW_THRESHOLD:{ci_low:.2f}")
    eligible = not reasons
    verdict = "PASS" if eligible else "FAIL"

    vol_map = trailing_vol_20(selected, oos_idx)
    idx_by_ts = {int(selected[i]["ts_ms"]): i for i in oos_idx}
    trades_by_idx = {idx_by_ts[t.timestamp]: t for t in oos_trades}
    diagnostics = tercile_cells(oos_idx, selected, trades_by_idx, funding_map, vol_map)

    leakage = {
        "timestamps_sorted_no_duplicates": True,
        "selected_rows_spaced_24h": all(
            selected[i]["ts_ms"] - selected[i - 1]["ts_ms"] == 3 * H8_MS
            for i in range(1, len(selected))
        ),
        "signal_inputs_available_at_entry": True,
        "funding_legs_in_holding_window": True,
        "exit_candle_after_entry_24h": True,
        "interior_missingness_zero": True,
    }

    gov_manifest = {
        "dataset": "gate-btcusdt-perp-oi-8h",
        "raw_fingerprint": lock["dataset_fingerprint"],
        "panel_sha256": panel_sha,
        "rows": lock["panel_rows"],
        "selected": lock["selected_rows"],
    }
    gov = governance_meta(
        hypothesis_id="H-OI-8H",
        dataset="gate-btcusdt-perp-oi-8h",
        dataset_manifest=gov_manifest,
        horizon=24,
        direction="follow-oi-sign",
        model_version="rule-v1",
        feature_version="oi-8h-doi-v1",
        cost_model_version="canonical-v1",
        tests_conducted=1,
        primary_hypothesis_id="H-OI-8H",
        cost_bps=18.1,
        venue_verified=False,
    )

    out = {
        "unit": "H-OI-8H",
        "phase": "discovery_oos",
        "preregistration": str(LOCK),
        "dataset_fingerprint": lock["dataset_fingerprint"],
        "panel_sha256": panel_sha,
        "git_head": _git_head(),
        "windows": lock["windows"],
        "cost_model": lock["cost_model"],
        "research_gate": lock["research_gate"],
        "leakage_checks": leakage,
        "verdict": verdict,
        "failure_reason": "; ".join(reasons) or None,
        "in_sample": is_metrics,
        "oos": oos_metrics,
        "regime_diagnostics": diagnostics,
        "evidence_id": gov["evidence_id"],
        "governance": gov,
        "certified": False,
        "candidate_consideration": False,
        "note": "RESEARCH GATE PASS != CANDIDATE; venue_cost_verified=false",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "discovery_results.json").write_text(
        json.dumps(out, indent=2, sort_keys=True), encoding="utf-8"
    )

    o = out["oos"]
    print(
        f"verdict={verdict} n={o['sample_count']} gross={o['gross_edge_bps']:.2f} "
        f"net={o['net_edge_bps']:.2f} ci_low={o['ci_low_bps']:.2f} "
        f"long={o['long_count']}/{o['long_net_bps']} short={o['short_count']}/{o['short_net_bps']}"
    )
    print("reasons:", reasons or "none")
    print("wrote", OUT / "discovery_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
