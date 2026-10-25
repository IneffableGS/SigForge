"""Qualification of the HAR volatility model through the canonical promotion gate.

Identity: one universe-level model, ``model_id`` derived (manifest.model_id)
from the fixed HAR specification below, symbol ``UNIVERSE:binance_spot_v2``
and horizon 24. The artifact is the per-symbol coefficient file fitted on all
bars up to the cutoff; the run manifest fingerprints it with the data
provenance.

Evidence (``layer7_evolution.promotion``):

* research: the manifest;
* backtest: ``backtest_disclosure`` - the walk-forward evaluation (historical
  out-of-sample) plus what the evaluation cannot show;
* paper: ``oos_ic`` - **prospective** skill of the frozen coefficients on days
  after the cutoff only (at least ``MIN_PROSPECTIVE_DAYS`` per symbol), so the
  stage cannot be reached from data that existed when the model was built.

Promotion to a stage records evidence only. Using the forecast for position
sizing is a separate owner decision.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.evidence_envelope import canonical_json, make_envelope
from sigforge.layer2_forecast import volatility as har
from sigforge.layer2_forecast.training.manifest import build_run_manifest, save_run_manifest

MODEL_SYMBOL = "UNIVERSE:binance_spot_v2"
HORIZON_H = har.DAY_H
SPEC = {
    "family": "har_rv",
    "version": 1,
    "returns": "1h log returns, Binance spot, universe binance_spot_v2",
    "windows_h": [har.DAY_H, har.WEEK_H, har.MONTH_H],
    "target": "log realized variance of the next 24h",
    "fit": "OLS on log RV, per symbol",
    "walk_forward_refit_every_h": 24 * 30,
    "min_train": har.MIN_TRAIN,
}
MIN_PROSPECTIVE_DAYS = 30
ARTIFACT_NAME = "har_rv_coefficients.json"


def spec_fingerprint() -> str:
    return hashlib.sha256(canonical_json(SPEC).encode("utf-8")).hexdigest()


def _samples(closes: list[float]) -> tuple[np.ndarray, np.ndarray]:
    r = har.log_returns(closes)
    xs, ys = [], []
    for t in range(har.MONTH_H, len(r) - HORIZON_H + 1, HORIZON_H):
        x, y = har.features_at(r, t, HORIZON_H), har.target_at(r, t, HORIZON_H)
        if x is not None and y is not None:
            xs.append(x)
            ys.append(y)
    return np.asarray(xs), np.asarray(ys)


def fit_artifact(closes_by_symbol: dict[str, list[float]], *, cutoff_ts: str) -> dict[str, Any]:
    models = {}
    for symbol, closes in sorted(closes_by_symbol.items()):
        xs, ys = _samples(closes)
        if len(ys) < har.MIN_TRAIN:
            continue
        model = har.fit(xs, ys)
        models[symbol] = {"coef": [float(c) for c in model.coef], "resid_var": model.resid_var,
                          "n_train": model.n_train}
    return {"spec": SPEC, "spec_fingerprint": spec_fingerprint(), "cutoff_ts": cutoff_ts, "models": models}


def data_fingerprint(closes_by_symbol: dict[str, list[float]], last_ts: dict[str, str]) -> str:
    material = {s: [len(c), round(float(c[0]), 10), round(float(c[-1]), 10), last_ts.get(s)]
                for s, c in sorted(closes_by_symbol.items()) if c}
    return hashlib.sha256(canonical_json(material).encode("utf-8")).hexdigest()


def write_model(model_dir: Path, artifact: dict[str, Any], *, data: dict[str, Any]):
    """Write the coefficient artifact and its run manifest; returns (manifest, artifact path)."""
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = model_dir / ARTIFACT_NAME
    artifact_path.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    manifest = build_run_manifest(
        symbol=MODEL_SYMBOL, horizon=HORIZON_H, settings=None, bars=[],
        artifact_paths={ARTIFACT_NAME: artifact_path}, feature_schema_version=1,
        extra_data=data, config_fingerprint_override=spec_fingerprint(),
    )
    save_run_manifest(model_dir, manifest)
    return manifest, artifact_path


def stage_dir(evidence_root: Path, model_id: str, stage: str) -> Path:
    return evidence_root / model_id / stage


def write_stage_evidence(evidence_root: Path, manifest, stage: str, envelopes: dict[str, dict[str, Any]]) -> Path:
    """One evidence directory per (model, target stage): the manifest plus that stage's envelopes."""
    out = stage_dir(evidence_root, manifest.model_id, stage)
    save_run_manifest(out, manifest)
    for name, data in envelopes.items():
        env = make_envelope(model_id=manifest.model_id, manifest_fingerprint=manifest.manifest_fingerprint,
                            evidence_name=name, stage=stage, data=data, research_only=True)
        (out / f"{name}.json").write_text(json.dumps(env.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
    return out


def backtest_disclosure(walk_forward_report: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "walk_forward_historical_oos",
        "spec": SPEC,
        "summary": walk_forward_report.get("summary"),
        "per_symbol": walk_forward_report.get("per_symbol"),
        "baselines": ["trailing 24h realized variance (random walk)", "trailing 30-day realized variance"],
        "selection": "fixed textbook HAR specification; no hyperparameter search; the 30-day baseline was "
                     "added after the first run to make the comparison harder, not to change the model",
        "limitations": [
            "about two years of history, one market cycle; regime shifts outside it are untested",
            "Binance spot 1h bars; perpetual and intraday (stream_1s) volatility not evaluated",
            "forecast quality only; no economic value of volatility-scaled sizing has been measured",
        ],
    }


def prospective_oos(artifact: dict[str, Any], closes_by_symbol: dict[str, list[float]],
                    ts_by_symbol: dict[str, list[str]]) -> dict[str, Any]:
    """Score the frozen coefficients on non-overlapping 24h windows starting after the cutoff."""
    cutoff = datetime.fromisoformat(artifact["cutoff_ts"])
    per_symbol = {}
    for symbol, params in artifact["models"].items():
        closes, stamps = closes_by_symbol.get(symbol) or [], ts_by_symbol.get(symbol) or []
        r = har.log_returns(closes)
        model = har.HarModel(coef=np.asarray(params["coef"]), resid_var=params["resid_var"],
                             n_train=params["n_train"])
        y, h, n = [], [], []
        # return index t covers bars [t, t+1]; a forecast at t uses r[:t], i.e. closes up to stamps[t]
        start = next((t for t in range(len(stamps)) if datetime.fromisoformat(stamps[t]) >= cutoff), None)
        if start is None:
            per_symbol[symbol] = {"n": 0}
            continue
        for t in range(max(start, har.MONTH_H), len(r) - HORIZON_H + 1, HORIZON_H):
            x, yt = har.features_at(r, t, HORIZON_H), har.target_at(r, t, HORIZON_H)
            if x is None or yt is None:
                continue
            y.append(yt)
            h.append(model.predict_log_rv(x))
            n.append(float(x[0]))
        if not y:
            per_symbol[symbol] = {"n": 0}
            continue
        ya, ha, na = np.asarray(y), np.asarray(h), np.asarray(n)
        per_symbol[symbol] = {"n": len(y), "mse_log_har": float(np.mean((ya - ha) ** 2)),
                              "mse_log_naive": float(np.mean((ya - na) ** 2)),
                              "spearman": float(_spearman(ha, ya)) if len(y) > 2 else None}
    days = [v["n"] for v in per_symbol.values()]
    ready = bool(days) and min(days) >= MIN_PROSPECTIVE_DAYS
    beats = sum(1 for v in per_symbol.values() if v["n"] and v["mse_log_har"] < v["mse_log_naive"])
    verdict = "EVIDENCE MISSING" if not ready else ("PASS" if beats * 3 >= 2 * len(per_symbol) else "FAIL")
    return {"kind": "prospective_oos", "cutoff_ts": artifact["cutoff_ts"], "min_days": MIN_PROSPECTIVE_DAYS,
            "min_days_observed": min(days) if days else 0, "symbols_beating_naive": beats,
            "symbols": len(per_symbol), "verdict": verdict, "rule": "PASS if HAR beats the trailing-24h "
            "baseline on MSE-on-log for at least two thirds of the symbols", "per_symbol": per_symbol,
            "evaluated_at": datetime.now(timezone.utc).isoformat()}


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])
