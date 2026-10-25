"""Volatility input of risk_budget_v0 sizing: HAR forecast once qualified, else the old estimate.

Owner pre-approval (2026-10-26, HG-VOL-SIZING-1026): when the HAR volatility
model passes its single prospective evaluation and reaches the ``paper`` stage,
its 24 h volatility forecast replaces the 20-bar close-dispersion estimate as
the ``volatility_pct`` input of ``layer4_decision.sizing.risk_based_size``.

Fail-closed: every condition below must hold, otherwise the previous estimate
is used unchanged and the reason is recorded in the sizing rationale -

1. the model's current stage in the promotion registry is ``paper`` or later
   (for the manifest on disk);
2. the stored prospective verdict is ``PASS``;
3. the symbol has frozen coefficients;
4. at least ``MONTH_H + 1`` closed 1h bars exist and the newest is at most
   ``MAX_BAR_AGE_H`` hours old - the analysed snapshot's own 1h bars when given
   (fresh, Binance spot like the training data), else the local v2 store
   (refreshed twice a day, so usually too old).

The sizing formula, caps, stop and the frozen RiskGuard / PortfolioEngine path
are unchanged; only the volatility input differs.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer2_factor.v2_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer2_forecast import volatility as har
from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer2_forecast.training.manifest import load_run_manifests
from sigforge.layer7_evolution.promotion import PromotionRegistry
from sigforge.layer7_evolution.promotion.stages import STAGE_INDEX

MODEL_DIR = Path("models") / "volatility" / "har_rv"
REGISTRY = Path("promotion") / "promotion_registry.db"
VERDICT_FILE = "prospective_verdict.json"
MAX_BAR_AGE_H = 3
MIN_STAGE = "paper"
SOURCE_HAR = "har_rv_24h"
SOURCE_FALLBACK = "close_dispersion_20"
# same clamp as layer4_decision.sizing.estimate_volatility_pct
VOL_FLOOR, VOL_CAP = 0.01, 0.5


def _pair(symbol: str) -> str:
    return symbol.split(":", 1)[0].upper()


def closed_1h_bars(snapshot_bars, timeframe: str | None) -> list[tuple[str, float]] | None:
    """(ts ISO, close) of the snapshot's closed bars when the snapshot is 1h, else None."""
    if timeframe != "1h" or not snapshot_bars:
        return None
    out = []
    for bar in snapshot_bars:
        if getattr(bar, "is_closed", True) is False:
            continue
        ts = datetime.fromtimestamp(int(bar.timestamp) / 1000, tz=timezone.utc).isoformat()
        out.append((ts, float(bar.close)))
    return out


def har_volatility(data_dir: str | Path, symbol: str, *, now: datetime | None = None,
                   recent_bars: list[tuple[str, float]] | None = None) -> tuple[float | None, str]:
    """(24 h volatility as a decimal, reason). None when any qualification condition fails."""
    data_dir = Path(data_dir)
    manifests = load_run_manifests(data_dir / MODEL_DIR)
    if len(manifests) != 1:
        return None, "model_not_built"
    manifest = manifests[0]
    try:
        stage = PromotionRegistry(data_dir / REGISTRY).current_stage(
            manifest.model_id, manifest_fingerprint=manifest.manifest_fingerprint)
    except Exception:  # noqa: BLE001 - an unreadable registry is not a qualification
        return None, "registry_unreadable"
    if stage is None or STAGE_INDEX.get(stage, -1) < STAGE_INDEX[MIN_STAGE]:
        return None, f"model_stage_{stage or 'none'}_below_{MIN_STAGE}"
    try:
        verdict = json.loads((data_dir / MODEL_DIR / VERDICT_FILE).read_text(encoding="utf-8"))
        artifact = json.loads((data_dir / MODEL_DIR / q.ARTIFACT_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "verdict_or_artifact_missing"
    if verdict.get("verdict") != "PASS" or verdict.get("manifest_fingerprint") != manifest.manifest_fingerprint:
        return None, "prospective_verdict_not_pass"
    pair = _pair(symbol)
    params = (artifact.get("models") or {}).get(pair)
    if not params:
        return None, "no_coefficients_for_symbol"
    if recent_bars is not None and len(recent_bars) >= har.MONTH_H + 1:
        rows = list(recent_bars[-(har.MONTH_H + 1):])
    else:
        db = data_dir / PANEL_DIR / OHLCV_DB
        if not db.is_file():
            return None, "no_local_bars"
        with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
            rows = conn.execute(
                "SELECT ts, close FROM ohlcv_history WHERE symbol = ? AND timeframe = '1h' ORDER BY ts DESC LIMIT ?",
                (pair, har.MONTH_H + 1)).fetchall()
        if len(rows) < har.MONTH_H + 1:
            return None, "insufficient_bars"
        rows.reverse()
    newest = datetime.fromisoformat(rows[-1][0])
    if ((now or datetime.now(timezone.utc)) - newest).total_seconds() > MAX_BAR_AGE_H * 3600:
        return None, "stale_bars"
    r = har.log_returns([float(c) for _, c in rows])
    x = har.features_at(r, len(r), har.DAY_H)
    if x is None:
        return None, "features_unavailable"
    model = har.HarModel(coef=np.asarray(params["coef"]), resid_var=params["resid_var"], n_train=params["n_train"])
    vol = model.predict_vol(x)
    if not np.isfinite(vol):
        return None, "non_finite_forecast"
    return max(VOL_FLOOR, min(VOL_CAP, float(vol))), "qualified"


def sizing_volatility(data_dir: str | Path | None, symbol: str, fallback_pct: float,
                      *, now: datetime | None = None,
                      recent_bars: list[tuple[str, float]] | None = None) -> tuple[float, dict[str, Any]]:
    """The volatility input for sizing plus its provenance (never raises)."""
    if data_dir is not None:
        try:
            vol, reason = har_volatility(data_dir, symbol, now=now, recent_bars=recent_bars)
        except Exception as exc:  # noqa: BLE001 - sizing must never fail on the optional model
            vol, reason = None, f"error:{type(exc).__name__}"
        if vol is not None:
            return vol, {"volatility_source": SOURCE_HAR, "volatility_fallback_pct": fallback_pct}
    else:
        reason = "no_data_dir"
    return fallback_pct, {"volatility_source": SOURCE_FALLBACK, "har_unavailable_reason": reason}
